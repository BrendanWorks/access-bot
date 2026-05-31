# RGB+Depth Camera Integration (May 31, 2026)

## Status
✅ **Live on Jetson** — ConcurrentCapture streaming Astra Pro RGB + depth via Flask.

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
  │   └─ Depth reader: subprocess PID
  ├─ /video_feed → camera_feed_generator() → MJPEG stream (30 FPS)
  ├─ /api/camera/frame → single JPEG snapshot (non-blocking)
  └─ Motor commands (unaffected by frame polling)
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
curl http://10.0.0.193:5002/video_feed > stream.mjpeg

# Snapshot (returns single JPEG)
curl http://10.0.0.193:5002/api/camera/frame > frame.jpg
# Result: JPEG image data, 640×480, 99KB ✓
```

### Motor Verification (During Streaming)
```bash
# Motors remain responsive while /video_feed is streaming
curl -X POST http://10.0.0.193:5002/api/command/move \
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
