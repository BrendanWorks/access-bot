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
import subprocess
from pathlib import Path

# Modal endpoint URLs and proxy-auth headers come from the environment / .env.
# Imported first so .env is loaded before bot/config.py reads os.environ.
from bot.endpoints import MOLMO2ER_ENDPOINT, modal_auth_headers

from flask import Flask, render_template, jsonify, request, Response
import time
import threading
import queue
import logging
import traceback
from dataclasses import dataclass
from typing import Optional
import cv2
import base64

# Configure logging for diagnostic output
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
logger = logging.getLogger(__name__)

from bot.motor_controller import MotorController, CommandStatus
from bot.video_recorder import VideoRecorder, InferenceOverlay

# Wrap autonomy import to catch import-time failures
try:
    from bot.autonomy import AutonomyStateMachine, AutonomyState
except Exception as e:
    print(f"[IMPORT ERROR] Failed to import bot.autonomy: {e}", flush=True)
    traceback.print_exc()
    raise

from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera
from bot.grasp_executor import GraspExecutor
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
    import traceback
    print(f"⚠ Motor controller unavailable: {type(e).__name__}: {e}")
    traceback.print_exc()
    print("  Web UI will still work, but movement commands will log only (no motor execution)")

# Resolved value of the availability flag at startup
print(f"[INIT] motor_controller_available = {motor_controller_available}", flush=True)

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

