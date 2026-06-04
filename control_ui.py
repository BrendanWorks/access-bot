#!/usr/bin/env python3
"""
AccessBot Live Control Interface

Web UI for controlling the AccessBot robot in real-time:
  • Live RGB camera feed from Jetson
  • Real-time status updates
  • Emergency stop button
  • Movement controls (forward, back, left, right)
  • Inference pipeline monitoring

Run: python3 control_ui.py
Then: Open http://localhost:5002 in your browser
"""

import os
import glob
from pathlib import Path

# Set Modal endpoints if not already set
if not os.environ.get("DROPPED_OBJECT_ENDPOINT"):
    os.environ["DROPPED_OBJECT_ENDPOINT"] = "https://brendanworks--molmo2-er-grasp-reasoning-fastapi-app.modal.run"

from flask import Flask, render_template, jsonify, request, Response
import time
import threading
import queue
from dataclasses import dataclass
from typing import Optional
import cv2
import base64

from bot.motor_controller import MotorController, CommandStatus
from bot.video_recorder import VideoRecorder
from bot.autonomy import AutonomyStateMachine, AutonomyState
from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera
from dummy_data import (
    get_system_status, get_pipeline_state, get_pipeline_steps,
    get_stage_message, get_grasp_plan, get_depth_stats,
    get_detection_hint, get_inference_progress,
    get_camera_feed_url, get_depth_feed_url,
)

app = Flask(__name__, template_folder='templates', static_folder='static')

# =============================================================================
# Test Image Management (for dev without camera hardware)
# =============================================================================

TEST_IMAGE_DIR = Path("/Users/brendanworks/Documents/Documents - Brendan's MacBook Pro/PorchGuard/Images -Testing")
test_images = []
current_test_image_idx = 0
current_test_image = None

def load_test_images():
    """Load all test images from the PorchGuard directory."""
    global test_images
    if TEST_IMAGE_DIR.exists():
        test_images = sorted(list(TEST_IMAGE_DIR.glob("*.jpg")) + list(TEST_IMAGE_DIR.glob("*.jpeg")) + list(TEST_IMAGE_DIR.glob("*.png")))
        print(f"✓ Loaded {len(test_images)} test images from {TEST_IMAGE_DIR}")
        return test_images
    else:
        print(f"⚠ Test image directory not found: {TEST_IMAGE_DIR}")
        return []

def get_current_test_image():
    """Get the current test image as base64."""
    global current_test_image_idx, current_test_image, test_images
    if not test_images:
        return None

    img_path = test_images[current_test_image_idx]
    with open(img_path, "rb") as f:
        img_data = f.read()
    current_test_image = {
        "path": str(img_path),
        "name": img_path.name,
        "base64": base64.b64encode(img_data).decode('utf-8'),
        "index": current_test_image_idx
    }
    return current_test_image

def next_test_image():
    """Cycle to next test image."""
    global current_test_image_idx, test_images
    if test_images:
        current_test_image_idx = (current_test_image_idx + 1) % len(test_images)
        return get_current_test_image()
    return None

# Load test images at startup
load_test_images()
if test_images:
    get_current_test_image()

# =============================================================================
# Voice Command Queue
# =============================================================================

voice_queue = queue.Queue()
voice_listener = None
last_voice_command = None

# =============================================================================
# Motor Controller Initialization
# =============================================================================

motor_controller = None
motor_controller_available = False

try:
    motor_controller = MotorController(port="/dev/ttyACM0", timeout=5.0)
    motor_controller_available = True
    print("✓ Motor controller connected on /dev/ttyACM0")

    # Safety startup: clear any stuck state
    try:
        motor_controller.stop()
        motor_controller._send_command("NEUTRAL")
        print("✓ Safety startup: motors stopped, claw neutralized")
    except Exception as e:
        print(f"⚠ Safety startup issue: {e}")

except Exception as e:
    print(f"⚠ Motor controller unavailable: {e}")
    print("  Web UI will still work, but movement commands will log only (no motor execution)")

# =============================================================================
# Camera Capture (ConcurrentCapture for Astra Pro RGB+Depth)
# =============================================================================

concurrent_capture = None
latest_frame = None
latest_depth_frame = None

try:
    from concurrent_capture import ConcurrentCapture
    concurrent_capture = ConcurrentCapture('./depth_wrapper')
    print("✓ ConcurrentCapture RGB+Depth initialized")
except Exception as e:
    print(f"⚠ ConcurrentCapture unavailable: {e}")

def poll_camera_frames():
    """Non-blocking poll of RGB and depth frames from ConcurrentCapture."""
    global concurrent_capture, latest_frame, latest_depth_frame

    if concurrent_capture is None:
        return

    try:
        rgb_frame, depth_frame = concurrent_capture.get_frames()
        if rgb_frame is not None:
            latest_frame = rgb_frame
        if depth_frame is not None:
            latest_depth_frame = depth_frame
    except Exception as e:
        print(f"⚠ Frame poll error: {e}")

def get_depth_at_point(pixel_x, pixel_y):
    """Get depth value (in mm) at specific pixel coordinates from latest depth frame."""
    global latest_depth_frame

    if latest_depth_frame is None:
        return None

    try:
        depth_map = latest_depth_frame.depth_map  # uint16, values in mm
        # Clamp to valid range
        x = max(0, min(int(pixel_x), depth_map.shape[1] - 1))
        y = max(0, min(int(pixel_y), depth_map.shape[0] - 1))
        depth_mm = int(depth_map[y, x])
        return depth_mm if depth_mm > 0 else None  # Return None for invalid/zero values
    except Exception as e:
        print(f"⚠ Depth read error at ({pixel_x}, {pixel_y}): {e}")
        return None

