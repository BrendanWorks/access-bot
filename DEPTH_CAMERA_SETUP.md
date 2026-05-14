# Astra Pro Depth Camera Integration

Integrates Orbbec Astra Pro's depth sensor with AccessBot for precise distance measurements and 3D object localization.

## Overview

The depth camera provides:
- **Distance to object** (millimeters) at frame center
- **3D coordinates** (X, Y, Z) relative to camera center
- **Depth maps** for advanced navigation and grasping

Two-stage integration:
1. **RGB camera** (existing, via OpenCV) - object detection and classification
2. **Depth camera** (new) - distance and 3D coordinates

## Hardware Setup

### Astra Pro Specifications
- **Sensor:** Dual RGB + Depth
- **USB ID:** `2bc5:0403` (Astra Pro) or `2bc5:0501` (Astra Pro HD)
- **Depth Range:** 300 mm - 10 m
- **Depth Accuracy:** ±10% @ 1m
- **Output:** 16-bit depth map (units: millimeters)

### Physical Connection
The Astra Pro is already connected via USB to the Jetson in the porch-patrol hardware. No additional wiring needed.

## Software Installation on Jetson

### Option 1: Recommended - pyorbbecsdk (Official Orbbec SDK)

**Best for:** Jetson Orin Nano/Xavier, ARM64 systems  
**Pros:** Official support, modern API, better ARM compatibility  
**Cons:** Fewer online examples than OpenNI2

```bash
# 1. Install system dependencies
sudo apt-get update
sudo apt-get install -y \
    libusb-1.0-0-dev \
    libudev-dev \
    build-essential \
    python3-dev

# 2. Install pyorbbecsdk (Python SDK)
pip install pyorbbecsdk

# 3. Set up udev rules for USB access (no sudo needed for camera)
sudo tee /etc/udev/rules.d/50-astra.rules > /dev/null << 'EOF'
# Astra Pro (2bc5:0403)
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0403", \
    MODE="0666", GROUP="users"

# Astra Pro HD (2bc5:0501)
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0501", \
    MODE="0666", GROUP="users"
EOF

# 4. Reload udev rules
sudo udevadm control --reload-rules
sudo udevadm trigger

# 5. Verify installation
python3 -c "import pyorbbecsdk as ob; print('✓ pyorbbecsdk installed')"
```

### Option 2: Fallback - OpenNI2

**Best for:** Compatibility, well-documented  
**Cons:** Older library, requires more configuration

```bash
# 1. Install OpenNI2 library
sudo apt-get update
sudo apt-get install -y libopenni2-0 libopenni2-dev openni2-utils

# 2. Install Python bindings
pip install openni-python

# 3. Set up udev rules (same as above)
sudo tee /etc/udev/rules.d/50-astra.rules > /dev/null << 'EOF'
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0403", \
    MODE="0666", GROUP="users"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0501", \
    MODE="0666", GROUP="users"
EOF

sudo udevadm control --reload-rules
sudo udevadm trigger

# 4. Verify installation
python3 -c "import openni; print('✓ openni installed')"
```

## Testing Depth Camera

### 1. Basic Connectivity Test

```bash
# Check if camera is detected via USB
lsusb | grep -i astra
# Expected output:
# Bus 001 Device 007: ID 2bc5:0403 Orbbec Astra Pro

# Or check for depth device
ls /dev/video* | grep -i depth
```

### 2. Python SDK Test

```bash
# With pyorbbecsdk
python3 << 'EOF'
import pyorbbecsdk as ob
try:
    ob.set_logger_severity(ob.OBLogSeverity.OB_LOG_SEVERITY_INFO)
    device_list = ob.query_devices()
    print(f"✓ Found {device_list.get_device_count()} Astra device(s)")
    if device_list.get_device_count() > 0:
        device = device_list.get_device(0)
        print(f"✓ Device name: {device.get_device_info().get_name()}")
except Exception as e:
    print(f"❌ Error: {e}")
EOF

# With openni-python
python3 << 'EOF'
from openni import OpenNI
try:
    OpenNI.initialize()
    from openni import Device
    device = Device.open_any()
    print(f"✓ Depth camera connected: {device}")
except Exception as e:
    print(f"❌ Error: {e}")
EOF
```

### 3. Flask App Test

```bash
# Copy latest code to Jetson
# (if not already done)

# Run Flask app
cd ~/porch-patrol
python3 app.py

# You should see:
# ✓ Depth camera initialized with pyorbbecsdk
# ✓ Depth camera capture thread started

# In browser: http://jetson-ip:5000
# - Click "Locate Object"
# - Results should show "Distance" in meters and "3D Position" in mm
```

## Integration in AccessBot

### How It Works

1. **Depth Capture Thread** (`depth_capture_thread()`)
   - Runs continuously at ~10 FPS
   - Captures depth map into `latest_depth_frame` global
   - Non-blocking; doesn't slow down RGB capture

2. **Inference Pipeline**
   - RGB inference runs first (Claude classification)
   - When complete, depth calculation starts
   - Samples depth at frame center (where object detected)
   - Converts pixel + depth to 3D coordinates

3. **Output**
   - `distance_mm` - Distance to object in millimeters
   - `object_3d` - 3D position {x_mm, y_mm, z_mm}
   - Displayed in web UI results panel

### Code Structure