def get_depth_at_point(pixel_x, pixel_y, rgb_width, rgb_height):
    """Get depth value (in mm) at specific pixel coordinates from latest depth frame.

    Uses adaptive neighborhood search (5x5 first, then 7x7 if needed) with median filtering.
    Allows up to 50% invalid pixels in neighborhood before expanding search area.

    Args:
        pixel_x, pixel_y: Grasp point coordinates in RGB frame space
        rgb_width, rgb_height: RGB frame dimensions (e.g., 1280x720)
    """
    import numpy as np
    global latest_depth_frame

    if latest_depth_frame is None:
        return None

    try:
        depth_map = latest_depth_frame.depth_map  # uint16, values in mm
        depth_h, depth_w = depth_map.shape[:2]

        # Log depth frame statistics
        logger.debug(f"[DEPTH_MAP_STATS] shape={depth_map.shape}, min={depth_map.min()}, max={depth_map.max()}, non_zero_count={np.count_nonzero(depth_map)}, dtype={depth_map.dtype}")

        # Log input parameters
        logger.debug(f"[DEPTH_DEBUG] Input: pixel=({pixel_x:.1f}, {pixel_y:.1f}), rgb=({rgb_width}×{rgb_height})")

        # Map RGB coordinates to depth frame coordinates
        x = max(0, min(int(pixel_x * depth_w / rgb_width), depth_w - 1))
        y = max(0, min(int(pixel_y * depth_h / rgb_height), depth_h - 1))

        logger.debug(f"[DEPTH_DEBUG] Mapped: depth_coord=({x}, {y}), depth_shape={depth_map.shape}")

        # Try 5x5 neighborhood first
        x_min = max(0, x - 2)
        x_max = min(depth_w - 1, x + 2)
        y_min = max(0, y - 2)
        y_max = min(depth_h - 1, y + 2)

        neighborhood_5x5 = depth_map[y_min:y_max+1, x_min:x_max+1]
        non_zero_5x5 = neighborhood_5x5[neighborhood_5x5 > 0]
        threshold_5x5 = int(neighborhood_5x5.size * 0.5)
        passed_5x5 = len(non_zero_5x5) >= neighborhood_5x5.size * 0.5

        logger.debug(f"[DEPTH_DEBUG] 5×5 neighborhood: size={neighborhood_5x5.size}, non_zero_count={len(non_zero_5x5)}, threshold={threshold_5x5}, passed={passed_5x5}")

        # If 5x5 has at least 50% valid values, use it
        if passed_5x5:
            depth_mm = int(np.median(non_zero_5x5))
            logger.debug(f"[DEPTH_DEBUG] 5×5 SUCCESS: median={depth_mm}mm")
            return depth_mm if depth_mm > 0 else None

        # Otherwise, try 7x7 neighborhood (more permissive)
        x_min = max(0, x - 3)
        x_max = min(depth_w - 1, x + 3)
        y_min = max(0, y - 3)
        y_max = min(depth_h - 1, y + 3)

        neighborhood_7x7 = depth_map[y_min:y_max+1, x_min:x_max+1]
        non_zero_7x7 = neighborhood_7x7[neighborhood_7x7 > 0]
        threshold_7x7 = int(neighborhood_7x7.size * 0.25)
        passed_7x7 = len(non_zero_7x7) >= neighborhood_7x7.size * 0.25

        logger.debug(f"[DEPTH_DEBUG] 7×7 neighborhood: size={neighborhood_7x7.size}, non_zero_count={len(non_zero_7x7)}, threshold={threshold_7x7}, passed={passed_7x7}")

        # If 7x7 has at least 25% valid values, use it
        if passed_7x7:
            depth_mm = int(np.median(non_zero_7x7))
            logger.debug(f"[DEPTH_DEBUG] 7×7 SUCCESS: median={depth_mm}mm")
            return depth_mm if depth_mm > 0 else None

        # No valid depth in either neighborhood
        logger.debug(f"[DEPTH_DEBUG] FAIL: Both 5×5 and 7×7 neighborhoods have insufficient valid depth")
        return None
    except Exception as e:
        logger.error(f"[DEPTH_DEBUG] EXCEPTION at ({pixel_x}, {pixel_y}): {type(e).__name__}: {e}")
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
            "start_time": None,  # Timestamp when step started (for live elapsed_ms)
            "elapsed_ms": 0,
            "latency_ms": None,
            "grasp_point": None
        },
        "molmo2er": {
            "state": "pending",
            "start_time": None,  # Timestamp when step started (for live elapsed_ms)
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

# Guards all mutations of inference_state and the deepcopy in the state
# endpoint. Keep critical sections minimal — just the dict mutation or copy.
# Never hold this lock around network calls, inference, or camera reads:
# if it's held during a Modal cold start, every poll blocks and the UI freezes.
inference_state_lock = threading.Lock()

# =============================================================================
# Model Warm-up (Pre-load Molmo2-ER on startup)
# =============================================================================

def warm_up_molmo2er():
    """Pre-load Molmo2-ER model on GPU to avoid cold-start delay on first inference."""
    import requests

    # The test-image folder only exists on the dev Mac, so on the Jetson this
    # used to skip every time. Fall back to a small grey frame: the point is
    # to load the model onto a GPU, not to get a useful answer.
    try:
        if current_test_image:
            warmup_b64 = current_test_image["base64"]
        else:
            import numpy as np
            ok, jpg = cv2.imencode(".jpg", np.full((240, 320, 3), 128, dtype=np.uint8))
            if not ok:
                print("⚠ Molmo2-ER warm-up skipped: could not encode placeholder image")
                return
            warmup_b64 = base64.b64encode(jpg.tobytes()).decode("utf-8")

        print("[WARM-UP] Starting Molmo2-ER model pre-load...")
        # Warm the same Molmo2-ER app the pipeline calls (v2, via GraspExecutor).
        # This used to hit the v1 app, which left v2 cold for the first real call.
        if not MOLMO2ER_ENDPOINT:
            print("⚠ Molmo2-ER warm-up skipped: MOLMO2ER_ENDPOINT not set")
            return
        molmo2er_url = MOLMO2ER_ENDPOINT
        payload = {
            "image_base64": warmup_b64,
            "prompt": "Describe this scene in one sentence.",
            "object_type": "shoe",
        }

        # Start job
        job_resp = requests.post(
            f"{molmo2er_url}/api/grasp-reason",
            json=payload,
            headers=modal_auth_headers(),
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
                headers=modal_auth_headers(),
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
# Version/Build Info
# =============================================================================

def get_git_commit():
    """Get current git commit hash (short, 7 chars)."""
    try:
        return subprocess.check_output(
            ['git', 'rev-parse', '--short', 'HEAD'],
            cwd=os.path.dirname(__file__)
        ).decode().strip()
    except Exception as e:
        print(f"[VERSION] Could not get git commit: {e}")
        return "unknown"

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
        git_hash      = get_git_commit(),
    )

# =============================================================================
# Test Image Routes
# =============================================================================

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

@app.route("/api/wifi-ssid", methods=["GET"])
def get_wifi_ssid():
    """Return the Jetson's connected WiFi SSID and signal strength (0-100) via nmcli."""
    try:
        result = subprocess.run(['nmcli', '-t', '-f', 'active,ssid,signal', 'dev', 'wifi'],
                                capture_output=True, text=True, timeout=5)
        for line in result.stdout.strip().split('\n'):
            if line.startswith('yes:'):
                # Format: "yes:<ssid>:<signal>". rpartition off the trailing
                # numeric signal so an SSID with colons stays intact.
                rest = line[len('yes:'):]
                ssid, _, signal = rest.rpartition(':')
                ssid = ssid.strip()
                signal = int(signal) if signal.strip().isdigit() else None
                return jsonify({'ssid': ssid if ssid else 'No network', 'signal': signal})
        return jsonify({'ssid': 'Not connected', 'signal': None})
    except Exception as e:
        return jsonify({'ssid': 'Unknown', 'signal': None})

@app.route("/api/inference/state", methods=["GET"])
def get_inference_state():
    """Return current inference progress for real-time UI updates."""
    global inference_state
    import copy

    # Deep copy to avoid mutating original state. Lock held only for the
    # copy itself — the depth read below stays outside it.
    with inference_state_lock:
        response_state = copy.deepcopy(inference_state)

    # Compute live elapsed_ms for any running step
    for step_name in ["molmopoint", "molmo2er"]:
        step = response_state.get("steps", {}).get(step_name, {})
        if step.get("state") == "running" and step.get("start_time") is not None:
            step["elapsed_ms"] = int((time.time() - step["start_time"]) * 1000)

    # Update depth reading at grasp point if we have a valid grasp point
    if response_state.get("steps", {}).get("molmopoint", {}).get("grasp_point") is not None:
        grasp_point = response_state["steps"]["molmopoint"]["grasp_point"]

        # Refresh camera frame to avoid stale/missing depth frame
        poll_camera_frames()

        # Diagnostic logging: depth read start
        depth_read_start_time = time.time()
        logger.debug(f"[DEPTH_READ_START] timestamp={depth_read_start_time:.3f}, grasp_point=({grasp_point[0]:.1f}, {grasp_point[1]:.1f})")

        # Log frame age if available
        global latest_depth_frame
        if latest_depth_frame is not None:
            frame_age_ms = (depth_read_start_time * 1000) - latest_depth_frame.timestamp_ms
            logger.debug(f"[DEPTH_FRAME_AGE] frame_id={latest_depth_frame.frame_id}, age_ms={frame_age_ms:.1f}, frame_timestamp_ms={latest_depth_frame.timestamp_ms}")
        else:
            logger.debug(f"[DEPTH_FRAME_MISSING] latest_depth_frame is None")

        # Call depth read with RGB frame dimensions from inference result
        try:
            img_width = response_state.get("steps", {}).get("molmopoint", {}).get("img_width", 1280)
            img_height = response_state.get("steps", {}).get("molmopoint", {}).get("img_height", 720)
            depth_at_grasp = get_depth_at_point(grasp_point[0], grasp_point[1], img_width, img_height)
            depth_read_elapsed_ms = (time.time() - depth_read_start_time) * 1000
            logger.debug(f"[DEPTH_READ_RESULT] depth_mm={depth_at_grasp}, elapsed_ms={depth_read_elapsed_ms:.1f}")

            if depth_at_grasp is not None:
                response_state["depth_at_grasp_mm"] = depth_at_grasp
                logger.debug(f"[DEPTH_WRITTEN] depth_at_grasp_mm={response_state['depth_at_grasp_mm']}")
            else:
                logger.debug(f"[DEPTH_NONE] get_depth_at_point returned None")
        except Exception as e:
            depth_read_elapsed_ms = (time.time() - depth_read_start_time) * 1000
            logger.error(f"[DEPTH_EXCEPTION] exception={type(e).__name__}: {e}, elapsed_ms={depth_read_elapsed_ms:.1f}")

    # Expose live autonomy state so the frontend state-chip row can track it
    # (control_state.status is written each step by start_autonomy()).
    response_state["autonomy_state"] = control_state.status
    response_state["emergency_stopped"] = control_state.emergency_stopped

    return jsonify(response_state)

# =============================================================================
# Video Recording Routes
# =============================================================================

_recording_stop_event = threading.Event()
_recording_thread = None


def _recording_writer_loop():
    """Feed frames to the recorder while it is active.

    VideoRecorder.start() only opens the file; without this loop no frames
    are ever written. Captures ~10 fps and pads with duplicate frames so the
    30fps container plays at real-time speed. Only this thread touches the
    cv2.VideoWriter while recording — stop_recording() signals via the stop
    event and joins this thread before releasing the writer (VideoWriter is
    not thread-safe; a concurrent write+release hangs the process).
    """
    global video_recorder, latest_frame
    import time as _time
    start_t = _time.time()
    while not _recording_stop_event.is_set():
        try:
            poll_camera_frames()
            frame = latest_frame
            if frame is not None:
                state = control_state.status or "IDLE"
                # Target object + model confidence, straight from live state
                overlay = None
                try:
                    with inference_state_lock:
                        steps = inference_state.get("steps", {})
                        obj = steps.get("molmopoint", {}).get("object_type")
                        conf = steps.get("molmo2er", {}).get("confidence")
                    if obj:
                        overlay = InferenceOverlay(object_type=obj, confidence=conf)
                except Exception:
                    overlay = None
                # Pad so frame_count tracks wall time at the recorder's FPS
                target_count = int((_time.time() - start_t) * video_recorder.FPS)
                writes = max(target_count - video_recorder.frame_count, 1)
                for _ in range(min(writes, video_recorder.FPS)):
                    if _recording_stop_event.is_set():
                        break
                    video_recorder.write_frame(frame.copy(), state=state,
                                               inference_result=overlay)
        except Exception as e:
            print(f"[record] Writer loop error: {e}", flush=True)
        _time.sleep(0.1)
    print(f"[record] Writer loop exited ({video_recorder.frame_count} frames)", flush=True)


@app.route("/api/record/start", methods=["POST"])
def start_recording():
    """Start video recording"""
    global video_recorder
    global _recording_thread
    try:
        output_path = video_recorder.start()
        _recording_stop_event.clear()
        _recording_thread = threading.Thread(target=_recording_writer_loop, daemon=True)
        _recording_thread.start()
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
    global video_recorder, _recording_thread
    # Stop the writer thread BEFORE releasing the VideoWriter (not thread-safe)
    _recording_stop_event.set()
    if _recording_thread is not None:
        _recording_thread.join(timeout=5.0)
        _recording_thread = None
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
                motor_result = motor_controller.turn_left_fast()
            elif direction == "right":
                motor_result = motor_controller.turn_right_fast()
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

@app.route("/api/command/servo", methods=["POST"])
def servo_command():
    """Set the claw/pan servo to an explicit angle (0=open, 180=closed).

    Used to tune the grasp hold angle without running a full sequence.
    """
    global motor_controller, motor_controller_available

    if control_state.emergency_stopped:
        return jsonify({"error": "Emergency stop active"}), 423

    data = request.get_json() or {}
    try:
        angle = int(data.get("angle"))
    except (TypeError, ValueError):
        return jsonify({"error": "angle must be an integer 0-180"}), 400

    if angle < 0 or angle > 180:
        return jsonify({"error": f"angle out of range: {angle}"}), 400

    if not motor_controller_available:
        return jsonify({"error": "Motor controller unavailable"}), 503

    try:
        result = motor_controller._send_command(f"S0:{angle}")
        print(f"✓ Servo angle {angle}: {result.status.value}")
        return jsonify({
            "status": "ok",
            "angle": angle,
            "motor_status": result.status.value,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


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

# Guards against a second autonomy run starting while one is in flight.
# /api/autonomy/start blocks for the whole sequence, so the UI looks dead
# and invites re-clicking; without this, each click built its own state
# machine and they fought over the same wheels (July 25 2026).
autonomy_running = False

# =============================================================================
# Autonomy Sequence Endpoint
# =============================================================================

@app.route("/api/autonomy/start", methods=["POST"])
def start_autonomy():
    """Start autonomous retrieval sequence"""
    print("[START_AUTONOMY] Function entered", flush=True)
    global motor_controller, motor_controller_available, global_sm, global_sm_lock, inference_state
    global autonomy_running
    print(f"[START_AUTONOMY] motor_controller_available = {motor_controller_available}", flush=True)

    # Atomic check-and-claim: two clicks must not become two state machines.
    with global_sm_lock:
        if autonomy_running:
            print("[START_AUTONOMY] ✗ Rejected: a sequence is already running", flush=True)
            return jsonify({
                "status": "busy",
                "final_state": control_state.status,
                "message": "A retrieval sequence is already running. Wait for it to finish or hit emergency stop.",
            }), 409
        autonomy_running = True

    try:
        # Get object_type from inference_state (populated by SEARCH)
        # Fallback to "object" if SEARCH hasn't been run yet
        with inference_state_lock:
            object_type = inference_state.get("steps", {}).get("molmopoint", {}).get("object_type", "object")
        print(f"[AUTONOMY] Object type: {object_type}", flush=True)

        # Initialize hardware
        print("\n[AUTONOMY] Starting autonomous sequence...")

        robot = RobotController(verbose=True, motor_controller=motor_controller) if motor_controller_available else None
        inference = DroppedObjectClient()
        depth_cam = concurrent_capture

        # Create state machine with inference + depth-at-point callbacks
        sm = AutonomyStateMachine(
            robot_controller=robot,
            inference_client=inference,
            depth_camera=depth_cam,
            object_type=object_type,
            inference_callback=run_inference_sync,
            depth_at_point_callback=depth_at_point_sync,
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

    finally:
        # Release the claim on every path, including the 500s above, or the
        # robot stays locked out until Flask restarts.
        with global_sm_lock:
            autonomy_running = False
        print("[START_AUTONOMY] Sequence claim released", flush=True)

# =============================================================================
# Synchronous Inference Helper for Autonomy State Machine
# =============================================================================

def run_inference_sync(image_b64, object_type, frame_w=1280, frame_h=720):
    """Synchronous inference pipeline for autonomy state machine.

    Calls GraspExecutor directly without threading or state tracking.
    Used by autonomy._step_scan() to detect objects and plan grasps.

    Args:
        image_b64: Base64-encoded image
        object_type: Type of object (e.g., "prescription bottle")
        frame_w: Image width (default 1280)
        frame_h: Image height (default 720)

    Returns:
        dict with grasp_point, approach_angle, decision, etc.
        Returns {"error": str, "decision": "NO_GO"} on failure
    """
    try:
        print(f"[AUTONOMY-INFERENCE] Running synchronous pipeline for: {object_type}", flush=True)

        executor = GraspExecutor(inference_state=None, frame_width=frame_w, frame_height=frame_h)
        result = executor.execute(image_b64, object_type)

        print(f"[AUTONOMY-INFERENCE] ✓ Pipeline complete: decision={result.get('decision')}", flush=True)
        return result

    except Exception as e:
        print(f"[AUTONOMY-INFERENCE] ✗ Error: {e}", flush=True)
        traceback.print_exc()
        return {
            "error": str(e),
            "decision": "NO_GO",
            "reason": "inference_error",
            "grasp_point": None,
            "approach_angle": None,
        }


def depth_at_point_sync(pixel_x, pixel_y, rgb_width=1280, rgb_height=720):
    """Read depth (mm) at a grasp point for the autonomy state machine.

    Refreshes the latest depth frame, then delegates to get_depth_at_point() — the
    same neighborhood-median read the inference pipeline uses. Reading at the object's
    grasp point (instead of the frame center) avoids the false "no signal" caused by
    the center pixel landing on a no-return region.

    Returns:
        Depth in mm, or None if no valid depth at that point.
    """
    poll_camera_frames()  # refresh global latest_depth_frame
    return get_depth_at_point(pixel_x, pixel_y, rgb_width, rgb_height)

# =============================================================================
# Inference Pipeline Background Thread
# =============================================================================

def _run_inference_pipeline(image_b64, object_type, image_name, frame_w=1280, frame_h=720):
    """Run inference pipeline in background thread.

    Updates inference_state in real-time as each stage progresses.
    Sets MolmoPoint→running, then Molmo2-ER→running, finally both→done.
    """
    global inference_state, concurrent_capture, latest_depth_frame, latest_frame

    try:
        print("\n[INFERENCE-BG] Starting grasp reasoning pipeline...", flush=True)

        # MolmoPoint stage
        print(f"[INFERENCE-BG] Stage 1: MolmoPoint localization...", flush=True)
        molmopoint_start = time.time()
        with inference_state_lock:
            inference_state["steps"]["molmopoint"]["state"] = "running"
            inference_state["steps"]["molmopoint"]["start_time"] = molmopoint_start

        # Initialize executor with inference_state reference
        executor = GraspExecutor(inference_state=inference_state, frame_width=frame_w, frame_height=frame_h)

        # Execute pipeline (this will update state at the transition point).
        # Runs outside the lock — it makes long network calls.
        result = executor.execute(image_b64, object_type)

        grasp_point = result.get("grasp_point")

        with inference_state_lock:
            # Ensure MolmoPoint is marked done (in case executor didn't update it)
            if inference_state["steps"]["molmopoint"]["state"] == "running":
                inference_state["steps"]["molmopoint"]["state"] = "done"
                molmopoint_latency = int((time.time() - molmopoint_start) * 1000)
                inference_state["steps"]["molmopoint"]["latency_ms"] = molmopoint_latency

            # Mark Molmo2-ER done with its own stage latency (MolmoPoint's was set
            # at the stage transition; don't overwrite either with the pipeline total)
            molmo2er_step = inference_state["steps"]["molmo2er"]
            if molmo2er_step["state"] == "running":
                molmo2er_step["state"] = "done"
                if molmo2er_step.get("start_time") is not None:
                    molmo2er_step["latency_ms"] = int((time.time() - molmo2er_step["start_time"]) * 1000)
                else:
                    # Fallback: pipeline total minus MolmoPoint's stage time
                    total_latency = int(result.get("latency_ms", 0))
                    mp_latency = inference_state["steps"]["molmopoint"]["latency_ms"] or 0
                    molmo2er_step["latency_ms"] = max(0, total_latency - mp_latency)

            # Add fields to inference_state for frontend consumption
            inference_state["steps"]["molmopoint"]["object_type"] = object_type
            inference_state["steps"]["molmopoint"]["img_width"] = result.get("img_width", 1280)
            inference_state["steps"]["molmopoint"]["img_height"] = result.get("img_height", 720)
            inference_state["steps"]["molmo2er"]["approach_angle"]    = result.get("approach_angle")
            inference_state["steps"]["molmo2er"]["decision"]          = result.get("decision")
            inference_state["steps"]["molmo2er"]["scene_complexity"]  = (result.get("scene_complexity")  or {}).get("value", "")
            inference_state["steps"]["molmo2er"]["object_stability"]  = (result.get("object_stability")  or {}).get("value", "")
            inference_state["steps"]["molmo2er"]["obstacles"]         = (result.get("obstacles")          or {}).get("value", "")
            inference_state["steps"]["molmo2er"]["confidence"]        = (result.get("confidence")         or {}).get("value", "")

        # Read depth at grasp point immediately while depth subprocess is healthy
        # (camera reads stay outside the lock)
        if grasp_point:
            poll_camera_frames()
            img_width = result.get("img_width", 1280)
            img_height = result.get("img_height", 720)
            depth_at_grasp = get_depth_at_point(grasp_point[0], grasp_point[1], img_width, img_height)
            if depth_at_grasp is not None:
                with inference_state_lock:
                    inference_state["depth_at_grasp_mm"] = depth_at_grasp
                print(f"[DEPTH] Read {depth_at_grasp}mm at grasp point ({grasp_point[0]:.0f}, {grasp_point[1]:.0f})")

        # Update final state
        with inference_state_lock:
            inference_state["active"] = False
        print(f"[INFERENCE-BG] ✓ Pipeline complete: decision={result['decision']}", flush=True)

    except Exception as e:
        print(f"[INFERENCE-BG] ✗ Error: {e}", flush=True)
        import traceback
        traceback.print_exc()

        with inference_state_lock:
            inference_state["active"] = False
            inference_state["error"] = str(e)
            inference_state["steps"]["molmopoint"]["state"] = "error"
            inference_state["steps"]["molmo2er"]["state"] = "error"

# =============================================================================
# Inference Control Endpoints (Search, Retrieve, Reset)
# =============================================================================

@app.route("/api/inference/search", methods=["POST"])
def inference_search():
    """Start grasp reasoning pipeline in background thread.

    Returns immediately with status "started". The frontend polls
    /api/inference/state to track live progress.
    """
    global current_test_image, inference_state

    try:
        # Get object_type from request
        data = request.get_json() or {}
        object_type = data.get("object_type", "object")

        if not object_type or object_type.strip() == "":
            return jsonify({
                "status": "error",
                "message": "object_type is required"
            }), 400

        # Use live camera frame if test image not loaded
        if not current_test_image:
            poll_camera_frames()
            if latest_frame is None:
                return jsonify({
                    "status": "error",
                    "message": "No test image loaded and no live camera frame available"
                }), 503

            # Encode live frame to JPEG base64
            import cv2
            import hashlib
            frame_h, frame_w = latest_frame.shape[:2]
            print(f"[DIAGNOSTIC-1] Frame before JPEG encode: shape={latest_frame.shape}, dtype={latest_frame.dtype}, hash={hashlib.md5(latest_frame.tobytes()).hexdigest()[:12]}, mean={round(float(latest_frame.mean()), 2)}", flush=True)
            ret, buffer = cv2.imencode('.jpg', latest_frame)
            if not ret:
                return jsonify({
                    "status": "error",
                    "message": "Failed to encode camera frame"
                }), 500

            image_b64 = base64.b64encode(buffer.tobytes()).decode('utf-8')
            image_name = "live_frame"
            print(f"[INFERENCE] Using live camera frame, Object: {object_type}", flush=True)
        else:
            image_b64 = current_test_image["base64"]
            image_name = current_test_image["name"]
            print(f"[INFERENCE] Image: {image_name}, Object: {object_type}", flush=True)

        # Atomically check-and-claim: reject if a pipeline is already running,
        # otherwise reset state for the new search. Doing both under one lock
        # acquisition means two concurrent POSTs can't both pass the check.
        with inference_state_lock:
            if inference_state.get("active"):
                return jsonify({
                    "status": "already_running",
                    "message": "An inference pipeline is already running"
                }), 409

            inference_state = {
                "active": True,
                "current_step": "molmopoint",
                "steps": {
                    "molmopoint": {
                        "state": "pending",
                        "start_time": None,
                        "elapsed_ms": 0,
                        "latency_ms": None,
                        "grasp_point": None
                    },
                    "molmo2er": {
                        "state": "pending",
                        "start_time": None,
                        "elapsed_ms": 0,
                        "latency_ms": None,
                        "decision": None
                    }
                },
                "error": None
            }

        # Launch inference pipeline in background thread
        inference_thread = threading.Thread(
            target=_run_inference_pipeline,
            args=(image_b64, object_type, image_name, frame_w, frame_h),
            daemon=True,
            name="InferencePipelineThread"
        )
        inference_thread.start()
        print(f"[INFERENCE] ✓ Pipeline thread launched for: {object_type}", flush=True)

        # Return immediately with started status
        return jsonify({
            "status": "started",
            "object_type": object_type,
            "image": image_name,
            "message": f"Inference pipeline started for: {object_type}"
        })

    except Exception as e:
        print(f"[INFERENCE] ✗ Error starting pipeline: {e}", flush=True)
        import traceback
        traceback.print_exc()

        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route("/api/inference/retrieve", methods=["POST"])
def inference_retrieve():
    """Full retrieval sequence (calls existing /api/autonomy/start logic)."""
    print("[RETRIEVE] Endpoint called", flush=True)
    # Just delegate to the existing autonomy start endpoint
    return start_autonomy()

@app.route("/api/inference/reset", methods=["POST"])
def inference_reset():
    """Reset inference state machine and control state."""
    global global_sm, inference_state

    print("[INFERENCE] Resetting state...")

    # Clear any running inference
    with inference_state_lock:
        inference_state["active"] = False
        inference_state["current_step"] = None
        inference_state["error"] = None
        inference_state["steps"]["molmopoint"]["state"] = "pending"
        inference_state["steps"]["molmopoint"]["start_time"] = None
        inference_state["steps"]["molmopoint"]["elapsed_ms"] = 0
        inference_state["steps"]["molmopoint"]["latency_ms"] = None
        inference_state["steps"]["molmopoint"]["grasp_point"] = None
        inference_state["steps"]["molmo2er"]["state"] = "pending"
        inference_state["steps"]["molmo2er"]["start_time"] = None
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
        frame = latest_frame
        if concurrent_capture is not None:
            frame = concurrent_capture.apply_depth_overlay(latest_frame, latest_depth_frame)
        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            return jsonify({"error": "Encode failed"}), 500
        return Response(buffer.tobytes(), mimetype="image/jpeg")
    except Exception as e:
        print(f"⚠ Frame capture error: {e}")
        return jsonify({"error": f"Frame capture failed: {e}"}), 500


@app.route("/api/overlay/toggle", methods=["POST"])
def overlay_toggle():
    """Toggle the depth contour overlay on the RGB camera feed."""
    global concurrent_capture
    if concurrent_capture is None:
        return jsonify({"error": "Camera not available", "enabled": False}), 503
    concurrent_capture.depth_overlay_enabled = not concurrent_capture.depth_overlay_enabled
    print(f"[OVERLAY] Depth overlay {'enabled' if concurrent_capture.depth_overlay_enabled else 'disabled'}")
    return jsonify({"enabled": concurrent_capture.depth_overlay_enabled})


@app.route("/api/depth/frame", methods=["GET"])
def get_depth_frame():
    """Return grayscale inverted depth map as JPEG (white=close, dark=far)."""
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

        # Invert for grayscale: close objects (high depth values) = white, far objects = dark
        depth_inverted = 255 - depth_normalized

        # Convert single-channel to 3-channel BGR for JPEG encoding
        depth_grayscale = cv2.cvtColor(depth_inverted, cv2.COLOR_GRAY2BGR)

        # Encode as JPEG
        ret, buffer = cv2.imencode('.jpg', depth_grayscale, [cv2.IMWRITE_JPEG_QUALITY, 80])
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