# =============================================================================
# Video Recorder Initialization
# =============================================================================

video_recorder = VideoRecorder()
print("✓ Video recorder initialized")

# =============================================================================
# Control State
# =============================================================================

@dataclass
class ControlState:
    """Current robot control state."""
    status: str  # IDLE, READY, LOCATING, GRASPING, STOPPED
    status_message: str  # User-facing status message
    camera_available: bool  # Whether camera feed is streaming
    emergency_stopped: bool  # Emergency stop active
    last_command: Optional[str]  # Last movement command (forward, back, left, right, stop)
    timestamp: float

control_state = ControlState(
    status="IDLE",
    status_message="Ready to locate your item...",
    camera_available=False,
    emergency_stopped=False,
    last_command=None,
    timestamp=time.time()
)

# Inference state tracking for real-time UI updates
inference_state = {
    "active": False,
    "current_step": None,  # "molmopoint" or "molmo2er"
    "steps": {
        "molmopoint": {
            "state": "pending",  # pending, running, done, error
            "elapsed_ms": 0,
            "latency_ms": None,
            "grasp_point": None
        },
        "molmo2er": {
            "state": "pending",
            "elapsed_ms": 0,
            "latency_ms": None,
            "approach_angle": None,
            "surface_type": None,
            "obstacles": None,
            "reasoning": None
        }
    },
    "error": None
}

# =============================================================================
# Model Warm-up (Pre-load Molmo2-ER on startup)
# =============================================================================

def warm_up_molmo2er():
    """Pre-load Molmo2-ER model on GPU to avoid cold-start delay on first inference."""
    import requests

    if not test_images or not current_test_image:
        print("⚠ Molmo2-ER warm-up skipped: no test images available")
        return

    try:
        print("[WARM-UP] Starting Molmo2-ER model pre-load...")
        molmo2er_url = "https://brendanworks--molmo2-er-grasp-reasoning-fastapi-app.modal.run"
        payload = {
            "image_base64": current_test_image["base64"],
            "object_type": "shoe",
            "grasp_point": [320, 240]
        }

        # Start job
        job_resp = requests.post(
            f"{molmo2er_url}/api/grasp-reason",
            json=payload,
            timeout=30
        )
        job_resp.raise_for_status()
        job_id = job_resp.json().get("job_id")

        if not job_id:
            print("⚠ Molmo2-ER warm-up: no job_id returned")
            return

        # Poll for completion (max 100s to cover cold start)
        max_time = 100
        poll_interval = 3
        elapsed = 0
        start = time.time()

        while elapsed < max_time:
            time.sleep(poll_interval)
            elapsed = time.time() - start

            poll_resp = requests.get(
                f"{molmo2er_url}/api/grasp-reason/{job_id}",
                timeout=10
            )
            poll_resp.raise_for_status()
            status = poll_resp.json().get("status")

            if status == "complete":
                print(f"✓ Molmo2-ER warm-up complete in {elapsed:.1f}s (model loaded on GPU)")
                return
            elif status in ["error", "failed"]:
                print(f"⚠ Molmo2-ER warm-up failed: {status}")
                return

        print(f"⚠ Molmo2-ER warm-up timeout after {elapsed:.1f}s")

    except Exception as e:
        print(f"⚠ Molmo2-ER warm-up error: {e}")

# Run warm-up in background thread on startup
def run_warmup_thread():
    """Run model warm-up in background so Flask starts immediately."""
    warmup_thread = threading.Thread(target=warm_up_molmo2er, daemon=True)
    warmup_thread.start()

# Status message progression (legacy)
STATUS_MESSAGES = [
    "Ready to locate your item...",
    "I'm looking for your item...",
    "I found your item...",
    "Planning the best grasp...",
    "Ready to grasp"
]

current_message_index = 0

# =============================================================================
# Flask Routes
# =============================================================================

@app.route("/")
def index():
    """Serve the control UI with fully populated dummy data."""
    pipeline_state = get_pipeline_state()
    stage_msg, stage_model = get_stage_message(pipeline_state)
    return render_template("robot_control.html",
        system        = get_system_status(),
        pipeline_steps= get_pipeline_steps(),
        stage_msg     = stage_msg,
        stage_model   = stage_model,
        grasp         = get_grasp_plan(),
        depth         = get_depth_stats(),
        hint          = get_detection_hint(),
        progress      = get_inference_progress(),
        camera_url    = "/api/camera/frame",
        depth_url     = "/api/depth/frame",
    )

# =============================================================================
# Test Image Routes
# =============================================================================

@app.route("/api/camera/frame", methods=["GET"])
def camera_frame():
    """Serve camera frame (from test image in dev mode)."""
    if current_test_image:
        img_path = current_test_image["path"]
        with open(img_path, "rb") as f:
            return Response(f.read(), mimetype="image/jpeg")
    else:
        return jsonify({"error": "No test image loaded"}), 404

@app.route("/api/depth/frame", methods=["GET"])
def depth_frame():
    """Serve depth frame (from test image in dev mode, with CSS filter effect)."""
    if current_test_image:
        img_path = current_test_image["path"]
        with open(img_path, "rb") as f:
            return Response(f.read(), mimetype="image/jpeg")
    else:
        return jsonify({"error": "No test image loaded"}), 404

@app.route("/api/test-image/list", methods=["GET"])
def list_test_images():
    """List all available test images."""
    global test_images, current_test_image_idx
    return jsonify({
        "images": [
            {
                "index": i,
                "name": img.name,
                "path": str(img),
                "current": i == current_test_image_idx
            }
            for i, img in enumerate(test_images)
        ],
        "current": current_test_image_idx,
        "total": len(test_images)
    })

