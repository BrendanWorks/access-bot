# RGB+Depth Camera Integration (May 31, 2026)

## Status
✅ **Live on Jetson** — ConcurrentCapture streaming Astra Pro RGB + depth via Flask.
✅ **Web UI integrated** — RGB feed, colorized depth, and raw depth data (numbers) live-updating in browser.
✅ **Depth data API** — `/api/depth/data` returns real-time statistics and spatial grid (19,200 pixels available).

## Architecture

### Hardware
- **Astra Pro** depth camera (OrbbecSDK backend)
- RGB extracted from Astra Pro via `/dev/video0`
- Depth processed in subprocess (depth_wrapper)

### Software Stack
```
Flask (control_ui.py)
  ├─ ConcurrentCapture (concurrent_capture module)
  │   ├─ RGB reader: /dev/video0 (1280×720)
  │   └─ Depth reader: subprocess PID (160×120, uint16 mm)
  ├─ RGB Endpoints:
  │   ├─ /video_feed → MJPEG stream (30 FPS)
  │   └─ /api/camera/frame → JPEG snapshot
  ├─ Depth Endpoints:
  │   ├─ /api/depth/frame → colorized JPEG (TURBO, 160×120)
  │   └─ /api/depth/data → JSON with stats + spatial grid
  └─ Motor commands (unaffected by polling, no blocking)
```

## Endpoints

### `/video_feed` (Streaming)
**Purpose:** Live MJPEG stream for web UI

**Response:**
- MIME type: `multipart/x-mixed-replace; boundary=frame`
- Frame rate: ~30 FPS
- Encoding: JPEG (from latest RGB frame)
- Non-blocking: polling happens in background, doesn't stall request

**Usage (HTML):**
```html
<img src="/video_feed" />
```

### `/api/camera/frame` (Snapshot)
**Purpose:** Single JPEG frame on demand

**Response:**
- MIME type: `image/jpeg`
- Size: ~100KB per frame (depending on scene)
- Non-blocking: returns current `latest_frame` immediately

**Usage (JavaScript):**
```javascript
fetch('/api/camera/frame')
  .then(r => r.blob())
  .then(blob => /* display */)
```

### `/api/depth/frame` (Colorized Depth Visualization)
**Purpose:** Depth map as colorized JPEG (TURBO colormap: blue=close, red=far)

**Response:**
- MIME type: `image/jpeg`
- Resolution: 160×120 pixels
- Size: ~4KB per frame
- Colormap: Blue (close) → Cyan → Green → Yellow → Red (far)
- Normalization: 2nd-98th percentile for contrast

**Usage (HTML):**
```html
<img src="/api/depth/frame" />
```

### `/api/depth/data` (Raw Depth Statistics & Grid)
**Purpose:** Numerical depth data with statistics and spatial grid (JSON)

**Response:**
```json
{
  "frame_id": 4938,
  "timestamp_ms": 1114879,
  "shape": [120, 160],
  "valid_pixels": 8322,
  "statistics": {
    "min_mm": 317,
    "max_mm": 732,
    "mean_mm": 473.5,
    "median_mm": 470.0,
    "std_mm": 91.7
  },
  "center_depth_mm": 0,
  "grid_subsampled": {
    "spacing_pixels": 16,
    "values": [[...], [...], ...]
  }
}
```

**Data Format:**
- All depths in millimeters (uint16)
- Valid range: ~300–700mm typical
- 0 = invalid/no-signal pixel
- Full grid: 160×120 (19,200 pixels)
- Subsampled grid: 10×8 (every 16 pixels for readability)

**Usage (JavaScript):**
```javascript
fetch('/api/depth/data')
  .then(r => r.json())
  .then(data => {
    console.log(`Valid: ${data.valid_pixels} pixels`);
    console.log(`Range: ${data.statistics.min_mm}–${data.statistics.max_mm}mm`);
    console.log(`Mean: ${data.statistics.mean_mm.toFixed(1)}mm`);
  })
```

## Design Decisions