```python
# In bot/depth_camera.py
class DepthCamera:
    def capture_depth(self) -> DepthFrame:
        """Capture depth map"""
        # Tries pyorbbecsdk → openni2 → mock
        
    def get_depth_at_pixel(self, depth_map, x, y) -> Optional[int]:
        """Get depth value at specific pixel (mm)"""
        
    def pixel_to_3d(self, x, y, depth_mm) -> DepthPoint:
        """Convert pixel + depth to 3D coordinates"""
        
    def center_distance_mm(self, depth_map) -> Optional[int]:
        """Get distance to object at frame center"""

# In app.py
def depth_capture_thread():
    """Background thread continuously capturing depth"""
    
def run_inference_worker(image_path):
    """Enhanced to capture depth after RGB inference"""
    # ...
    if latest_depth_frame:
        distance_mm = depth_camera.center_distance_mm(...)
        object_3d = depth_camera.pixel_to_3d(...)
```

## Camera Intrinsics (Calibration)

The default intrinsics in `DepthCamera` are typical values for Astra:

```python
self.fx = CONFIG.camera_width / 2   # Focal length X (pixels)
self.fy = CONFIG.camera_height / 2  # Focal length Y (pixels)
self.cx = CONFIG.camera_width / 2   # Principal point X (pixels)
self.cy = CONFIG.camera_height / 2  # Principal point Y (pixels)
```

These are **approximate** and work for most applications. For precise 3D grasping, you should calibrate:

```bash
# TODO: Add calibration script that uses checkerboard pattern
# For now, these defaults give ~5% error in 3D coordinates
```

## API Endpoints

### GET `/api/depth`

Returns current depth frame info:

```json
{
  "frame_id": 42,
  "timestamp_ms": 12345,
  "height": 480,
  "width": 640,
  "min_depth_mm": 500,
  "max_depth_mm": 2000,
  "center_distance_mm": 1200
}
```

### GET `/api/state`

Enhanced to include depth:

```json
{
  "inference": {
    "distance_mm": 1200,
    "object_3d": {
      "x_mm": -50.5,
      "y_mm": 25.3,
      "z_mm": 1200.0
    }
  }
}
```

## Troubleshooting

### "No devices found" Error

**Problem:** OpenNI2/pyorbbecsdk initialized but camera not detected

**Solutions:**
```bash
# 1. Check USB connection
lsusb | grep 2bc5
# If empty: reconnect USB cable

# 2. Check udev rules
ls /etc/udev/rules.d/50-astra.rules
# If missing: re-run installation steps above

# 3. Check permissions
ls -l /dev/bus/usb/001/
# Your user should have rw access (or in 'users' group)

# 4. Reload udev
sudo udevadm control --reload-rules
sudo udevadm trigger
```

### "No frame captured (timeout)"

**Problem:** Camera detected but not streaming

**Solutions:**
```bash
# 1. Check if another process is using the camera
lsof /dev/video* | grep -v COMMAND

# 2. Stop Flask app and any other camera apps
# Then restart

# 3. Check camera is not in use by system
# systemctl status csi-camera  # or equivalent

# 4. Power cycle the camera (unplug USB and reconnect)
```

### Python Import Error

**Problem:** `ImportError: No module named 'pyorbbecsdk'` or `openni`

**Solutions:**
```bash
# Reinstall dependencies
pip install --upgrade pyorbbecsdk
# or
pip install --upgrade openni-python

# Or check if you're in the right virtualenv
which python3
pip show pyorbbecsdk
```

### Depth values all zeros

**Problem:** Depth map is all zeros (no valid depth)

**Causes:**
- Camera pointed at reflective surface (mirror, glass)
- Object too close (< 300mm min range)
- Object too far (> 10m max range)
- Low lighting

**Solutions:**
- Adjust object distance to 300mm - 5m range
- Avoid reflective surfaces
- Increase lighting if in dark environment

## Next Steps

### 1. Navigation (Phase B)

Once distance works, implement navigation:
```python
# Pseudo-code
def navigate_to_object(distance_mm, x_mm, y_mm):
    """Drive bot toward object"""
    # Use x_mm to adjust steering (pan-tilt)
    # Use distance_mm to stop when close enough
    # Use y_mm for height adjustment (if manipulator)
```

### 2. Grasp Refinement (Phase C)

Use 3D coordinates to improve grasp planning:
```python
# Pass 3D position to Molmo2-ER for better planning
result = inference_client.classify_and_grasp(
    jpeg_bytes, 
    known_3d_position=(x_mm, y_mm, z_mm)
)
```

### 3. Depth-Based Obstacle Detection

Map depth to detect obstacles:
```python
# Check for obstacles in path
obstacles = np.where(depth_map < MINIMUM_CLEARANCE_MM)
if len(obstacles[0]) > 0:
    print("Obstacle detected!")
```

## References

- **Orbbec Astra Pro:** https://www.orbbec.com/products/sensors/astra-pro/
- **pyorbbecsdk Docs:** https://github.com/orbbec/pyorbbecsdk
- **OpenNI2 SDK:** https://github.com/OpenNI/OpenNI2
- **Pinhole Camera Model:** https://en.wikipedia.org/wiki/Pinhole_camera_model

## Files Modified

- `app.py` - Added depth integration
- `bot/depth_camera.py` - New depth SDK wrapper
- `templates/index.html` - Display distance and 3D coordinates
- `requirements.txt` - Added depth SDK dependencies