@app.route("/api/test-image/select/<int:idx>", methods=["POST"])
def select_test_image(idx):
    """Select a specific test image by index."""
    global current_test_image_idx, test_images
    if 0 <= idx < len(test_images):
        current_test_image_idx = idx
        get_current_test_image()
        return jsonify({
            "status": "ok",
            "image": current_test_image["name"],
            "index": idx
        })
    else:
        return jsonify({"error": f"Invalid index: {idx}"}), 400

@app.route("/api/test-image/next", methods=["POST"])
def next_image():
    """Cycle to next test image."""
    img = next_test_image()
    if img:
        return jsonify({
            "status": "ok",
            "image": img["name"],
            "index": current_test_image_idx
        })
    else:
        return jsonify({"error": "No test images loaded"}), 404

@app.route("/api/status", methods=["GET"])
def get_status():
    """Return current control state"""
    return jsonify({
        "status": control_state.status,
        "status_message": control_state.status_message,
        "camera_available": control_state.camera_available,
        "emergency_stopped": control_state.emergency_stopped,
        "last_command": control_state.last_command,
        "timestamp": control_state.timestamp
    })

@app.route("/api/inference/state", methods=["GET"])
def get_inference_state():
    """Return current inference progress for real-time UI updates."""
    global inference_state

    # Update depth reading at grasp point if we have a valid grasp point
    response_state = inference_state.copy()
    if inference_state.get("steps", {}).get("molmopoint", {}).get("grasp_point") is not None:
        grasp_point = inference_state["steps"]["molmopoint"]["grasp_point"]
        depth_at_grasp = get_depth_at_point(grasp_point[0], grasp_point[1])
        if depth_at_grasp is not None:
            response_state["depth_at_grasp_mm"] = depth_at_grasp

    return jsonify(response_state)

# =============================================================================
# Video Recording Routes
# =============================================================================

@app.route("/api/record/start", methods=["POST"])
def start_recording():
    """Start video recording"""
    global video_recorder
    try:
        output_path = video_recorder.start()
        print(f"[record] Started: {output_path.name}")
        return jsonify({
            "status": "recording",
            "file": output_path.name,
            "path": str(output_path),
        })
    except RuntimeError as e:
        return jsonify({"status": "error", "message": str(e)}), 409

@app.route("/api/record/stop", methods=["POST"])
def stop_recording():
    """Stop video recording and save file"""
    global video_recorder
    output_path = video_recorder.stop()
    if output_path is None:
        return jsonify({"status": "error", "message": "Not recording"}), 400

    print(f"[record] Stopped: {output_path.name}")
    return jsonify({
        "status": "stopped",
        "file": output_path.name,
        "path": str(output_path),
        "frames": video_recorder.frame_count,
    })

@app.route("/api/record/status", methods=["GET"])
def record_status():
    """Get current recording status"""
    global video_recorder
    return jsonify({
        "is_recording": video_recorder.is_recording,
        "file": video_recorder.output_path.name if video_recorder.output_path else None,
        "frames": video_recorder.frame_count,
    })

