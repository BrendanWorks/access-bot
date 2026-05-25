#!/usr/bin/env python3
"""
AccessBot Robot Control UI

Main control interface for AccessBot robot:
  • Live RGB camera feed with object detection overlay
  • Real-time inference status updates
  • Movement controls (forward, back, left, right)
  • Emergency stop button
  • WiFi connectivity indicator
  • Demo/simulator mode for testing without hardware
  • Real mode for actual Jetson deployment

Run: python3 robot_control.py
Then: Open http://localhost:5000 in your browser

Features:
  • Beautiful dark UI with cyan/neon accents
  • Real-time status messages matching inference pipeline
  • Canvas overlay showing detected objects with bounding boxes
  • Movement commands integrate with motor controllers
  • WiFi status indicator (fake in sim, real on Jetson)
  • Responsive design (desktop + mobile)
  • Emergency stop with clear visual feedback
"""

from flask import Flask, render_template, jsonify, request, Response
import threading
import time
import random
from dataclasses import dataclass
from typing import Optional, List
from datetime import datetime
from collections import deque

from bot.robot_controller import RobotController
from bot.camera import Camera

app = Flask(__name__, template_folder='templates', static_folder='static')

# Debug console logging
event_log = deque(maxlen=100)  # Keep last 100 events
log_lock = threading.Lock()

def log_event(level: str, message: str):
    """Log an event to the debug console."""
    with log_lock:
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        event = {
            "timestamp": timestamp,
            "level": level,
            "message": message
        }
        event_log.append(event)

# Initialize hardware abstraction layer
# Automatically detects real hardware (Jetson) or mock mode (laptop)
robot = RobotController(verbose=True)

# Initialize camera (falls back to mock mode on laptop or if hardware unavailable)
try:
    camera = Camera()
except Exception as e:
    print(f"[app] Camera init failed: {e}, using mock mode")
    camera = Camera(force_mock=True)  # Force mock mode since hardware unavailable

# =============================================================================
# Simulation State
# =============================================================================

@dataclass
class DetectedObject:
    """A detected object on the canvas."""
    x: float          # Center X (0-1, normalized)
    y: float          # Center Y (0-1, normalized)
    width: float      # Width (0-1, normalized)
    height: float     # Height (0-1, normalized)
    object_type: str  # 'banana', 'keys', 'phone', 'mug', etc.
    confidence: float # 0.0-1.0
    approach_angle: str
    grasp_point: str

@dataclass
class RobotState:
    """Current robot state."""
    status: str  # IDLE, LOCATING, GRASPING, STOPPED
    status_message: str
    position_x: float  # Robot X position on canvas (0-1)
    position_y: float  # Robot Y position on canvas (0-1)
    detected_object: Optional[DetectedObject]
    last_command: Optional[str]
    emergency_stopped: bool
    wifi_strength: int  # 0-100
    wifi_network: str   # Network name
    timestamp: float

state = RobotState(
    status="IDLE",
    status_message="Ready to locate your item...",
    position_x=0.5,
    position_y=0.8,
    detected_object=None,
    last_command=None,
    emergency_stopped=False,
    wifi_strength=75,
    wifi_network="AccessBot-WiFi",
    timestamp=time.time()
)

state_lock = threading.Lock()

# Status progression (like Flask app)
STATUS_PROGRESSION = [
    "Ready to locate your item...",
    "I'm looking for your item...",
    "I found your item...",
    "Planning the best grasp...",
    "Ready to grasp"
]

current_status_index = 0

# =============================================================================
# Simulation Engine
# =============================================================================

def simulate_detection():
    """Simulate object detection."""
    global current_status_index

    objects = [
        {"type": "banana", "x": 0.4, "y": 0.35, "w": 0.15, "h": 0.25, "angle": "45°", "grasp": "body"},
        {"type": "keys", "x": 0.6, "y": 0.4, "w": 0.12, "h": 0.18, "angle": "15°", "grasp": "ring"},
        {"type": "phone", "x": 0.5, "y": 0.45, "w": 0.2, "h": 0.3, "angle": "30°", "grasp": "body"},
        {"type": "mug", "x": 0.45, "y": 0.5, "w": 0.18, "h": 0.22, "angle": "0°", "grasp": "handle"},
    ]

    obj = random.choice(objects)
    confidence = random.uniform(0.75, 0.98)

    with state_lock:
        state.detected_object = DetectedObject(
            x=obj["x"],
            y=obj["y"],
            width=obj["w"],
            height=obj["h"],
            object_type=obj["type"],
            confidence=confidence,
            approach_angle=obj["angle"],
            grasp_point=obj["grasp"]
        )
        state.status = "LOCATING"
        state.status_message = STATUS_PROGRESSION[1]
        current_status_index = 1

def update_wifi_strength():
    """Simulate WiFi strength fluctuations."""
    with state_lock:
        # Fluctuate between 65-95%
        current = state.wifi_strength
        change = random.uniform(-5, 5)
        state.wifi_strength = max(65, min(95, current + change))

