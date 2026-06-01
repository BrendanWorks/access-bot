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

# Set Modal endpoints if not already set
if not os.environ.get("DROPPED_OBJECT_ENDPOINT"):
    os.environ["DROPPED_OBJECT_ENDPOINT"] = "https://brendanworks--molmo2-er-grasp-reasoning-fastapi-app.modal.run"

from flask import Flask, render_template, jsonify, request, Response
import time
import threading
from dataclasses import dataclass
from typing import Optional
import cv2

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

# Status message progression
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
        camera_url    = get_camera_feed_url(),
        depth_url     = get_depth_feed_url(),
    )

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
    """Emergency stop - cuts all power to motors"""
    global motor_controller, motor_controller_available

    control_state.emergency_stopped = True
    control_state.status = "STOPPED"
    control_state.status_message = "🛑 EMERGENCY STOP ACTIVE"
    control_state.last_command = "stop"
    control_state.timestamp = time.time()

    # Send emergency stop signal to motor controller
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
    global motor_controller, motor_controller_available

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
    """Run SCAN state only to detect object without full retrieval."""
    global motor_controller, motor_controller_available

    try:
        import sys
        print("\n[INFERENCE] Starting SCAN-only search...", flush=True)
        sys.stderr.flush()

        # Check what classifiers are available
        molmo_endpoint = os.environ.get("MOLMO_CLASSIFIER_ENDPOINT", "")
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
        use_molmo = bool(molmo_endpoint)
        use_claude = bool(anthropic_key)

        print(f"[INFERENCE] Available classifiers:", flush=True)
        print(f"  Molmo-7B-D: {'✓' if use_molmo else '✗'} ({molmo_endpoint or 'not configured'})", flush=True)
        print(f"  Claude (fallback): {'✓' if use_claude else '✗'}", flush=True)

        if not use_molmo and not use_claude:
            raise RuntimeError(
                "No classifiers available. Set either MOLMO_CLASSIFIER_ENDPOINT or ANTHROPIC_API_KEY."
            )

        # Initialize hardware
        print("[INFERENCE] Initializing RobotController...", flush=True)
        robot = RobotController(verbose=True) if motor_controller_available else None
        print("[INFERENCE] ✓ RobotController initialized", flush=True)

        print("[INFERENCE] Initializing DroppedObjectClient...", flush=True)
        inference = DroppedObjectClient()
        print("[INFERENCE] ✓ DroppedObjectClient initialized", flush=True)

        print("[INFERENCE] Using existing ConcurrentCapture...", flush=True)
        depth_cam = concurrent_capture
        print("[INFERENCE] ✓ ConcurrentCapture retrieved", flush=True)

        # Create state machine
        print("[INFERENCE] Creating AutonomyStateMachine...", flush=True)
        sm = AutonomyStateMachine(
            robot_controller=robot,
            inference_client=inference,
            depth_camera=depth_cam,
            verbose=True,
        )
        print("[INFERENCE] ✓ AutonomyStateMachine created", flush=True)

        # Update UI state
        control_state.status = "SCAN"
        control_state.status_message = "Searching for object..."
        control_state.timestamp = time.time()

        # Start sequence
        print("[INFERENCE] Starting state machine...", flush=True)
        sm.start()
        print("[INFERENCE] ✓ State machine started", flush=True)

        # Run SCAN state only
        max_steps = 50
        step = 0

        print("[INFERENCE] Starting SCAN loop (max 50 steps)...", flush=True)
        while step < max_steps:
            step += 1
            print(f"[INFERENCE] Step {step}: state={sm.state.value}", flush=True)
            sm.step()

            if sm.state == AutonomyState.SCAN:
                control_state.status_message = "Scanning for objects..."
            else:
                # SCAN complete, stop stepping
                print(f"[INFERENCE] SCAN state exited: {sm.state.value}")
                break

            time.sleep(0.05)

        print(f"[INFERENCE] Completed {step} steps, final state: {sm.state.value}")
        print(f"[INFERENCE] Scan result: {sm.scan_result}")

        # Cleanup
        sm.cleanup()

        # Return scan result
        if sm.scan_result:
            print(f"[INFERENCE] ✓ Search complete: {sm.scan_result.object_type}")
            control_state.status = "READY"
            control_state.status_message = f"Found: {sm.scan_result.object_type}"
            control_state.timestamp = time.time()

            return jsonify({
                "status": "success",
                "state": sm.state.value,
                "object_type": sm.scan_result.object_type,
                "confidence": sm.scan_result.confidence,
                "source": sm.scan_result.source,
                "apriltag_detected": sm.scan_result.source == "apriltag",
                "grasp_pixel_x": sm.scan_result.grasp_pixel_x,
                "grasp_pixel_y": sm.scan_result.grasp_pixel_y,
                "approach_angle_degrees": sm.scan_result.approach_angle_degrees,
                "message": f"Detected {sm.scan_result.object_type}"
            })
        else:
            print(f"[INFERENCE] ✗ Search failed: no inference result")
            control_state.status = "IDLE"
            control_state.status_message = "Search failed - no object detected"
            control_state.timestamp = time.time()

            return jsonify({
                "status": "failed",
                "state": sm.state.value,
                "message": "No object detected"
            }), 404

    except Exception as e:
        print(f"[INFERENCE] ✗ Search error: {e}")
        import traceback
        tb = traceback.format_exc()
        print(f"[INFERENCE] Full traceback:\n{tb}")

        control_state.status = "ERROR"
        control_state.status_message = f"Search error: {str(e)}"
        control_state.timestamp = time.time()

        return jsonify({
            "status": "error",
            "message": str(e),
            "traceback": tb
        }), 500

@app.route("/api/inference/retrieve", methods=["POST"])
def inference_retrieve():
    """Full retrieval sequence (calls existing /api/autonomy/start logic)."""
    # Just delegate to the existing autonomy start endpoint
    return start_autonomy()

@app.route("/api/inference/reset", methods=["POST"])
def inference_reset():
    """Reset inference state machine and control state."""
    global global_sm

    print("[INFERENCE] Resetting state...")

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

@app.route("/api/inference/state", methods=["GET"])
def inference_state():
    """Get current inference/control state for UI polling."""
    return jsonify({
        "status": control_state.status,
        "status_message": control_state.status_message,
        "emergency_stopped": control_state.emergency_stopped,
        "last_command": control_state.last_command,
        "timestamp": control_state.timestamp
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

    app.run(host="0.0.0.0", port=5002, debug=False)
