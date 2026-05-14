import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env FIRST, before importing modules that need environment variables
env_file = Path.cwd() / ".env"
if env_file.exists():
    load_dotenv(env_file, override=True)
else:
    load_dotenv(override=True)

import cv2
import base64
import json
import threading
import time
from flask import Flask, render_template, Response, jsonify
from bot.inference_client import DroppedObjectClient
import subprocess

app = Flask(__name__)

# Global state
camera = None
latest_frame = None
inference_state = {
    "status": "idle",  # idle, classifying, planning, complete
    "object_type": None,
    "confidence": None,
    "location": None,
    "surface": None,
    "obstacles": None,
    "grasp_point": None,
    "approach_angle": None,
    "reasoning": None,
    "bbox": None,  # (x1, y1, x2, y2)
}
inference_lock = threading.Lock()

# Initialize inference client
inference_client = DroppedObjectClient()


def camera_capture_thread():
    """Background thread to continuously capture frames into latest_frame"""
    global latest_frame

    while True:
        try:
            ret, frame = camera.read()
            if ret:
                latest_frame = frame.copy()
            time.sleep(0.033)  # ~30 FPS
        except Exception as e:
            print(f"Camera capture error: {e}")
            time.sleep(1)


def get_wifi_info():
    """Get WiFi network name and signal strength"""
    try:
        result = subprocess.run(
            ["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "device", "wifi", "list"],
            capture_output=True,
            text=True,
            timeout=5
        )
        for line in result.stdout.split('\n'):
            if line.startswith('yes:'):
                parts = line.split(':')
                if len(parts) >= 3:
                    return {
                        "ssid": parts[1],
                        "signal": int(parts[2])
                    }
    except:
        pass
    
    return {"ssid": "Unknown", "signal": 0}


def init_camera():
    """Initialize camera"""
    global camera
    camera = cv2.VideoCapture(0)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return camera.isOpened()


def draw_bounding_box(frame, bbox, object_type, confidence):
    """Draw bounding box and label on frame"""
    if bbox:
        x1, y1, x2, y2 = bbox
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 255), 3)  # Cyan box
        
        label = f"{object_type} ({confidence:.0%})"
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.8
        thickness = 2
        
        text_size = cv2.getTextSize(label, font, font_scale, thickness)[0]
        text_x = x1
        text_y = y1 - 10
        
        # Background for text
        cv2.rectangle(frame, (text_x - 5, text_y - text_size[1] - 5),
                      (text_x + text_size[0] + 5, text_y + 5), (0, 255, 255), -1)
        cv2.putText(frame, label, (text_x, text_y), font, font_scale, (0, 0, 0), thickness)
    
    return frame


def estimate_bounding_box(frame_shape):
    """Estimate bounding box from inference results"""
    height, width = frame_shape[:2]
    
    # For now, assume center location
    # TODO: Parse Molmo's location string more precisely
    box_width = width // 3
    box_height = height // 3
    x_center = width // 2
    y_center = height // 2
    
    x1 = max(0, x_center - box_width // 2)
    y1 = max(0, y_center - box_height // 2)
    x2 = min(width, x_center + box_width // 2)
    y2 = min(height, y_center + box_height // 2)
    
    return (int(x1), int(y1), int(x2), int(y2))


def camera_feed_generator():
    """Generate camera frames"""
    global latest_frame, inference_state
    
    while True:
        ret, frame = camera.read()
        if not ret:
            continue
        
        # Draw bounding box if we have inference results
        with inference_lock:
            if inference_state["object_type"] and inference_state["bbox"]:
                frame = draw_bounding_box(
                    frame,
                    inference_state["bbox"],
                    inference_state["object_type"],
                    inference_state["confidence"] or 0
                )
        
        latest_frame = frame.copy()
        
        # Encode frame to JPEG
        ret, buffer = cv2.imencode('.jpg', frame)
        frame_bytes = buffer.tobytes()
        
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n'
               b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n'
               + frame_bytes + b'\r\n')
        
        time.sleep(0.033)  # ~30 FPS


def run_inference_worker(image_path):
    """Run inference in background thread"""
    global inference_state
    
    with inference_lock:
        inference_state["status"] = "classifying"
    
    time.sleep(0.5)  # Simulate some processing
    
    try:
        # Run inference - read image as bytes first
        with open(image_path, 'rb') as f:
            jpeg_bytes = f.read()

        result = inference_client.classify_and_grasp(jpeg_bytes)

        if result:
            with inference_lock:
                inference_state["status"] = "planning"

            time.sleep(0.5)

            with inference_lock:
                inference_state["object_type"] = result.object_type
                inference_state["confidence"] = result.confidence
                inference_state["location"] = result.location
                inference_state["surface"] = result.surface_type
                inference_state["obstacles"] = result.obstacles
                inference_state["grasp_point"] = result.grasp_point
                inference_state["approach_angle"] = result.approach_angle
                inference_state["reasoning"] = result.reasoning
                
                # Estimate bounding box
                if latest_frame is not None:
                    inference_state["bbox"] = estimate_bounding_box(latest_frame.shape)
                
                inference_state["status"] = "complete"
        else:
            with inference_lock:
                inference_state["status"] = "error"
    
    except Exception as e:
        print(f"Inference error: {e}")
        with inference_lock:
            inference_state["status"] = "error"


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/video_feed')
def video_feed():
    return Response(camera_feed_generator(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/api/frame')
def get_frame():
    """Return the latest frame as a single JPEG for img tag polling"""
    global latest_frame

    if latest_frame is None:
        print("❌ /api/frame: latest_frame is None")
        return jsonify({"error": "No frame available"}), 400

    try:
        ret, buffer = cv2.imencode('.jpg', latest_frame)
        if not ret:
            print("❌ /api/frame: cv2.imencode failed")
            return jsonify({"error": "Failed to encode frame"}), 500

        frame_bytes = buffer.tobytes()
        print(f"✓ /api/frame: returning {len(frame_bytes)} bytes")
        return Response(frame_bytes, mimetype='image/jpeg')
    except Exception as e:
        print(f"❌ /api/frame error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/state')
def get_state():
    with inference_lock:
        state = inference_state.copy()
    
    wifi = get_wifi_info()
    
    return jsonify({
        "inference": state,
        "wifi": wifi
    })


@app.route('/api/infer', methods=['POST'])
def infer():
    """Capture current frame and run inference"""
    global latest_frame, inference_state
    
    if latest_frame is None:
        return jsonify({"error": "No frame available"}), 400
    
    # Reset state
    with inference_lock:
        inference_state = {
            "status": "idle",
            "object_type": None,
            "confidence": None,
            "location": None,
            "surface": None,
            "obstacles": None,
            "grasp_point": None,
            "approach_angle": None,
            "reasoning": None,
            "bbox": None,
        }
    
    # Save frame temporarily
    temp_path = "/tmp/inference_frame.jpg"
    cv2.imwrite(temp_path, latest_frame)
    
    # Run inference in background
    thread = threading.Thread(target=run_inference_worker, args=(temp_path,))
    thread.daemon = True
    thread.start()
    
    return jsonify({"status": "started"})


if __name__ == '__main__':
    if not init_camera():
        print("Error: Could not initialize camera")
        exit(1)

    # Start background thread to continuously capture frames
    capture_thread = threading.Thread(target=camera_capture_thread, daemon=True)
    capture_thread.start()
    print("✓ Camera capture thread started")

    print("AccessBot UI running on http://0.0.0.0:5000")
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)