# =============================================================================
# Flask Routes
# =============================================================================

@app.route("/")
def index():
    """Serve the robot control UI"""
    return render_template("robot_control.html")

@app.route("/api/state", methods=["GET"])
def get_state():
    """Return current robot state"""
    with state_lock:
        obj_data = None
        if state.detected_object:
            obj_data = {
                "x": state.detected_object.x,
                "y": state.detected_object.y,
                "width": state.detected_object.width,
                "height": state.detected_object.height,
                "object_type": state.detected_object.object_type,
                "confidence": round(state.detected_object.confidence, 2),
                "approach_angle": state.detected_object.approach_angle,
                "grasp_point": state.detected_object.grasp_point
            }

        return jsonify({
            "status": state.status,
            "status_message": state.status_message,
            "robot_x": state.position_x,
            "robot_y": state.position_y,
            "detected_object": obj_data,
            "last_command": state.last_command,
            "emergency_stopped": state.emergency_stopped,
            "wifi_strength": round(state.wifi_strength),
            "wifi_network": state.wifi_network,
            "timestamp": state.timestamp
        })

@app.route("/api/camera/frame", methods=["GET"])
def camera_frame():
    """Return current camera frame as JPEG"""
    try:
        jpeg_data = camera.capture_jpeg()
        return Response(jpeg_data, mimetype="image/jpeg")
    except Exception as e:
        log_event("ERROR", f"Camera frame capture failed: {e}")
        # Return 500 error
        return jsonify({"error": str(e)}), 500

@app.route("/api/command/move", methods=["POST"])
def move_command():
    """Handle movement commands via hardware abstraction layer"""
    data = request.get_json()
    direction = data.get("direction")

    # Map direction names for clearer logging
    direction_names = {
        "up": "FORWARD",
        "down": "BACKWARD",
        "forward": "FORWARD",
        "back": "BACKWARD",
        "backward": "BACKWARD",
        "left": "LEFT",
        "right": "RIGHT",
        "stop": "STOP"
    }
    display_name = direction_names.get(direction.lower(), direction.upper())

    log_event("INPUT", f"User pressed: {display_name}")

    if direction not in ["forward", "back", "left", "right", "stop"]:
        log_event("ERROR", f"Unknown direction: {direction}")
        return jsonify({"error": f"Unknown direction: {direction}"}), 400

    # Call hardware abstraction layer (real GPIO on Jetson, mock on laptop)
    if direction == "forward":
        result = robot.move_forward(speed=0.5)
    elif direction == "back":
        result = robot.move_backward(speed=0.5)
    elif direction == "left":
        result = robot.move_left(speed=0.5)
    elif direction == "right":
        result = robot.move_right(speed=0.5)
    elif direction == "stop":
        result = robot.stop()

    # Update simulation state from robot controller
    with state_lock:
        state.position_x = robot.position_x
        state.position_y = robot.position_y
        state.last_command = direction
        state.timestamp = time.time()

    # Log state and output
    log_event("STATE", f"Robot position: ({state.position_x:.2f}, {state.position_y:.2f})")
    log_event("OUTPUT", f"{display_name}: {result.message}")

    return jsonify({
        "status": "ok" if result.success else "error",
        "command": direction,
        "message": result.message
    })

@app.route("/api/command/emergency-stop", methods=["POST"])
def emergency_stop():
    """Emergency stop - cut all power via hardware abstraction layer"""
    log_event("INPUT", "User pressed: EMERGENCY STOP")

    # Call hardware abstraction layer
    result = robot.emergency_stop()

    with state_lock:
        state.emergency_stopped = True
        state.status = "STOPPED"
        state.status_message = "🛑 EMERGENCY STOP ACTIVE"
        state.last_command = "stop"
        state.timestamp = time.time()

    log_event("STATE", "Robot state: EMERGENCY STOPPED")
    log_event("OUTPUT", "All motors disabled")
    return jsonify({
        "status": "stopped",
        "message": result["message"]
    })

@app.route("/api/command/resume", methods=["POST"])
def resume():
    """Resume after emergency stop via hardware abstraction layer"""
    log_event("INPUT", "User pressed: RESUME")

    # Call hardware abstraction layer
    result = robot.resume()

    if "error" in result:
        log_event("ERROR", result.get("message", "Resume failed"))
        return jsonify(result), 400

    with state_lock:
        state.emergency_stopped = False
        state.status = "IDLE"
        state.status_message = "Ready to locate your item..."
        state.timestamp = time.time()

    log_event("STATE", "Robot state: IDLE (resumed)")
    log_event("OUTPUT", "Emergency stop cleared")
    return jsonify({
        "status": "resumed",
        "message": result["message"]
    })

