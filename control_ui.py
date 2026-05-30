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

from flask import Flask, render_template, jsonify, request, Response
import time
import threading
from dataclasses import dataclass
from typing import Optional

from bot.motor_controller import MotorController, CommandStatus
from bot.video_recorder import VideoRecorder
from bot.autonomy import AutonomyStateMachine, AutonomyState
from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera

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
    """Serve the control UI"""
    return render_template("robot_control.html")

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
        depth_cam = DepthCamera()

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

@app.route("/api/camera/frame", methods=["GET"])
def get_camera_frame():
    """Return a single frame from camera"""
    try:
        import cv2
        import numpy as np
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        _, jpeg = cv2.imencode('.jpg', frame)
        return Response(jpeg.tobytes(), content_type='image/jpeg')
    except:
        # Return a minimal valid JPEG (1x1 gray pixel) if cv2 not available
        jpeg_data = b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c(7),01444\x1f\'9=82<.342\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06\x13Qa\x07"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br\x82\t\n\x16\x17\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZcdefghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe1\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xfb\xd6\xff\xd9'
        return Response(jpeg_data, content_type='image/jpeg')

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