### Why ConcurrentCapture?
1. **Proven path** — Worked in previous app.py
2. **Non-blocking** — Frames polled in background, doesn't stall Flask
3. **Astra Pro native** — Directly reads `/dev/video0` RGB + depth subprocess
4. **Motor-safe** — Zero interference with motor control endpoints

### Why NOT Camera class?
- Camera class uses gstreamer `nvarguscamerasrc` (Jetson CSI camera only)
- Robot has Astra Pro, not CSI camera
- Would have required custom OrbbecSDK wrapper (reinventing the wheel)

### Why non-streaming single frame at `/api/camera/frame`?
- Initially tried minimal streaming endpoint
- Discovered `Camera` class was wrong hardware interface
- Restored full streaming via `/video_feed` (proven)
- Added snapshot endpoint for API calls that just need a frame

## Implementation Details

### `poll_camera_frames()`
```python
def poll_camera_frames():
    """Non-blocking poll of RGB and depth frames from ConcurrentCapture."""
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
```

**Key:** Returns immediately if no frames available. No blocking, no stalls.

### `camera_feed_generator()`
```python
def camera_feed_generator():
    """Generate MJPEG frames from ConcurrentCapture."""
    while True:
        try:
            poll_camera_frames()
            if latest_frame is None:
                time.sleep(0.033)
                continue
            ret, buffer = cv2.imencode('.jpg', latest_frame)
            # ... yield MJPEG boundary + JPEG bytes
            time.sleep(0.033)  # ~30 FPS
        except Exception as e:
            print(f"⚠ Frame generator error: {e}")
```

**Key:** Continuous polling in generator loop. Flask handles streaming protocol.

## Startup Logs (Verified May 31)

```
✓ Found Astra Pro RGB on /dev/video0, shape: (720, 1280)
[DepthReader] Thread started, PID 12363
✓ Capture system initialized
  RGB: /dev/video0 (index 0, shape (720, 1280))
  Depth: subprocess PID 12363
[ConcurrentCapture] ✓ Initialization complete
✓ ConcurrentCapture RGB+Depth initialized
✓ Motor controller connected on /dev/ttyACM0
```

## Testing

### Endpoint Tests (Jetson → Local)
```bash
# Streaming (returns infinite MJPEG stream)
curl http://<jetson-ip>:5002/video_feed > stream.mjpeg

# Snapshot (returns single JPEG)
curl http://<jetson-ip>:5002/api/camera/frame > frame.jpg
# Result: JPEG image data, 640×480, 99KB ✓
```

### Motor Verification (During Streaming)
```bash
# Motors remain responsive while /video_feed is streaming
curl -X POST http://<jetson-ip>:5002/api/command/move \
  -H "Content-Type: application/json" \
  -d '{"direction": "forward"}'
# Result: HTTP 200 OK ✓
```

## Known Limitations

1. **Frame rate:** ~30 FPS (determined by cv2.imencode JPEG performance)
2. **Resolution:** 1280×720 (Astra Pro RGB native)
3. **Compression:** JPEG quality set by CONFIG.jpeg_quality (see bot/config.py)
4. **Depth not streamed:** `/video_feed` is RGB only; depth available via `/api/capture` (polling)

## Future Work

1. **Web UI integration** — Embed `/video_feed` in robot_control.html
2. **Inference overlay** — Draw grasp point / bounding boxes on stream
3. **Depth visualization** — Send colorized depth map to separate canvas
4. **Frame synchronization** — Ensure RGB and depth align (currently independent)

## Files Modified

- **control_ui.py** (+84 lines, -9 lines)
  - Added ConcurrentCapture initialization
  - Added `poll_camera_frames()` helper
  - Added `camera_feed_generator()` for MJPEG
  - Added `/video_feed` streaming endpoint
  - Kept `/api/camera/frame` as snapshot endpoint
  - Import cv2 at module level

## Commit

Hash: `5d44e2e`  
Message: "Restore ConcurrentCapture RGB+Depth streaming for Astra Pro"  
Date: May 31, 2026

---

**Status:** Ready for web UI integration. Motors verified working during streaming.