@app.route("/api/record/download/<filename>", methods=["GET"])
def download_video(filename):
    """Download recorded video file"""
    from pathlib import Path
    video_path = Path(__file__).parent / "data" / "videos" / filename

    if not video_path.exists():
        return jsonify({"error": "File not found"}), 404

    return Response(
        open(video_path, "rb"),
        mimetype="video/mp4",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.route("/api/command/move", methods=["POST"])
def move_command():
    """Handle movement commands: forward, back, left, right, stop"""
    global motor_controller, motor_controller_available

    data = request.get_json()
    direction = data.get("direction")  # forward, back, left, right, stop

    if control_state.emergency_stopped and direction != "stop":
        return jsonify({"error": "Emergency stop active"}), 423

    if direction not in ["forward", "back", "left", "right", "stop"]:
        return jsonify({"error": f"Unknown direction: {direction}"}), 400

    # Send to motor controller
    motor_result = None
    motor_status = "simulated"

    if motor_controller_available:
        try:
            if direction == "forward":
                motor_result = motor_controller.move_forward()
            elif direction == "back":
                motor_result = motor_controller.move_backward()
            elif direction == "left":
                motor_result = motor_controller.turn_left()
            elif direction == "right":
                motor_result = motor_controller.turn_right()
            elif direction == "stop":
                motor_result = motor_controller.stop()

            motor_status = motor_result.status.value
            if motor_result.status != CommandStatus.OK:
                print(f"⚠ Motor error for {direction}: {motor_result.message}")
                return jsonify({
                    "status": "error",
                    "command": direction,
                    "motor_error": motor_result.message
                }), 500

        except Exception as e:
            print(f"⚠ Exception executing {direction}: {e}")
            motor_controller_available = False
            return jsonify({
                "status": "error",
                "command": direction,
                "error": f"Motor controller error: {e}"
            }), 500
    else:
        print(f"[SIM] Move command: {direction}")

    control_state.last_command = direction
    control_state.timestamp = time.time()

    return jsonify({
        "status": "ok",
        "command": direction,
        "message": f"Moving {direction}",
        "motor_status": motor_status
    })

@app.route("/api/command/claw", methods=["POST"])
def claw_command():
    """Handle claw/gripper commands: open, close, neutral"""
    global motor_controller, motor_controller_available

    # Check emergency stop status
    if control_state.emergency_stopped:
        return jsonify({"error": "Emergency stop active"}), 423

    data = request.get_json()
    action = data.get("action")  # open, close, neutral

    if action not in ["open", "close", "neutral"]:
        return jsonify({"error": f"Unknown claw action: {action}"}), 400

    # Map action to Arduino command
    arduino_command_map = {
        "open": "OPEN",      # 0° - closes the gripper (paradoxical but correct per hardware)
        "close": "CLOSE",    # 180° - opens the gripper physically
        "neutral": "NEUTRAL" # 90° - neutral position
    }

    arduino_cmd = arduino_command_map[action]

    if motor_controller_available:
        try:
            # Send servo command using the motor controller's _send_command method
            result = motor_controller._send_command(arduino_cmd)

            print(f"✓ Claw {action}: {result.status.value} - {result.message}")

            return jsonify({
                "status": "ok",
                "action": action,
                "message": f"Claw {action}",
                "motor_status": result.status.value
            })
        except Exception as e:
            print(f"⚠ Claw error for {action}: {e}")
            return jsonify({
                "status": "error",
                "action": action,
                "error": f"Claw controller error: {e}"
            }), 500
    else:
        print(f"[SIM] Claw {action}")
        return jsonify({
            "status": "ok",
            "action": action,
            "message": f"Claw {action} (simulated)"
        })

@app.route("/api/command/emergency-stop", methods=["POST"])
def emergency_stop():
    """Emergency stop - cuts all power to motors and interrupts state machine"""
    global motor_controller, motor_controller_available, global_sm, global_sm_lock

    control_state.emergency_stopped = True
    control_state.status = "STOPPED"
    control_state.status_message = "🛑 EMERGENCY STOP ACTIVE"
    control_state.last_command = "stop"
    control_state.timestamp = time.time()

    # Request state machine stop (software flow control)
    with global_sm_lock:
        if global_sm:
            print("[EMERGENCY] Requesting state machine stop")
            global_sm.request_stop()

    # Send emergency stop signal to motor controller (hardware control)
    if motor_controller_available:
        try:
            result = motor_controller.stop()
            print(f"EMERGENCY STOP ACTIVATED - Motor response: {result.status.value}")
        except Exception as e:
            print(f"⚠ Emergency stop failed to send to motor controller: {e}")
    else:
        print("EMERGENCY STOP ACTIVATED [SIM]")

    return jsonify({
        "status": "stopped",
        "message": "Emergency stop active - all motors disabled"
    })

@app.route("/api/command/resume", methods=["POST"])
def resume():
    """Resume operation after emergency stop"""
    if not control_state.emergency_stopped:
        return jsonify({"error": "Not in emergency stop state"}), 400

    control_state.emergency_stopped = False
    control_state.status = "IDLE"
    control_state.status_message = "Ready to locate your item..."
    control_state.timestamp = time.time()

    print("Emergency stop cleared - resuming operations")

    return jsonify({
        "status": "resumed",
        "message": "Emergency stop cleared"
    })

# =============================================================================
# Global State Machine Instance (for persistent state across requests)
# =============================================================================

global_sm = None
global_sm_lock = threading.Lock()

# =============================================================================
# Autonomy Sequence Endpoint
# =============================================================================

@app.route("/api/autonomy/start", methods=["POST"])
def start_autonomy():
    """Start autonomous retrieval sequence"""
    global motor_controller, motor_controller_available, global_sm, global_sm_lock

    try:
        # Initialize hardware
        print("\n[AUTONOMY] Starting autonomous sequence...")

        robot = RobotController(verbose=True) if motor_controller_available else None
        inference = DroppedObjectClient()
        depth_cam = concurrent_capture

        # Create state machine
        sm = AutonomyStateMachine(
            robot_controller=robot,
            inference_client=inference,
            depth_camera=depth_cam,
            verbose=True,
        )

        # Store reference for external control (emergency stop, voice commands)
        with global_sm_lock:
            global_sm = sm

        # Update UI state
        control_state.status = "SCAN"
        control_state.status_message = "Starting autonomous sequence..."
        control_state.timestamp = time.time()

        # Start sequence
        sm.start()

        # Run autonomy loop
        max_steps = 300
        step = 0

        while step < max_steps:
            step += 1

            # Check for voice commands (non-blocking)
            try:
                voice_command = voice_queue.get_nowait()
                print(f"[AUTONOMY] Received voice command: {voice_command['intent']}")
                sm.handle_voice_command(voice_command)
            except queue.Empty:
                pass

            # Step the state machine
            sm.step()

            # Update control state
            control_state.status = sm.state.value
            if sm.state == AutonomyState.SCAN:
                control_state.status_message = "Scanning for objects..."
            elif sm.state == AutonomyState.APPROACH:
                control_state.status_message = "Approaching object..."
            elif sm.state == AutonomyState.ALIGN:
                control_state.status_message = "Aligning gripper..."
            elif sm.state == AutonomyState.GRASP:
                control_state.status_message = "Grasping object..."
            elif sm.state == AutonomyState.RETREAT:
                control_state.status_message = "Retreating with object..."
            elif sm.state == AutonomyState.DELIVER:
                control_state.status_message = "Delivering to home..."
            elif sm.state == AutonomyState.DROP:
                control_state.status_message = "Dropping object..."
            elif sm.state == AutonomyState.IDLE:
                control_state.status_message = "Sequence complete!"
            elif sm.state == AutonomyState.ERROR:
                control_state.status_message = "Error in sequence"

            control_state.timestamp = time.time()

            print(f"[AUTONOMY] Step {step:3d}: {sm.state.value.upper()}")

            # Stop at terminal states
            if sm.state in (AutonomyState.IDLE, AutonomyState.ERROR):
                print(f"[AUTONOMY] Sequence reached {sm.state.value.upper()} after {step} steps")
                break

            time.sleep(0.05)

        # Cleanup
        sm.cleanup()

        # Return result
        if sm.state == AutonomyState.IDLE:
            print("[AUTONOMY] ✓ Sequence completed successfully")
            return jsonify({
                "status": "success",
                "final_state": sm.state.value,
                "steps": step,
                "message": "Retrieval successful"
            })
        else:
            print(f"[AUTONOMY] ✗ Sequence failed at state {sm.state.value}")
            return jsonify({
                "status": "failed",
                "final_state": sm.state.value,
                "steps": step,
                "message": f"Sequence stopped at {sm.state.value}"
            }), 500

    except Exception as e:
        print(f"[AUTONOMY] ✗ Exception during sequence: {e}")
        import traceback
        traceback.print_exc()

        control_state.status = "ERROR"
        control_state.status_message = f"Autonomy error: {str(e)}"
        control_state.timestamp = time.time()

        return jsonify({
            "status": "error",
            "final_state": "ERROR",
            "message": str(e)
        }), 500

# =============================================================================
# Inference Control Endpoints (Search, Retrieve, Reset)
# =============================================================================

@app.route("/api/inference/search", methods=["POST"])
def inference_search():
    """Run MolmoPoint + Molmo2-ER inference on current test image."""
    global current_test_image, inference_state

    # Reset state
    inference_state = {
        "active": True,
        "current_step": "molmopoint",
        "steps": {
            "molmopoint": {
                "state": "pending",
                "elapsed_ms": 0,
                "latency_ms": None,
                    "grasp_point": None
            },
            "molmo2er": {
                "state": "pending",
                "elapsed_ms": 0,
                "latency_ms": None,
                    "approach_angle": None,
                "surface_type": None,
                "obstacles": None,
                "reasoning": None
            }
        },
        "error": None
    }

    try:
        print("\n[INFERENCE] Starting inference...", flush=True)

        if not current_test_image:
            raise RuntimeError("No test image loaded")

        # Get object_type from request
        data = request.get_json() or {}
        object_type = data.get("object_type", "object")

        if not object_type or object_type.strip() == "":
            raise RuntimeError("object_type is required")

        print(f"[INFERENCE] Image: {current_test_image['name']}, Object: {object_type}", flush=True)

        # Call MolmoPoint endpoint
        import requests

        inference_state["steps"]["molmopoint"]["state"] = "running"
        overall_start = time.time()
        molmopoint_start = time.time()

        molmopoint_url = "https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run"
        payload = {
            "image_b64": current_test_image["base64"],
            "object_type": object_type
        }

        print(f"[INFERENCE] Calling MolmoPoint...", flush=True)
        resp = requests.post(molmopoint_url, json=payload, timeout=120)
        resp.raise_for_status()

        molmopoint_result = resp.json()
        molmopoint_latency = (time.time() - molmopoint_start) * 1000

        # Update state with MolmoPoint results
        inference_state["steps"]["molmopoint"]["state"] = "done"
        inference_state["steps"]["molmopoint"]["latency_ms"] = molmopoint_latency
        inference_state["steps"]["molmopoint"]["grasp_point"] = molmopoint_result.get("grasp_point")

        grasp_point = molmopoint_result.get("grasp_point")

        # If object not found, return early with null grasp_point
        if grasp_point is None:
            print(f"[INFERENCE] ✗ Object not found: {object_type}", flush=True)
            inference_state["active"] = False
            return jsonify({
                "status": "success",
                "object_type": object_type,
                "grasp_pixel_x": None,
                "grasp_pixel_y": None,
                "bounding_box": molmopoint_result.get("bounding_box"),
                "approach_angle": None,
                "surface_type": None,
                "obstacles": None,
                "reasoning": None,
                "latency_molmopoint_ms": int(molmopoint_latency),
                "latency_molmo2er_ms": 0,
                "latency_ms": int(molmopoint_latency),
                "message": f"Object not found: {object_type}"
            })

        # Validate grasp_point format
        if len(grasp_point) < 2:
            raise RuntimeError(f"Invalid grasp_point format from MolmoPoint: {grasp_point}")

        print(f"[INFERENCE] ✓ MolmoPoint: {object_type} at ({grasp_point[0]:.0f}, {grasp_point[1]:.0f}) in {molmopoint_latency:.0f}ms", flush=True)

        # Now call Molmo2-ER for grasp planning (async with polling)
        print("[INFERENCE] Calling Molmo2-ER...", flush=True)
        inference_state["current_step"] = "molmo2er"
        inference_state["steps"]["molmo2er"]["state"] = "running"
        molmo2er_start = time.time()
        grasp_planning_failed = False

        molmo2er_url = "https://brendanworks--molmo2-er-grasp-reasoning-fastapi-app.modal.run"
        molmo2er_payload = {
            "image_base64": current_test_image["base64"],
            "object_type": object_type,
            "grasp_point": grasp_point
        }

        try:
            # Start the job
            job_resp = requests.post(
                f"{molmo2er_url}/api/grasp-reason",
                json=molmo2er_payload,
                timeout=30
            )
            job_resp.raise_for_status()
            job_data = job_resp.json()
            job_id = job_data.get("job_id")

            if not job_id:
                raise RuntimeError(f"No job_id in Molmo2-ER response: {job_data}")

            print(f"[INFERENCE] Molmo2-ER job started: {job_id}", flush=True)

            # Poll for completion (max 120 seconds hard cutoff)
            max_poll_time = 120
            poll_interval = 2
            elapsed = 0

            while elapsed < max_poll_time:
                time.sleep(poll_interval)
                elapsed += poll_interval

                poll_resp = requests.get(f"{molmo2er_url}/api/grasp-reason/{job_id}", timeout=30)
                poll_resp.raise_for_status()
                poll_data = poll_resp.json()
                status = poll_data.get("status")

                print(f"[INFERENCE] Molmo2-ER job status: {status} (elapsed: {elapsed}s)", flush=True)

                if status == "complete":
                    molmo2er_result = poll_data
                    molmo2er_latency = (time.time() - molmo2er_start) * 1000

                    print(f"[INFERENCE] ✓ Molmo2-ER complete in {molmo2er_latency:.0f}ms", flush=True)

                    # Extract grasp planning data
                    grasp_reasoning = molmo2er_result.get("result", {})
                    approach_angle = grasp_reasoning.get("approach_angle", "unknown")
                    surface_type = grasp_reasoning.get("surface_type", "unknown")
                    obstacles = grasp_reasoning.get("obstacles", "none")
                    reasoning = grasp_reasoning.get("reasoning", "")

                    # Update state with Molmo2-ER results
                    inference_state["steps"]["molmo2er"]["state"] = "done"
                    inference_state["steps"]["molmo2er"]["latency_ms"] = molmo2er_latency
                    inference_state["steps"]["molmo2er"]["approach_angle"] = approach_angle
                    inference_state["steps"]["molmo2er"]["surface_type"] = surface_type
                    inference_state["steps"]["molmo2er"]["obstacles"] = obstacles
                    inference_state["steps"]["molmo2er"]["reasoning"] = reasoning
                    break
                elif status == "error":
                    raise RuntimeError(f"Molmo2-ER job error: {poll_data.get('message')}")
            else:
                raise RuntimeError(f"Molmo2-ER job timed out after {max_poll_time}s")

        except Exception as e:
            error_msg = str(e)
            print(f"[INFERENCE] ✗ Molmo2-ER failed: {error_msg}", flush=True)
            grasp_planning_failed = True
            inference_state["steps"]["molmo2er"]["state"] = "failed"
            molmo2er_latency = (time.time() - molmo2er_start) * 1000
            inference_state["steps"]["molmo2er"]["latency_ms"] = molmo2er_latency

        # If grasp planning failed, return error response
        if grasp_planning_failed:
            error_msg = str(list(inference_state["steps"]["molmo2er"].values())[-1]) if "molmo2er" in inference_state["steps"] else "Unknown error"
            print(f"[INFERENCE] Grasp planning failed for {object_type} (elapsed: {molmo2er_latency:.0f}ms)", flush=True)
            inference_state["active"] = False
            return jsonify({
                "status": "grasp_planning_failed",
                "object_type": object_type,
                "grasp_pixel_x": grasp_point[0],
                "grasp_pixel_y": grasp_point[1],
                "latency_molmopoint_ms": int(molmopoint_latency),
                "latency_molmo2er_ms": int(molmo2er_latency),
                "latency_ms": int(molmopoint_latency + molmo2er_latency),
                "message": "Grasp planning failed"
            })

        total_latency = molmopoint_latency + molmo2er_latency

        # Mark inference as complete
        inference_state["active"] = False

        # Get depth at grasp point for distance indicator
        depth_at_grasp = get_depth_at_point(grasp_point[0], grasp_point[1])
        if depth_at_grasp is not None:
            inference_state["depth_at_grasp_mm"] = depth_at_grasp

        return jsonify({
            "status": "success",
            "stage": "SCAN",
            "image": current_test_image["name"],
            "object_type": object_type,
            "grasp_pixel_x": grasp_point[0],
            "grasp_pixel_y": grasp_point[1],
            "bounding_box": molmopoint_result.get("bounding_box"),
            "approach_angle": approach_angle,
            "surface_type": surface_type,
            "obstacles": obstacles,
            "reasoning": reasoning,
            "latency_molmopoint_ms": int(molmopoint_latency),
            "latency_molmo2er_ms": int(molmo2er_latency),
            "latency_ms": int(total_latency),
            "depth_at_grasp_mm": depth_at_grasp,
            "message": f"Detected {object_type}"
        })

    except Exception as e:
        print(f"[INFERENCE] ✗ Error: {e}", flush=True)
        import traceback
        traceback.print_exc()

        inference_state["active"] = False
        inference_state["error"] = str(e)

        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route("/api/inference/retrieve", methods=["POST"])
def inference_retrieve():
    """Full retrieval sequence (calls existing /api/autonomy/start logic)."""
    # Just delegate to the existing autonomy start endpoint
    return start_autonomy()

@app.route("/api/inference/reset", methods=["POST"])
def inference_reset():
    """Reset inference state machine and control state."""
    global global_sm, inference_state

    print("[INFERENCE] Resetting state...")

    # Clear any running inference
    inference_state["active"] = False
    inference_state["current_step"] = None
    inference_state["error"] = None
    inference_state["steps"]["molmopoint"]["state"] = "pending"
    inference_state["steps"]["molmopoint"]["elapsed_ms"] = 0
    inference_state["steps"]["molmopoint"]["latency_ms"] = None
    inference_state["steps"]["molmopoint"]["grasp_point"] = None
    inference_state["steps"]["molmo2er"]["state"] = "pending"
    inference_state["steps"]["molmo2er"]["elapsed_ms"] = 0
    inference_state["steps"]["molmo2er"]["latency_ms"] = None
    inference_state["steps"]["molmo2er"]["approach_angle"] = None
    inference_state["steps"]["molmo2er"]["surface_type"] = None
    inference_state["steps"]["molmo2er"]["obstacles"] = None
    inference_state["steps"]["molmo2er"]["reasoning"] = None

    # Clear any running state machine
    with global_sm_lock:
        global_sm = None

    # Reset control state
    control_state.status = "IDLE"
    control_state.status_message = "Ready to locate your item..."
    control_state.emergency_stopped = False
    control_state.last_command = None
    control_state.timestamp = time.time()

    print("[INFERENCE] ✓ State reset to IDLE")

    return jsonify({
        "status": "reset",
        "message": "State reset to IDLE"
    })

@app.route("/api/state", methods=["GET"])
def get_state():
    """Return full robot state (for canvas/visualization)"""
    return jsonify({
        "status_message": control_state.status_message,
        "robot_x": 0.5,
        "robot_y": 0.8,
        "detected_object": None,
        "emergency_stopped": control_state.emergency_stopped,
        "wifi_strength": 75,
        "camera_available": control_state.camera_available
    })

def camera_feed_generator():
    """Generate MJPEG frames from ConcurrentCapture."""
    import cv2

    while True:
        try:
            poll_camera_frames()

            if latest_frame is None:
                time.sleep(0.033)
                continue

            # Encode to JPEG
            ret, buffer = cv2.imencode('.jpg', latest_frame)
            if not ret:
                time.sleep(0.033)
                continue

            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n'
                   b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n'
                   + frame_bytes + b'\r\n')

            time.sleep(0.033)  # ~30 FPS
        except Exception as e:
            print(f"⚠ Frame generator error: {e}")
            time.sleep(0.033)