@app.route("/api/simulate/detect", methods=["POST"])
def simulate_detect():
    """Trigger object detection simulation"""
    log_event("INPUT", "User pressed: DETECT")
    simulate_detection()

    with state_lock:
        obj = state.detected_object
        if obj:
            log_event("OUTPUT", f"Detected: {obj.object_type.upper()} (confidence: {obj.confidence:.0%})")
            log_event("STATE", f"Grasp strategy: {obj.grasp_point}")

    return jsonify({"status": "detecting"})

@app.route("/api/simulate/grasp", methods=["POST"])
def simulate_grasp():
    """Execute grasp sequence via hardware abstraction layer"""
    data = request.get_json() or {}
    grasp_point = data.get("grasp_point", {"x": 640, "y": 360})
    approach_angle = data.get("approach_angle")

    with state_lock:
        state.status = "GRASPING"
        state.status_message = "Executing grasp..."

    # Call hardware abstraction layer (real servos on Jetson, mock on laptop)
    result = robot.grasp(grasp_point=grasp_point, approach_angle=approach_angle)

    with state_lock:
        if result.success:
            state.status = "IDLE"
            state.status_message = "Grasp complete"
        else:
            state.status = "IDLE"
            state.status_message = f"Grasp failed: {result.message}"

    return jsonify({
        "status": "grasped" if result.success else "failed",
        "message": result.message
    })

@app.route("/api/servo/open", methods=["POST"])
def servo_open():
    """Open gripper (claw to 180°)"""
    log_event("INPUT", "User pressed: OPEN GRIPPER")

    result = robot.open_gripper()

    log_event("OUTPUT", f"Gripper: {result.message}")

    return jsonify({
        "status": "ok" if result.success else "error",
        "message": result.message
    })

@app.route("/api/servo/close", methods=["POST"])
def servo_close():
    """Close gripper (claw to 0°)"""
    log_event("INPUT", "User pressed: CLOSE GRIPPER")

    if robot._has_arduino:
        try:
            success = robot._arduino.close_claw()
            message = "Gripper closed" if success else "Failed to close gripper"
        except Exception as e:
            success = False
            message = f"Error: {e}"
    else:
        log_event("MOCK", "Gripper closed (mock mode)")
        success = True
        message = "Gripper closed (mock mode)"

    log_event("OUTPUT", message)

    return jsonify({
        "status": "ok" if success else "error",
        "message": message
    })

@app.route("/api/simulate/reset", methods=["POST"])
def simulate_reset():
    """Reset simulation"""
    global current_status_index

    log_event("INPUT", "User pressed: RESET")

    with state_lock:
        state.status = "IDLE"
        state.status_message = "Ready to locate your item..."
        state.detected_object = None
        state.last_command = None
        state.emergency_stopped = False
        state.position_x = 0.5
        state.position_y = 0.8
        state.timestamp = time.time()

    current_status_index = 0
    log_event("STATE", "Simulation reset to initial state")
    return jsonify({"status": "reset"})

@app.route("/api/logs", methods=["GET"])
def get_logs():
    """Get debug console logs"""
    with log_lock:
        return jsonify({
            "logs": list(event_log)
        })

# =============================================================================
# Background Tasks
# =============================================================================

def background_tasks():
    """Update WiFi and other background state"""
    while True:
        time.sleep(2)
        update_wifi_strength()

# =============================================================================
# Main
# =============================================================================

def cleanup_on_shutdown():
    """Clean up hardware resources on shutdown."""
    print("\n[app] Shutting down, cleaning up hardware...")
    robot.cleanup()
    if camera:
        camera.close()


if __name__ == "__main__":
    # Start background task thread
    bg_thread = threading.Thread(target=background_tasks, daemon=True)
    bg_thread.start()

    print("""
    ╔═══════════════════════════════════════════════════════════╗
    ║         AccessBot Robot Control Interface                ║
    ║                                                           ║
    ║  🤖 Starting on http://localhost:5002                    ║
    ║                                                           ║
    ║  Features:                                               ║
    ║    • Live camera feed with object detection              ║
    ║    • Real-time robot position tracking                   ║
    ║    • Movement controls (forward, back, left, right)      ║
    ║    • Emergency stop button                               ║
    ║    • WiFi connectivity indicator                         ║
    ║    • Hardware abstraction layer (real GPIO on Jetson)    ║
    ║    • Mock mode on laptop (graceful fallback)             ║
    ║    • Powered by Ai2                                      ║
    ║                                                           ║
    ║  Controls:                                               ║
    ║    • Arrow keys for movement                             ║
    ║    • Spacebar for stop                                   ║
    ║    • Click emergency stop (red button)                   ║
    ║    • Detect button to simulate finding object            ║
    ║                                                           ║
    ║  Press Ctrl+C to stop                                    ║
    ╚═══════════════════════════════════════════════════════════╝
    """)

    try:
        app.run(host="0.0.0.0", port=5002, debug=False)
    finally:
        cleanup_on_shutdown()
