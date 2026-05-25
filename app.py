import os
import logging
from pathlib import Path

# Try to load .env, but don't fail if dotenv is not available
try:
    from dotenv import load_dotenv
    env_file = Path.cwd() / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=True)
    else:
        load_dotenv(override=True)
except ImportError:
    # dotenv not available, rely on environment variables already set
    pass

import cv2
import base64
import json
import threading
import time
import atexit
import signal
import csv
from datetime import datetime
from multiprocessing import Queue, Process
from queue import Empty
from flask import Flask, render_template, Response, jsonify, request, make_response
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera, DepthFrame as DepthFrameOrbbec
from bot.depth_process import depth_camera_worker
from bot.motor_controller import MotorController, CommandStatus
import subprocess
from ultralytics import YOLO
import numpy as np

# Try to import concurrent_capture, fall back to multiprocessing if unavailable
try:
    from concurrent_capture import ConcurrentCapture
    USE_CONCURRENT_CAPTURE = True
except ImportError:
    USE_CONCURRENT_CAPTURE = False

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Get version from git commit count
def get_app_version():
    """Get version based on git commit count (auto-increments with each commit)."""
    try:
        result = subprocess.run(
            ['git', 'rev-list', '--count', 'HEAD'],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent,
            timeout=2
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception as e:
        logger.debug(f"Could not read git version: {e}")
    return "unknown"

# Global state
yolo_model = None
latest_frame = None
latest_depth_frame = None
latest_bbox = None  # Store bbox for drawing on frames
bbox_lock = threading.Lock()

# Depth frame endpoint metrics
depth_endpoint_calls = 0
depth_frames_received = 0
depth_endpoint_lock = threading.Lock()

# Camera capture (either concurrent_capture or multiprocessing)
concurrent_capture = None  # ConcurrentCapture object if available
camera_rgb_queue = None  # Multiprocessing queue fallback
depth_frame_queue = None  # Multiprocessing queue fallback
depth_process = None  # Single process that handles both depth and RGB (multiprocessing fallback)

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

# Initialize motor controller (connects to Arduino Mega via USB serial)
motor_controller = None  # Will be initialized at startup if available

def init_motor_controller():
    """Initialize motor controller, log errors but continue if unavailable."""
    global motor_controller
    try:
        motor_controller = MotorController(port="/dev/ttyACM0", baudrate=9600, timeout=5.0)
        logger.info("✓ Motor controller initialized on /dev/ttyACM0")
    except Exception as e:
        logger.warning(f"⚠️  Motor controller not available: {e}")
        motor_controller = None

# Setup results directory for logging
RESULTS_DIR = Path.home() / "porch-patrol" / "results"
RESULTS_CSV = RESULTS_DIR / "demo_results.csv"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# CSV headers
CSV_HEADERS = ["timestamp", "filename", "object_type", "confidence", "grasp_point",
               "approach_angle", "location", "success", "success_notes"]

# Ensure CSV exists with headers
if not RESULTS_CSV.exists():
    with open(RESULTS_CSV, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADERS)
    logger.info(f"✓ Created results CSV: {RESULTS_CSV}")


def log_inference_result(filename, object_type, confidence, grasp_point, approach_angle,
                         location, success=None, success_notes=""):
    """
    Log an inference result to the CSV file.

    Args:
        filename: Name of the image file processed
        object_type: Detected object type
        confidence: Confidence score (0.0-1.0)
        grasp_point: Grasp point description
        approach_angle: Approach angle for gripper
        location: Location description
        success: Manual success status (True/False/None for auto-detect on confidence > 0.7)
        success_notes: Optional notes about the result
    """
    try:
        # Auto-detect success if not provided
        if success is None:
            success = confidence > 0.7 if confidence else False

        timestamp = datetime.now().isoformat()

        row = [
            timestamp,
            filename or "unknown",
            object_type or "unknown",
            f"{confidence:.2f}" if confidence else "0.00",
            grasp_point or "N/A",
            approach_angle or "N/A",
            location or "N/A",
            "Yes" if success else "No",
            success_notes or ""
        ]

        with open(RESULTS_CSV, 'a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(row)

        logger.info(f"✓ Logged result: {object_type} ({confidence:.0%})")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to log result: {e}")
        return False


def poll_camera_queues():
    """Poll camera streams non-blocking to update latest frames."""
    global latest_frame, latest_depth_frame, depth_frames_received
    depth_polled = False

    # Use concurrent_capture if available, otherwise fall back to multiprocessing queues
    if concurrent_capture is not None:
        try:
            rgb_frame, depth_frame = concurrent_capture.get_frames()

            if rgb_frame is not None:
                latest_frame = rgb_frame

            if depth_frame is not None:
                latest_depth_frame = depth_frame
                depth_polled = True
                with depth_endpoint_lock:
                    depth_frames_received += 1
                logger.debug(f"📥 Received concurrent depth frame ID: {depth_frame.frame_id} (total: {depth_frames_received})")
        except Exception as e:
            logger.warning(f"⚠️  concurrent_capture error: {e}")
    else:
        # Fall back to multiprocessing queues
        # Poll RGB camera
        if camera_rgb_queue is not None:
            try:
                frame = camera_rgb_queue.get_nowait()
                if frame is not None:
                    latest_frame = frame
            except Empty:
                pass

        # Poll depth camera
        if depth_frame_queue is not None:
            try:
                depth_frame = depth_frame_queue.get_nowait()
                if depth_frame is not None:
                    latest_depth_frame = depth_frame
                    depth_polled = True
                    with depth_endpoint_lock:
                        depth_frames_received += 1
                    logger.debug(f"📥 Received depth frame ID: {depth_frame.frame_id} from queue (total: {depth_frames_received})")
            except Empty:
                pass

    return depth_polled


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


def init_yolo_model():
    """Initialize YOLO model for object detection."""
    global yolo_model

    try:
        logger.info("Loading YOLO model...")
        yolo_model = YOLO("yolov8n.pt")  # nano model, ~6MB
        logger.info("✓ YOLO model loaded")
        return True
    except Exception as e:
        logger.warning(f"⚠️  YOLO init failed: {e}")
        yolo_model = None
        return False


def validate_cameras():
    """Validate both cameras are available before starting Flask.

    Returns:
        (rgb_ok, depth_ok) tuple
    """
    logger.info("🔍 Validating cameras...")

    # RGB camera disabled - Astra Pro doesn't support simultaneous depth+RGB on Jetson
    # Inference will work with colorized depth frames instead
    rgb_ok = False
    logger.info("ℹ️  RGB camera disabled (Astra Pro hardware limitation on Jetson)")

    # Test depth camera with exponential backoff retry
    depth_ok = False
    test_cam = None
    max_retries = 5

    for attempt in range(max_retries):
        try:
            logger.info(f"🔄 Validating depth camera (attempt {attempt + 1}/{max_retries})...")
            test_cam = DepthCamera()

            if test_cam._backend:
                logger.info(f"✓ Depth camera available ({test_cam._backend})")
                depth_ok = True
            else:
                logger.warning("⚠️  Depth camera in mock mode")
                depth_ok = False

            test_cam.close()
            break  # Success, exit retry loop

        except Exception as e:
            logger.warning(f"⚠️  Attempt {attempt + 1} failed: {str(e)}")
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt
                logger.info(f"⏳ Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
            else:
                logger.error("❌ All depth validation retries exhausted, will fall back to mock mode in process")
                depth_ok = False

    return rgb_ok, depth_ok


def draw_bounding_box(frame, bbox, object_type, confidence):
    """Draw bounding box and label on frame using direct pixel manipulation"""
    if bbox:
        x1, y1, x2, y2 = bbox

        # Draw cyan rectangle using direct pixel manipulation (OpenCV broken on Jetson)
        draw_line_direct(frame, (x1, y1), (x2, y1), (0, 255, 255), 3)  # top
        draw_line_direct(frame, (x2, y1), (x2, y2), (0, 255, 255), 3)  # right
        draw_line_direct(frame, (x2, y2), (x1, y2), (0, 255, 255), 3)  # bottom
        draw_line_direct(frame, (x1, y2), (x1, y1), (0, 255, 255), 3)  # left

        # Draw label text directly (simple approach: draw horizontal lines for text background)
        label = f"{object_type} ({confidence:.0%})"
        text_y = max(10, y1 - 15)
        text_x = max(5, x1)

        # Draw simple background bar for text
        for y in range(max(0, text_y-12), min(frame.shape[0], text_y+3)):
            for x in range(max(0, text_x-5), min(frame.shape[1], text_x + len(label)*8)):
                frame[y, x] = (0, 255, 255)

    return frame


def draw_line_direct(frame, pt1, pt2, color, thickness=1):
    """Draw a line by directly modifying pixel array (OpenCV broken on Jetson)"""
    if frame is None:
        return frame

    # Ensure color is a numpy array for reliable assignment
    color_array = np.array(color, dtype=np.uint8)

    x1, y1 = pt1
    x2, y2 = pt2
    h, w = frame.shape[:2]

    # Clamp to frame bounds
    x1, y1 = max(0, min(w-1, x1)), max(0, min(h-1, y1))
    x2, y2 = max(0, min(w-1, x2)), max(0, min(h-1, y2))

    if x1 == x2:  # Vertical line
        x = x1
        y_start = min(y1, y2)
        y_end = max(y1, y2) + 1
        for t in range(thickness):
            x_offset = x + t
            if x_offset < w:
                frame[y_start:y_end, x_offset] = color_array
    elif y1 == y2:  # Horizontal line
        y = y1
        x_start = min(x1, x2)
        x_end = max(x1, x2) + 1
        for t in range(thickness):
            y_offset = y + t
            if y_offset < h:
                frame[y_offset, x_start:x_end] = color_array
    else:
        # Bresenham's line algorithm for diagonal lines
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        sx = 1 if x2 > x1 else -1
        sy = 1 if y2 > y1 else -1
        err = dx - dy
        x, y = x1, y1

        while True:
            # Draw current pixel with thickness
            for t in range(thickness):
                if 0 <= x+t < w and 0 <= y < h:
                    frame[y, x+t] = color_array

            if x == x2 and y == y2:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy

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
    """Generate camera frames from the queue."""
    global latest_frame, inference_state

    while True:
        try:
            # Poll queues to update latest_frame
            poll_camera_queues()

            if latest_frame is None:
                time.sleep(0.033)
                continue

            # Validate frame is a proper numpy array before using it
            if not isinstance(latest_frame, np.ndarray):
                logger.warning(f"⚠️  Invalid frame type: {type(latest_frame)}, skipping")
                time.sleep(0.033)
                continue

            if latest_frame.size == 0:
                logger.warning("⚠️  Frame is empty, skipping")
                time.sleep(0.033)
                continue

            try:
                frame = latest_frame.copy()
            except Exception as e:
                logger.warning(f"⚠️  Failed to copy frame: {e}, skipping")
                time.sleep(0.033)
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

            # Encode frame to JPEG
            try:
                ret, buffer = cv2.imencode('.jpg', frame)
                if not ret:
                    logger.warning("⚠️  cv2.imencode failed, skipping frame")
                    time.sleep(0.033)
                    continue

                frame_bytes = buffer.tobytes()

                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n'
                       b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n'
                       + frame_bytes + b'\r\n')

                time.sleep(0.033)  # ~30 FPS
            except Exception as e:
                logger.error(f"❌ Frame encoding error: {e}", exc_info=True)
                time.sleep(0.033)
        except Exception as e:
            logger.error(f"❌ Camera feed generator error: {e}", exc_info=True)
            time.sleep(0.033)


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
            if latest_depth_frame is not None:
                try:
                    depth_map = latest_depth_frame.depth_map
                    depth_height, depth_width = depth_map.shape[:2]

                    # YOLO bbox is in RGB space, need to scale to depth space
                    # Get actual RGB frame dimensions
                    if latest_frame is not None and isinstance(latest_frame, np.ndarray) and latest_frame.size > 0:
                        rgb_height, rgb_width = latest_frame.shape[:2]
                    else:
                        rgb_height, rgb_width = (480, 640)  # Fallback default

                    # Calculate scale factors based on actual image sizes
                    scale_x = depth_width / float(rgb_width)
                    scale_y = depth_height / float(rgb_height)

                    x1, y1, x2, y2 = bbox

                    # Scale bbox coordinates to depth map space
                    dx1 = max(0, int(x1 * scale_x))
                    dy1 = max(0, int(y1 * scale_y))
                    dx2 = min(depth_width, int(x2 * scale_x))
                    dy2 = min(depth_height, int(y2 * scale_y))

                    # Sample depth from inside the scaled bounding box
                    depth_region = depth_map[dy1:dy2, dx1:dx2]
                    valid_region = depth_region[depth_region > 0]

                    print(f"\n📊 DEPTH SAMPLING FROM YOLO BBOX:")
                    print(f"  RGB resolution: {rgb_width}x{rgb_height}")
                    print(f"  Depth resolution: {depth_width}x{depth_height}")
                    print(f"  RGB bbox: ({x1}, {y1}) to ({x2}, {y2})")
                    print(f"  Depth bbox (scaled): ({dx1}, {dy1}) to ({dx2}, {dy2})")
                    print(f"  Scale factor: {scale_x:.3f}x {scale_y:.3f}x")
                    print(f"  Region size: {dx2-dx1}x{dy2-dy1}")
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
                        # Use depth-space coordinates, then scale back to RGB space for camera intrinsics
                        obj_y_depth = dy1 + closest_idx[0]
                        obj_x_depth = dx1 + closest_idx[1]
                        # Scale back to RGB space for pinhole camera model
                        obj_x = int(obj_x_depth / scale_x)
                        obj_y = int(obj_y_depth / scale_y)
                        
                        print(f"  Using median depth: {distance_mm}mm")
                        print(f"  Object pixel: ({obj_x}, {obj_y})")
                    else:
                        print(f"  ⚠️  NO VALID DEPTH DATA IN BBOX")
                        distance_mm = None
                        obj_x = (x1 + x2) // 2
                        obj_y = (y1 + y2) // 2
                    
                    # Get 3D coordinates using pinhole camera model
                    if distance_mm is not None and distance_mm > 0:
                        # Astra Pro intrinsics (standard for 640x480)
                        fx = 320.0  # Focal length x (pixels)
                        fy = 240.0  # Focal length y (pixels)
                        cx = 320.0  # Principal point x (pixels)
                        cy = 240.0  # Principal point y (pixels)

                        z_mm = float(distance_mm)
                        x_mm = (obj_x - cx) * z_mm / fx
                        y_mm = (obj_y - cy) * z_mm / fy

                        object_3d = {
                            "x_mm": round(x_mm, 1),
                            "y_mm": round(y_mm, 1),
                            "z_mm": round(z_mm, 1),
                        }
                        print(f"✓ FINAL: {distance_mm}mm ({distance_mm/1000:.2f}m) at pixel ({obj_x}, {obj_y})")
                        print(f"  3D coords: X={x_mm:.1f}, Y={y_mm:.1f}, Z={z_mm:.1f}")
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

            # Log result to CSV for demo tracking
            log_inference_result(
                filename=Path(image_path).name,
                object_type=result.object_type,
                confidence=result.confidence,
                grasp_point=result.grasp_point,
                approach_angle=result.approach_angle,
                location=result.location,
                success=None,  # Auto-detect from confidence > 0.7
                success_notes=""
            )

            # Store bbox for drawing on frames
            with bbox_lock:
                global latest_bbox
                latest_bbox = bbox
                print(f"✓ Set latest_bbox = {bbox}")
        else:
            with inference_lock:
                inference_state["status"] = "error"

    except Exception as e:
        print(f"Inference error: {e}")
        import traceback
        traceback.print_exc()
        with inference_lock:
            inference_state["status"] = "error"


_init_done = False

def init_cameras_once():
    global concurrent_capture, camera_rgb_queue, depth_frame_queue, depth_process, _init_done

    if _init_done:
        return

    _init_done = True

    # Clean up stale processes
    try:
        subprocess.run(['pkill', '-f', 'depth_wrapper'], capture_output=True, timeout=2)
        subprocess.run(['pkill', '-f', 'bot.depth_process'], capture_output=True, timeout=2)
        logger.info("✓ Stale processes cleaned up")
    except Exception as e:
        logger.warning(f"⚠️  Cleanup warning: {e}")

    # Try to initialize concurrent_capture (new optimized path)
    if USE_CONCURRENT_CAPTURE:
        try:
            concurrent_capture = ConcurrentCapture('./depth_wrapper')
            logger.info("✓ Concurrent RGB+Depth capture initialized (optimized non-blocking mode)")
        except Exception as e:
            logger.error(f"❌ Concurrent capture failed: {e}, falling back to multiprocessing")
            concurrent_capture = None

    # Only validate cameras with old system if NOT using concurrent_capture
    if concurrent_capture is None:
        logger.info("📋 Validating cameras with multiprocessing system...")
        rgb_ok, depth_ok = validate_cameras()

        if not rgb_ok:
            logger.warning("⚠️  RGB camera not available (continuing anyway for motor testing)")

        logger.info(f"RGB camera: {'✓ Available' if rgb_ok else '⚠️  Unavailable (mock mode)'}")
        logger.info(f"Depth camera: {'✓ Real' if depth_ok else '⚠️  Mock'}")
    else:
        # Concurrent capture is active - no need to validate with old system
        logger.info("RGB camera: ⚠️  Unavailable (using concurrent_capture RGB)")
        logger.info("Depth camera: ✓ Real (via concurrent_capture)")

    # Initialize YOLO for object detection
    init_yolo_model()

    # Initialize motor controller (Arduino Mega serial connection)
    init_motor_controller()

    # If concurrent_capture failed, fall back to multiprocessing depth_process
    if concurrent_capture is None:
        logger.info("📋 Using multiprocessing fallback for camera capture")
        # Create multiprocessing queues
        camera_rgb_queue = Queue(maxsize=2)  # Drop old RGB frames
        depth_frame_queue = Queue(maxsize=1)  # Drop old depth frames

        # Start depth camera in multiprocessing (fixed frame reader timeout logic)
        depth_process = Process(target=depth_camera_worker, args=(depth_frame_queue, camera_rgb_queue), daemon=True)
        depth_process.start()
        logger.info("✓ Depth camera multiprocessing started")


@app.before_request
def init_on_first_request():
    init_cameras_once()


@app.route('/')
def index():
    # Add timestamp to force cache bust on every page load
    import time
    cache_bust = int(time.time())
    response = make_response(render_template('index.html', cache_bust=cache_bust, app_version=get_app_version()))
    # Add cache-busting headers
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0, private'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '-1'
    response.headers['ETag'] = str(cache_bust)  # Force new ETag on every request
    return response


@app.route('/video_feed')
def video_feed():
    response = Response(camera_feed_generator(),
                        mimetype='multipart/x-mixed-replace; boundary=frame')
    # Add cache-busting headers to prevent stale stream on browser refresh
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


@app.route('/api/frame')
def get_frame():
    """Return the latest frame with bounding box drawn"""
    global latest_frame, latest_bbox

    # Poll queues to ensure we have the latest frame
    poll_camera_queues()

    if latest_frame is None:
        logger.warning("❌ /api/frame: latest_frame is None")
        return jsonify({"error": "No frame available"}), 400

    # Validate frame is a proper numpy array
    if not isinstance(latest_frame, np.ndarray) or latest_frame.size == 0:
        logger.warning(f"❌ /api/frame: Invalid frame type or empty: {type(latest_frame)}")
        return jsonify({"error": "Invalid frame data"}), 400

    try:
        # Make a copy so we don't modify the original
        frame_to_send = latest_frame.copy()
        print(f"[/api/frame] Frame: shape={frame_to_send.shape}, dtype={frame_to_send.dtype}, writeable={frame_to_send.flags['WRITEABLE']}")

        # Draw bounding box if available
        with bbox_lock:
            print(f"[/api/frame] latest_bbox = {latest_bbox}")  # DIAGNOSTIC
            if latest_bbox is not None:
                x1, y1, x2, y2 = latest_bbox
                print(f"🎨 Drawing bbox: {latest_bbox}")

                # Check pixel before drawing (check actual line pixel, not offset)
                check_x = min(x1 + 1, x2 - 1)
                check_y = y1 + 1
                if 0 <= check_x < frame_to_send.shape[1] and 0 <= check_y < frame_to_send.shape[0]:
                    print(f"  Before drawing: pixel at ({check_x}, {check_y}) = {frame_to_send[check_y, check_x]}")

                # Draw rectangle using direct pixel manipulation (OpenCV broken on Jetson)
                draw_line_direct(frame_to_send, (x1, y1), (x2, y1), (0, 255, 0), 3)  # top
                draw_line_direct(frame_to_send, (x2, y1), (x2, y2), (0, 255, 0), 3)  # right
                draw_line_direct(frame_to_send, (x2, y2), (x1, y2), (0, 255, 0), 3)  # bottom
                draw_line_direct(frame_to_send, (x1, y2), (x1, y1), (0, 255, 0), 3)  # left

                # Check if top-left corner was drawn
                if 0 <= check_x < frame_to_send.shape[1] and 0 <= check_y < frame_to_send.shape[0]:
                    print(f"  After drawing: pixel at ({check_x}, {check_y}) = {frame_to_send[check_y, check_x]}")

                # Draw crosshair at center
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                draw_line_direct(frame_to_send, (cx - 20, cy), (cx + 20, cy), (0, 255, 0), 2)
                draw_line_direct(frame_to_send, (cx, cy - 20), (cx, cy + 20), (0, 255, 0), 2)
                print(f"✓ Bbox drawn successfully")

        ret, buffer = cv2.imencode('.jpg', frame_to_send)
        if not ret:
            logger.warning("❌ /api/frame: cv2.imencode failed")
            return jsonify({"error": "Failed to encode frame"}), 500

        frame_bytes = buffer.tobytes()
        logger.debug(f"✓ /api/frame: returning {len(frame_bytes)} bytes")
        return Response(frame_bytes, mimetype='image/jpeg')
    except Exception as e:
        logger.error(f"❌ /api/frame error: {e}")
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


@app.route('/api/capture', methods=['GET'])
def api_capture():
    """Return both RGB and depth frames as hex-encoded JSON."""
    global latest_frame, latest_depth_frame

    try:
        # Poll to get latest frames
        poll_camera_queues()

        if latest_frame is None or latest_depth_frame is None:
            return jsonify({'error': 'Capture failed - no frames available'}), 500

        # Convert frames to hex strings
        color_hex = latest_frame.tobytes().hex()
        depth_hex = latest_depth_frame.depth_map.tobytes().hex() if hasattr(latest_depth_frame, 'depth_map') else latest_depth_frame.tobytes().hex()

        return jsonify({
            'color_frame': {
                'data': color_hex,
                'shape': list(latest_frame.shape),
                'dtype': str(latest_frame.dtype)
            },
            'depth_frame': {
                'data': depth_hex,
                'shape': list(latest_depth_frame.depth_map.shape) if hasattr(latest_depth_frame, 'depth_map') else list(latest_depth_frame.shape),
                'dtype': 'uint16'
            },
            'rgb_timestamp': time.time(),
            'depth_timestamp': time.time()
        })
    except Exception as e:
        logger.error(f"❌ /api/capture error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/debug/concurrent', methods=['GET'])
def debug_concurrent():
    """Return diagnostic state of concurrent capture system."""
    global concurrent_capture

    if concurrent_capture is None:
        return jsonify({
            'status': 'Not using concurrent capture',
            'mode': 'multiprocessing fallback'
        })

    try:
        diagnostics = concurrent_capture.get_diagnostics()
        return jsonify({
            'status': 'OK',
            'mode': 'concurrent_capture',
            'diagnostics': diagnostics
        })
    except Exception as e:
        logger.error(f"❌ /api/debug/concurrent error: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# Motor Control Helper
# ============================================================================

def execute_motor_command(method_name: str, display_name: str):
    """Execute a motor command with error handling.

    Args:
        method_name: Name of MotorController method to call
        display_name: Human-readable name for logging/response

    Returns:
        JSON response tuple (dict, status_code)
    """
    if not motor_controller:
        return jsonify({"error": "Motor controller not available"}), 503

    try:
        method = getattr(motor_controller, method_name)
        result = method()
        logger.info(f"✓ Motor command '{display_name}': {result.status.value}")
        return jsonify({
            "status": result.status.value,
            "message": result.message or display_name
        }), 200 if result.status == CommandStatus.OK else 500
    except Exception as e:
        logger.error(f"❌ Motor command '{display_name}' error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e), "command": display_name}), 500

# ============================================================================
# Motor Control Endpoints
# ============================================================================

@app.route('/api/motor/move_forward_slow', methods=['POST'])
def motor_move_forward_slow():
    """Move forward at slow speed."""
    return execute_motor_command("move_forward_slow", "Moving forward (slow)")


@app.route('/api/motor/move_forward_normal', methods=['POST'])
def motor_move_forward_normal():
    """Move forward at normal speed."""
    return execute_motor_command("move_forward_normal", "Moving forward (normal)")


@app.route('/api/motor/move_forward', methods=['POST'])
def motor_move_forward():
    """Move forward at normal speed (default)."""
    return execute_motor_command("move_forward", "Moving forward (normal)")


@app.route('/api/motor/move_forward_fast', methods=['POST'])
def motor_move_forward_fast():
    """Move forward at fast speed."""
    return execute_motor_command("move_forward_fast", "Moving forward (fast)")


@app.route('/api/motor/move_backward_slow', methods=['POST'])
def motor_move_backward_slow():
    """Move backward at slow speed."""
    return execute_motor_command("move_backward_slow", "Moving backward (slow)")


@app.route('/api/motor/move_backward_normal', methods=['POST'])
def motor_move_backward_normal():
    """Move backward at normal speed."""
    return execute_motor_command("move_backward_normal", "Moving backward (normal)")


@app.route('/api/motor/move_backward', methods=['POST'])
def motor_move_backward():
    """Move backward at normal speed (default)."""
    return execute_motor_command("move_backward", "Moving backward (normal)")


@app.route('/api/motor/move_backward_fast', methods=['POST'])
def motor_move_backward_fast():
    """Move backward at fast speed."""
    return execute_motor_command("move_backward_fast", "Moving backward (fast)")


@app.route('/api/motor/turn_left_slow', methods=['POST'])
def motor_turn_left_slow():
    """Turn left at slow speed."""
    return execute_motor_command("turn_left_slow", "Turning left (slow)")


@app.route('/api/motor/turn_left_normal', methods=['POST'])
def motor_turn_left_normal():
    """Turn left at normal speed."""
    return execute_motor_command("turn_left_normal", "Turning left (normal)")


@app.route('/api/motor/turn_left', methods=['POST'])
def motor_turn_left():
    """Turn left at normal speed (default)."""
    return execute_motor_command("turn_left", "Turning left (normal)")


@app.route('/api/motor/turn_left_fast', methods=['POST'])
def motor_turn_left_fast():
    """Turn left at fast speed."""
    return execute_motor_command("turn_left_fast", "Turning left (fast)")


@app.route('/api/motor/turn_right_slow', methods=['POST'])
def motor_turn_right_slow():
    """Turn right at slow speed."""
    return execute_motor_command("turn_right_slow", "Turning right (slow)")


@app.route('/api/motor/turn_right_normal', methods=['POST'])
def motor_turn_right_normal():
    """Turn right at normal speed."""
    return execute_motor_command("turn_right_normal", "Turning right (normal)")


@app.route('/api/motor/turn_right', methods=['POST'])
def motor_turn_right():
    """Turn right at normal speed (default)."""
    return execute_motor_command("turn_right", "Turning right (normal)")


@app.route('/api/motor/turn_right_fast', methods=['POST'])
def motor_turn_right_fast():
    """Turn right at fast speed."""
    return execute_motor_command("turn_right_fast", "Turning right (fast)")


@app.route('/api/motor/stop', methods=['POST'])
def motor_stop():
    """Stop all motors."""
    return execute_motor_command("stop", "All motors stopped")


@app.route('/api/debug/depth')
def debug_depth():
    """Debug endpoint showing depth frame flow metrics"""
    global latest_depth_frame, depth_endpoint_calls, depth_frames_received

    with depth_endpoint_lock:
        metrics = {
            "endpoint_calls": depth_endpoint_calls,
            "frames_received": depth_frames_received,
            "has_latest_frame": latest_depth_frame is not None,
            "latest_frame_id": latest_depth_frame.frame_id if latest_depth_frame else None,
        }

    logger.info(f"📊 Depth debug: {metrics}")
    return jsonify(metrics)


@app.route('/api/clear', methods=['POST'])
def clear_inference():
    """Clear the inference state (reset to idle)."""
    global inference_state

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

    logger.info("✓ Inference state cleared")
    return jsonify({"status": "cleared"})


@app.route('/api/depth')
def get_depth():
    """Return depth map info and latest distance measurement"""
    global latest_depth_frame

    if latest_depth_frame is None:
        return jsonify({"error": "No depth frame available"}), 400

    try:
        depth_map = latest_depth_frame.depth_map
        height, width = depth_map.shape[:2]
        center_x = width // 2
        center_y = height // 2
        center_depth = int(depth_map[center_y, center_x]) if depth_map[center_y, center_x] > 0 else None

        depth_data = {
            "frame_id": latest_depth_frame.frame_id,
            "timestamp_ms": latest_depth_frame.timestamp_ms,
            "height": height,
            "width": width,
            "min_depth_mm": int(depth_map.min()),
            "max_depth_mm": int(depth_map.max()),
            "center_distance_mm": center_depth,
        }

        return jsonify(depth_data)
    except Exception as e:
        logger.error(f"❌ /api/depth error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/api/depth/frame')
def get_depth_frame():
    """Return depth map as a colorized JPEG image"""
    global latest_depth_frame, depth_endpoint_calls, depth_frames_received

    # Track endpoint calls
    with depth_endpoint_lock:
        depth_endpoint_calls += 1
        calls = depth_endpoint_calls

    # Poll queues to ensure we have the latest frame
    depth_polled = poll_camera_queues()

    if depth_polled:
        logger.info(f"🎬 /api/depth/frame call #{calls}: NEW frame polled (ID: {latest_depth_frame.frame_id})")
    else:
        logger.debug(f"📽️  /api/depth/frame call #{calls}: reusing frame ID {latest_depth_frame.frame_id if latest_depth_frame else 'None'} (received {depth_frames_received} total)")

    if latest_depth_frame is None:
        logger.warning(f"⚠️  /api/depth/frame call #{calls}: No depth frame available! (Queue empty, 0 frames received total)")
        return jsonify({"error": "No depth frame available"}), 503

    try:
        depth_map = latest_depth_frame.depth_map

        # Normalize depth to 0-255 using percentile-based scaling
        # This makes the visualization more useful by ignoring extreme outliers
        valid_depths = depth_map[depth_map > 0]
        if len(valid_depths) == 0:
            # No valid depth data, return black frame
            black_frame = np.zeros((depth_map.shape[0], depth_map.shape[1], 3), dtype=np.uint8)
            ret, buffer = cv2.imencode('.jpg', black_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            return Response(buffer.tobytes(), mimetype='image/jpeg')

        # Use 2nd-98th percentile for better contrast
        p2 = np.percentile(valid_depths, 2)
        p98 = np.percentile(valid_depths, 98)

        # Clamp and normalize
        depth_normalized = np.clip(depth_map, p2, p98)
        depth_normalized = ((depth_normalized - p2) / (p98 - p2) * 255).astype(np.uint8)

        # Apply colormap: blue (close) to red (far)
        depth_colored = cv2.applyColorMap(depth_normalized, cv2.COLORMAP_TURBO)

        # Encode as JPEG with 80% quality
        ret, buffer = cv2.imencode('.jpg', depth_colored, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ret:
            return jsonify({"error": "Failed to encode depth frame"}), 500

        logger.debug(f"✓ /api/depth/frame: returning {len(buffer.tobytes())} bytes")
        return Response(buffer.tobytes(), mimetype='image/jpeg')
    except Exception as e:
        logger.error(f"❌ /api/depth/frame error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/infer', methods=['GET'])
def infer():
    """Capture current frame from concurrent_capture and run inference synchronously"""
    global concurrent_capture, inference_state

    try:
        # Get frames from concurrent_capture
        if concurrent_capture is None:
            return jsonify({"error": "Concurrent capture not available"}), 500

        rgb_frame, depth_frame = concurrent_capture.get_frames()

        if rgb_frame is None:
            return jsonify({"error": "No RGB frame available"}), 400

        # Encode RGB frame as JPEG in memory
        success, jpeg_bytes = cv2.imencode('.jpg', rgb_frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not success:
            return jsonify({"error": "Failed to encode JPEG"}), 500

        # Run inference synchronously
        result = inference_client.classify_and_grasp(jpeg_bytes.tobytes())

        if not result:
            return jsonify({"error": "Inference failed"}), 500

        # Encode RGB frame as hex for response
        rgb_hex = rgb_frame.tobytes().hex()

        # Extract depth distance if available
        distance_cm = None
        if depth_frame is not None:
            try:
                depth_map = depth_frame.depth_map
                # Get median depth from center region
                h, w = depth_map.shape
                center_region = depth_map[h//4:3*h//4, w//4:3*w//4]
                valid_depths = center_region[center_region > 0]
                if len(valid_depths) > 0:
                    distance_cm = int(np.median(valid_depths) / 10)  # Convert mm to cm
            except Exception as e:
                logger.warning(f"Failed to extract depth distance: {e}")

        # Update inference state
        with inference_lock:
            inference_state["status"] = "complete"
            inference_state["object_type"] = result.object_type
            inference_state["confidence"] = result.confidence
            inference_state["location"] = result.location
            inference_state["surface"] = result.surface_type
            inference_state["obstacles"] = result.obstacles
            inference_state["grasp_point"] = result.grasp_point
            inference_state["approach_angle"] = result.approach_angle
            inference_state["reasoning"] = result.reasoning

        # Return inference result with RGB frame
        return jsonify({
            "status": "success",
            "object_type": result.object_type,
            "confidence": result.confidence,
            "location": result.location,
            "surface_type": result.surface_type,
            "obstacles": result.obstacles,
            "grasp_point": result.grasp_point,
            "approach_angle_deg": result.approach_angle,
            "approach_distance_cm": distance_cm,
            "reasoning": result.reasoning,
            "rgb_frame": rgb_hex,
            "rgb_frame_shape": list(rgb_frame.shape),
            "rgb_frame_dtype": str(rgb_frame.dtype)
        })

    except Exception as e:
        logger.error(f"❌ /api/infer error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@app.route('/api/retrieve', methods=['GET'])
def retrieve():
    """Retrieve a specific target object using visual + depth reasoning.

    Query parameters:
        target: Object name to find (e.g., "prescription bottle", "remote control")

    Returns JSON with:
        {
            "object_type": "prescription_bottle",
            "confidence": 0.85,
            "distance_cm": 150,
            "approach_angle_deg": 15.5,
            "grasp_point": [320, 240],
            "bounding_box": [280, 200, 360, 280],
            "reasoning": "...",
            "annotated_frame_b64": "base64_encoded_jpeg_with_overlay"
        }
    """
    global concurrent_capture

    try:
        # Get target object name from query parameter
        target_name = request.args.get('target', '').strip()
        if not target_name:
            return jsonify({"error": "Missing 'target' query parameter"}), 400

        # Check concurrent_capture is available
        if concurrent_capture is None:
            return jsonify({"error": "Camera not available"}), 500

        # Get current frames
        rgb_frame, depth_frame = concurrent_capture.get_frames()
        if rgb_frame is None:
            return jsonify({"error": "No RGB frame available"}), 400

        # Import retrieval pipeline
        from bot.retrieval import retrieve_object
        import base64
        import cv2

        # Run targeted retrieval
        result = retrieve_object(target_name, rgb_frame, depth_frame)

        if result is None:
            return jsonify({"error": "Object not found or inference failed"}), 404

        # Create annotated frame with bounding box overlay
        annotated_frame = rgb_frame.copy()

        # If bounding box is full-frame, estimate from grasp point instead
        bbox_to_draw = result.bounding_box
        if result.bounding_box and result.bounding_box == (0, 0, 639, 479):
            # Full-frame bbox is unreliable, use grasp point instead
            if result.grasp_point:
                gx, gy = result.grasp_point
                # Draw 80x80 box around grasp point
                box_size = 40
                x1 = max(0, gx - box_size)
                y1 = max(0, gy - box_size)
                x2 = min(639, gx + box_size)
                y2 = min(479, gy + box_size)
                bbox_to_draw = (x1, y1, x2, y2)

        if bbox_to_draw:
            x1, y1, x2, y2 = bbox_to_draw
            # Draw bounding box rectangle in bright yellow
            cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), (0, 255, 255), 3)

            # Draw label with object type and confidence
            label = f"{result.object_type.title()} ({result.confidence:.0%})"
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.7
            font_thickness = 2
            label_size = cv2.getTextSize(label, font, font_scale, font_thickness)[0]

            # Draw label background
            label_x, label_y = x1, max(y1 - 10, label_size[1] + 5)
            cv2.rectangle(annotated_frame,
                        (label_x, label_y - label_size[1] - 5),
                        (label_x + label_size[0] + 5, label_y + 5),
                        (0, 255, 255), -1)

            # Draw label text
            cv2.putText(annotated_frame, label, (label_x + 3, label_y - 3),
                       font, font_scale, (0, 0, 0), font_thickness)

            # Draw grasp point as a circle
            if result.grasp_point:
                gx, gy = result.grasp_point
                cv2.circle(annotated_frame, (gx, gy), 5, (0, 255, 0), -1)
                cv2.circle(annotated_frame, (gx, gy), 10, (0, 255, 0), 2)

        # Encode annotated frame as base64 JPEG
        success, jpeg_bytes = cv2.imencode('.jpg', annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        annotated_b64 = base64.b64encode(jpeg_bytes).decode('utf-8') if success else None

        # Return structured result with annotated frame
        return jsonify({
            "status": "success",
            "object_type": result.object_type,
            "confidence": float(result.confidence),
            "distance_cm": result.distance_cm,
            "approach_angle_deg": float(result.approach_angle_deg) if result.approach_angle_deg else None,
            "grasp_point": list(result.grasp_point) if result.grasp_point else None,
            "bounding_box": list(result.bounding_box) if result.bounding_box else None,
            "reasoning": result.reasoning,
            "annotated_frame_b64": annotated_b64,
        })

    except Exception as e:
        logger.error(f"❌ /api/retrieve error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@app.route('/api/log-result', methods=['POST'])
def log_result():
    """
    Log an inference result to CSV for tracking demo results.

    Expected JSON payload:
    {
        "filename": "image.jpg",
        "object_type": "mug",
        "confidence": 0.85,
        "grasp_point": "handle",
        "approach_angle": "45°",
        "location": "center of image, approximately 1 foot from camera",
        "success": true,  # Optional: auto-detected from confidence > 0.7 if not provided
        "success_notes": "Good lighting, clear object"  # Optional
    }
    """
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "No JSON payload"}), 400

        filename = data.get("filename", "unknown")
        object_type = data.get("object_type")
        confidence = data.get("confidence")
        grasp_point = data.get("grasp_point")
        approach_angle = data.get("approach_angle")
        location = data.get("location")
        success = data.get("success")  # Can be None for auto-detect
        success_notes = data.get("success_notes", "")

        # Log the result
        result = log_inference_result(
            filename=filename,
            object_type=object_type,
            confidence=confidence,
            grasp_point=grasp_point,
            approach_angle=approach_angle,
            location=location,
            success=success,
            success_notes=success_notes
        )

        if result:
            return jsonify({
                "status": "success",
                "message": f"Logged result for {object_type}",
                "csv_path": str(RESULTS_CSV)
            }), 201
        else:
            return jsonify({"error": "Failed to write CSV"}), 500

    except Exception as e:
        logger.error(f"❌ Log result error: {e}")
        return jsonify({"error": str(e)}), 500


def cleanup_processes():
    """Clean up camera process and motor controller on shutdown."""
    global concurrent_capture, depth_process, motor_controller

    # Stop motors and close serial connection
    if motor_controller:
        logger.info("🛑 Stopping motors...")
        try:
            motor_controller.stop()
            motor_controller.close()
            logger.info("✓ Motor controller closed")
        except Exception as e:
            logger.warning(f"⚠️  Error closing motor controller: {e}")

    logger.info("🛑 Shutting down camera process...")

    # Clean up concurrent_capture if active
    if concurrent_capture is not None:
        try:
            concurrent_capture.cleanup()
            logger.info("✓ Concurrent capture cleaned up")
        except Exception as e:
            logger.warning(f"⚠️  concurrent_capture cleanup warning: {e}")

    # Clean up multiprocessing depth_process fallback
    if depth_process and depth_process.is_alive():
        logger.info("Stopping depth/RGB camera process...")
        depth_process.terminate()
        depth_process.join(timeout=5)
        if depth_process.is_alive():
            depth_process.kill()
            depth_process.join()

    logger.info("✓ Camera process stopped")


if __name__ == '__main__':
    # Configure logging for production
    logging.getLogger('werkzeug').setLevel(logging.WARNING)

    logger.info("="*70)
    logger.info("AccessBot - Production Dual-Camera Capture")
    logger.info("="*70)

    # Clean up any stale processes from previous runs
    logger.info("🧹 Cleaning up stale processes...")
    try:
        import subprocess
        subprocess.run(['pkill', '-f', 'depth_wrapper'], capture_output=True, timeout=2)
        time.sleep(0.5)
        subprocess.run(['pkill', '-f', 'bot.camera_process'], capture_output=True, timeout=2)
        subprocess.run(['pkill', '-f', 'bot.depth_process'], capture_output=True, timeout=2)
        logger.info("✓ Stale processes cleaned up")
    except Exception as e:
        logger.warning(f"⚠️  Cleanup warning: {e}")

    # Camera initialization is now done on first Flask request via init_cameras_once()

    # Register cleanup on exit
    atexit.register(cleanup_processes)
    signal.signal(signal.SIGINT, lambda s, f: (cleanup_processes(), exit(0)))
    signal.signal(signal.SIGTERM, lambda s, f: (cleanup_processes(), exit(0)))

    logger.info("✓ Flask ready with live depth camera")
    logger.info("🚀 AccessBot UI running on http://0.0.0.0:5000")
    logger.info("="*70)

    try:
        app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
    finally:
        cleanup_processes()