@app.route("/video_feed", methods=["GET"])
def video_feed():
    """Stream live RGB video from Astra Pro via ConcurrentCapture."""
    return Response(camera_feed_generator(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route("/api/camera/frame", methods=["GET"])
def get_camera_frame():
    """Return a single JPEG frame (non-blocking snapshot)."""
    global latest_frame

    poll_camera_frames()

    if latest_frame is None:
        return jsonify({"error": "Camera not available"}), 503

    try:
        import cv2
        ret, buffer = cv2.imencode('.jpg', latest_frame)
        if not ret:
            return jsonify({"error": "Encode failed"}), 500
        return Response(buffer.tobytes(), mimetype="image/jpeg")
    except Exception as e:
        print(f"⚠ Frame capture error: {e}")
        return jsonify({"error": f"Frame capture failed: {e}"}), 500


@app.route("/api/depth/frame", methods=["GET"])
def get_depth_frame():
    """Return colorized depth map as JPEG (blue=close, red=far)."""
    import numpy as np
    global latest_depth_frame

    poll_camera_frames()

    if latest_depth_frame is None:
        return jsonify({"error": "Depth not available"}), 503

    try:
        depth_map = latest_depth_frame.depth_map

        # Find valid depth values (non-zero)
        valid_depths = depth_map[depth_map > 0]

        if len(valid_depths) == 0:
            # No valid depth data, return black frame
            black_frame = np.zeros((depth_map.shape[0], depth_map.shape[1], 3), dtype=np.uint8)
            ret, buffer = cv2.imencode('.jpg', black_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            return Response(buffer.tobytes(), mimetype='image/jpeg')

        # Normalize using 2nd-98th percentile for better contrast
        p2 = np.percentile(valid_depths, 2)
        p98 = np.percentile(valid_depths, 98)

        # Clamp and scale to 0-255
        depth_normalized = np.clip(depth_map, p2, p98)
        depth_normalized = ((depth_normalized - p2) / (p98 - p2) * 255).astype(np.uint8)

        # Apply TURBO colormap (blue=close, red=far)
        depth_colored = cv2.applyColorMap(depth_normalized, cv2.COLORMAP_TURBO)

        # Encode as JPEG
        ret, buffer = cv2.imencode('.jpg', depth_colored, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ret:
            return jsonify({"error": "Encode failed"}), 500

        return Response(buffer.tobytes(), mimetype='image/jpeg')
    except Exception as e:
        print(f"⚠ Depth frame error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Depth capture failed: {e}"}), 500

@app.route("/api/depth/data", methods=["GET"])
def get_depth_data():
    """Return raw depth data as JSON with statistics and grid."""
    import numpy as np
    global latest_depth_frame

    poll_camera_frames()

    if latest_depth_frame is None:
        return jsonify({"error": "Depth not available"}), 503

    try:
        depth_map = latest_depth_frame.depth_map  # uint16, mm

        # Get valid depth values (non-zero)
        valid_depths = depth_map[depth_map > 0]

        if len(valid_depths) == 0:
            return jsonify({
                "frame_id": latest_depth_frame.frame_id,
                "timestamp_ms": latest_depth_frame.timestamp_ms,
                "shape": depth_map.shape,
                "valid_pixels": 0,
                "statistics": None,
                "grid": None,
                "center_depth_mm": None
            })

        # Statistics
        stats = {
            "min_mm": int(np.min(valid_depths)),
            "max_mm": int(np.max(valid_depths)),
            "mean_mm": float(np.mean(valid_depths)),
            "median_mm": float(np.median(valid_depths)),
            "std_mm": float(np.std(valid_depths))
        }

        # Center depth
        h, w = depth_map.shape
        center_y, center_x = h // 2, w // 2
        center_depth = int(depth_map[center_y, center_x])

        # Subsample depth grid (every 16 pixels) for readability
        grid = depth_map[::16, ::16].astype(int).tolist()

        return jsonify({
            "frame_id": latest_depth_frame.frame_id,
            "timestamp_ms": latest_depth_frame.timestamp_ms,
            "shape": [h, w],
            "valid_pixels": int(len(valid_depths)),
            "statistics": stats,
            "center_depth_mm": center_depth,
            "grid_subsampled": {
                "spacing_pixels": 16,
                "values": grid
            }
        })
    except Exception as e:
        print(f"⚠ Depth data error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Depth data failed: {e}"}), 500

@app.route("/api/simulate/detect", methods=["POST"])
def simulate_detect():
    """Simulate object detection (for demo)"""
    control_state.status = "LOCATING"
    control_state.status_message = "I'm looking for your item..."
    control_state.timestamp = time.time()

    print("[SIM] Object detection triggered")

    return jsonify({
        "status": "detecting",
        "message": "Starting detection simulation"
    })

@app.route("/api/simulate/reset", methods=["POST"])
def simulate_reset():
    """Reset simulation state"""
    control_state.status = "IDLE"
    control_state.status_message = "Ready to locate your item..."
    control_state.timestamp = time.time()

    print("[SIM] State reset")

    return jsonify({
        "status": "reset",
        "message": "State reset to IDLE"
    })

@app.route("/api/logs", methods=["GET"])
def get_logs():
    """Return debug logs (stub for now)"""
    return jsonify({
        "logs": [
            {"timestamp": "00:00", "level": "INFO", "message": "System initialized"},
            {"timestamp": "00:01", "level": "STATE", "message": f"Status: {control_state.status_message}"},
            {"timestamp": "00:02", "level": "OUTPUT", "message": "Ready for input"}
        ]
    })

@app.route("/api/voice/status", methods=["GET"])
def voice_status():
    """Return voice command system status"""
    global voice_listener, last_voice_command
    return jsonify({
        "listener_active": voice_listener is not None,
        "last_command": last_voice_command,
        "last_object_query": global_sm.last_object_query if global_sm else None
    })

@app.route("/api/voice/toggle", methods=["POST"])
def voice_toggle():
    """Toggle voice listening on/off"""
    global voice_listener

    if voice_listener is None:
        print("[VOICE] Listener not available (faster-whisper not installed)")
        return jsonify({
            "status": "unavailable",
            "message": "Voice listener not installed",
            "enabled": False
        }), 503

    # For now, we can't pause/resume the listener thread without more complex threading
    # This is a placeholder for future enhancement
    # Currently, the listener always runs in the background

    is_enabled = voice_listener is not None
    print(f"[VOICE] Toggle requested, listener state: {is_enabled}")

    return jsonify({
        "status": "ok",
        "message": "Voice listener is always running" if is_enabled else "Voice listener not available",
        "enabled": is_enabled
    })

@app.route("/api/camera/stream")
def camera_stream():
    """
    MJPEG stream endpoint for live camera feed.

    TODO: Integrate with actual Jetson camera
    Currently returns placeholder/mock data.

    When integrated:
      • Connect to OrbbecSDK (depth camera RGB output)
      • Or use OpenCV VideoCapture from /dev/video0
      • Stream as MJPEG with boundary markers
    """
    def generate_frames():
        # TODO: Replace with actual camera feed from Jetson
        # For now, just yield a placeholder
        while True:
            # In real implementation:
            # frame = camera.read()
            # _, jpeg = cv2.imencode('.jpg', frame)
            # yield (b'--frame\r\n'
            #        b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')

            # Placeholder - just sleep
            time.sleep(1)
            yield b''

    return "Placeholder camera stream endpoint"
    # return Response(generate_frames(),
    #                mimetype='multipart/x-mixed-replace; boundary=frame')

# =============================================================================
# Shutdown Handler
# =============================================================================

def shutdown_handler():
    """Clean up motor controller on exit"""
    global motor_controller, motor_controller_available
    if motor_controller_available and motor_controller:
        try:
            motor_controller.close()
            print("✓ Motor controller connection closed")
        except Exception as e:
            print(f"⚠ Error closing motor controller: {e}")

import atexit
atexit.register(shutdown_handler)

# =============================================================================
# Voice Command Listener
# =============================================================================

def start_voice_listener():
    """Start the voice command listener in a background thread."""
    global voice_listener, last_voice_command

    try:
        from bot.voice_commands import VoiceCommandListener

        print("[VOICE] Initializing voice listener (tiny model)...")
        voice_listener = VoiceCommandListener(model_size="tiny", device="cpu")
        print("[VOICE] ✓ Voice listener initialized")

        def voice_callback(command_dict):
            """Callback that queues voice commands."""
            global last_voice_command
            last_voice_command = command_dict
            print(f"[VOICE] Command received: {command_dict['intent']} - {command_dict.get('object_query', '')}")
            voice_queue.put(command_dict)
            return True

        # Start listener in daemon thread
        listener_thread = threading.Thread(
            target=voice_listener.listen_loop,
            args=(voice_callback,),
            daemon=True,
            name="VoiceListenerThread"
        )
        listener_thread.start()
        print("[VOICE] ✓ Listener thread started")

    except ImportError:
        print("[VOICE] ⚠ faster-whisper not installed, voice commands disabled")
        print("[VOICE]    Install with: pip install faster-whisper sounddevice numpy")
        voice_listener = None

# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    print("""
    ╔═══════════════════════════════════════════════════════════╗
    ║         AccessBot Live Control Interface                 ║
    ║                                                           ║
    ║  🎮 Starting control server on http://localhost:5002     ║
    ║                                                           ║
    ║  Features:                                               ║
    ║    • Live RGB camera feed                               ║
    ║    • Real-time inference status                         ║
    ║    • Movement controls (arrows)                         ║
    ║    • Emergency stop button                              ║
    ║    • Powered by Ai2 branding                            ║
    ║                                                           ║
    ║  Press Ctrl+C to stop                                    ║
    ╚═══════════════════════════════════════════════════════════╝
    """)

    # Start model warm-up in background (loads Molmo2-ER on GPU)
    run_warmup_thread()

    # Start voice command listener
    start_voice_listener()

    app.run(host="0.0.0.0", port=5002, debug=False, threaded=True)
