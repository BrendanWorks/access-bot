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
from bot.depth_camera import DepthCamera, DepthFrame
import subprocess
from ultralytics import YOLO
import numpy as np

app = Flask(__name__)

# Global state
camera = None
depth_camera = None
yolo_model = None
latest_frame = None
latest_depth_frame = None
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
    "distance_mm": None,  # Distance to object center (mm)
    "object_3d": None,  # 3D coordinates {x_mm, y_mm, z_mm}
}
inference_lock = threading.Lock()

# Initialize inference client
inference_client = DroppedObjectClient()


def camera_capture_thread():
    """Background thread to continuously capture RGB frames into latest_frame"""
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


def depth_capture_thread():
    """Background thread to continuously capture depth frames"""
    global latest_depth_frame

    if depth_camera is None:
        print("⚠️  Depth camera not initialized, skipping depth capture thread")
        return

    while True:
        try:
            depth_frame = depth_camera.capture_depth()
            if depth_frame:
                latest_depth_frame = depth_frame
            time.sleep(0.1)  # ~10 FPS (depth is lower bandwidth than RGB)
        except Exception as e:
            print(f"Depth capture error: {e}")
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
    """Initialize RGB and depth cameras"""
    global camera, depth_camera, yolo_model

    # Initialize RGB camera
    camera = cv2.VideoCapture(0)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    if not camera.isOpened():
        return False

    # Initialize depth camera (non-critical - will use mock if unavailable)
    try:
        depth_camera = None  # DISABLED
        print("✓ Depth camera initialized")
    except Exception as e:
        print(f"⚠️  Depth camera init failed: {e} (running in RGB-only mode)")
        depth_camera = None

    # Initialize YOLO model for object detection
    try:
        print("Loading YOLO model...")
        yolo_model = YOLO("yolov8n.pt")  # nano model, ~6MB
        print("✓ YOLO model loaded")
    except Exception as e:
        print(f"⚠️  YOLO init failed: {e}")
        yolo_model = None

    return True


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


def detect_object_bbox(frame):
    """Use YOLO to detect objects and return bounding box of highest-confidence detection"""
    global yolo_model
    
    if yolo_model is None:
        print("⚠️  YOLO model not available, using fallback bounding box")
        return estimate_bounding_box(frame.shape)
    
    try:
        # Run YOLO inference
        results = yolo_model(frame, conf=0.3, verbose=False)
        
        if results and len(results) > 0 and results[0].boxes is not None and len(results[0].boxes) > 0:
            # Get highest-confidence detection
            boxes = results[0].boxes
            highest_conf_idx = np.argmax(boxes.conf.cpu().numpy())
            box = boxes[highest_conf_idx]
            
            # Extract coordinates
            x1, y1, x2, y2 = box.xyxy[0].int().cpu().numpy()
            bbox = (int(x1), int(y1), int(x2), int(y2))
            
            print(f"🎯 YOLO detection: bbox={bbox}, conf={float(box.conf):.2f}")
            return bbox
        else:
            print("⚠️  YOLO: No objects detected")
            return estimate_bounding_box(frame.shape)
    except Exception as e:
        print(f"⚠️  YOLO detection error: {e}")
        return estimate_bounding_box(frame.shape)


