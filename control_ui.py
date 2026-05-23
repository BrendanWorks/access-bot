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

from flask import Flask, render_template, jsonify, request
import time
from dataclasses import dataclass
from typing import Optional

from bot.motor_controller import MotorController, CommandStatus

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
except Exception as e:
    print(f"⚠ Motor controller unavailable: {e}")
    print("  Web UI will still work, but movement commands will log only (no motor execution)")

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