def estimate_bounding_box(frame_shape):
    """Estimate bounding box from frame center (fallback)"""
    height, width = frame_shape[:2]
    
    # Default: center region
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
    global inference_state, latest_depth_frame, latest_frame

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

            # Get object bounding box from YOLO
            frame_for_detection = cv2.imread(image_path)
            bbox = detect_object_bbox(frame_for_detection)
            
            # Capture depth from within the bounding box
            distance_mm = None
            object_3d = None
            if latest_depth_frame is not None and depth_camera is not None:
                try:
                    depth_map = latest_depth_frame.depth_map
                    x1, y1, x2, y2 = bbox
                    
                    # Sample depth from inside the bounding box
                    depth_region = depth_map[y1:y2, x1:x2]
                    valid_region = depth_region[depth_region > 0]
                    
                    print(f"\n📊 DEPTH SAMPLING FROM YOLO BBOX:")
                    print(f"  Bounding box: ({x1}, {y1}) to ({x2}, {y2})")
                    print(f"  Region size: {x2-x1}x{y2-y1}")
                    print(f"  Valid pixels: {len(valid_region)} / {depth_region.size}")
                    
                    if len(valid_region) > 0:
                        min_depth = int(np.min(valid_region))
                        max_depth = int(np.max(valid_region))
                        median_depth = int(np.median(valid_region))
                        
                        print(f"  Depth range: {min_depth}-{max_depth}mm")
                        print(f"  Median: {median_depth}mm")
                        
                        distance_mm = median_depth
                        
                        # Find pixel closest to median depth for 3D coordinates
                        center_depth_diff = np.abs(depth_region - distance_mm)
                        closest_idx = np.unravel_index(np.argmin(center_depth_diff), center_depth_diff.shape)
                        obj_y = y1 + closest_idx[0]
                        obj_x = x1 + closest_idx[1]
                        
                        print(f"  Using median depth: {distance_mm}mm")
                        print(f"  Object pixel: ({obj_x}, {obj_y})")
                    else:
                        print(f"  ⚠️  NO VALID DEPTH DATA IN BBOX")
                        distance_mm = None
                        obj_x = (x1 + x2) // 2
                        obj_y = (y1 + y2) // 2
                    
                    # Get 3D coordinates
                    if distance_mm is not None and distance_mm > 0:
                        point_3d = depth_camera.pixel_to_3d(obj_x, obj_y, distance_mm)
                        object_3d = {
                            "x_mm": round(point_3d.x_mm, 1),
                            "y_mm": round(point_3d.y_mm, 1),
                            "z_mm": round(point_3d.z_mm, 1),
                        }
                        print(f"✓ FINAL: {distance_mm}mm ({distance_mm/1000:.2f}m) at pixel ({obj_x}, {obj_y})")
                        print(f"  3D coords: X={point_3d.x_mm:.1f}, Y={point_3d.y_mm:.1f}, Z={point_3d.z_mm:.1f}")
                    else:
                        print(f"✗ No depth measurement")
                except Exception as e:
                    print(f"⚠️  Depth calculation error: {e}")
                    import traceback
                    traceback.print_exc()

            with inference_lock:
                inference_state["object_type"] = result.object_type
                inference_state["confidence"] = result.confidence
                inference_state["location"] = result.location
                inference_state["surface"] = result.surface_type
                inference_state["obstacles"] = result.obstacles
                inference_state["grasp_point"] = result.grasp_point
                inference_state["approach_angle"] = result.approach_angle
                inference_state["reasoning"] = result.reasoning
                inference_state["distance_mm"] = distance_mm
                inference_state["object_3d"] = object_3d
                inference_state["bbox"] = bbox
                inference_state["status"] = "complete"
        else:
            with inference_lock:
                inference_state["status"] = "error"

    except Exception as e:
        print(f"Inference error: {e}")
        import traceback
        traceback.print_exc()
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


@app.route('/api/depth')
def get_depth():
    """Return depth map info and latest distance measurement"""
    global latest_depth_frame

    if latest_depth_frame is None:
        return jsonify({"error": "No depth frame available"}), 400

    try:
        depth_data = {
            "frame_id": latest_depth_frame.frame_id,
            "timestamp_ms": latest_depth_frame.timestamp_ms,
            "height": latest_depth_frame.depth_map.shape[0],
            "width": latest_depth_frame.depth_map.shape[1],
            "min_depth_mm": int(latest_depth_frame.depth_map.min()),
            "max_depth_mm": int(latest_depth_frame.depth_map.max()),
            "center_distance_mm": None,
        }

        if depth_camera is not None:
            center_dist = depth_camera.center_distance_mm(latest_depth_frame.depth_map)
            if center_dist is not None:
                depth_data["center_distance_mm"] = center_dist

        return jsonify(depth_data)
    except Exception as e:
        print(f"❌ /api/depth error: {e}")
        return jsonify({"error": str(e)}), 500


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
            "distance_mm": None,
            "object_3d": None,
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

    # Start background thread to continuously capture RGB frames
    # capture_thread = threading.Thread(target=camera_capture_thread, daemon=True)
    # capture_thread.start()
    print("✓ RGB camera capture thread started")

    # Start background thread for depth capture (if depth camera available)
    if depth_camera is not None:
        # depth_thread = threading.Thread(target=depth_capture_thread, daemon=True)
        # depth_thread.start()
        print("✓ Depth camera capture thread started")
    else:
        print("⚠️  Depth camera not available, running in RGB-only mode")

    print("AccessBot UI running on http://0.0.0.0:5000")
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
