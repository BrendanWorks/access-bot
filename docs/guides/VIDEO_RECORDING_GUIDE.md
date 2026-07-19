# Video Recording Guide

AccessBot can record the entire autonomous retrieval sequence with real-time overlays showing:
- **Timecode** (HH:MM:SS.mmm) — exact timing of each frame
- **Autonomy State** (SCAN, APPROACH, ALIGN, GRASP, RETREAT, DROP) — current state
- **Inference Results** (object type, confidence, AprilTag ID) — what the model detected
- **Distance** (mm) — depth sensor reading
- **Object Bounding Box** — visual localization of detected object

Videos are saved as MP4 files (H.264 codec, 30 FPS, 1280×720) to `data/videos/demo_run_TIMESTAMP.mp4`.

---

## Quick Start: Record a Demo Run

### On Jetson Hardware

```bash
cd /home/jetson/porch-patrol

# Set API keys
export ANTHROPIC_API_KEY="sk-ant-..."
export DROPPED_OBJECT_ENDPOINT="https://..."

# Run sequence with video recording
python3 scripts/run_autonomy_with_video.py
```

Expected output:
```
[RECORD] Starting video recording...
[RECORD] Video will be saved to: data/videos/demo_run_20260527_142530.mp4

[RUN] Starting autonomous sequence...
[  1] scan         | Depth: unknown   | Frame: 1
[  2] approach     | Depth: 1500mm    | Frame: 2
[ 15] approach     | Depth: 300mm     | Frame: 15
...
[RECORD] Video saved: data/videos/demo_run_20260527_142530.mp4
[RECORD] Frames: 120 @ 30 FPS
[RECORD] Duration: 4.0 seconds
```

Video saved to `data/videos/demo_run_20260527_142530.mp4` — ready to share!

---

## Integration with Flask Web App

If using the Flask control UI, add video recording routes:

```python
# In control_ui.py or your Flask app
from bot.video_recorder import init_video_recorder

app = Flask(__name__)
init_video_recorder(app)  # Adds /api/record/start, /api/record/stop routes
```

### API Endpoints

#### POST /api/record/start
Start a new video recording.

**Response:**
```json
{
  "status": "recording",
  "file": "demo_run_20260527_142530.mp4",
  "path": "/home/jetson/porch-patrol/data/videos/demo_run_20260527_142530.mp4"
}
```

#### POST /api/record/stop
Stop recording and save file.

**Response:**
```json
{
  "status": "stopped",
  "file": "demo_run_20260527_142530.mp4",
  "path": "/home/jetson/porch-patrol/data/videos/demo_run_20260527_142530.mp4",
  "frames": 120
}
```

#### GET /api/record/status
Get current recording status.

**Response:**
```json
{
  "is_recording": true,
  "file": "demo_run_20260527_142530.mp4",
  "frames": 45
}
```

---

## Manual Video Recording Integration

If you need to control recording from your own script:

```python
from bot.video_recorder import VideoRecorder, InferenceOverlay
from bot.depth_camera_orbbecsdk import DepthCamera
from bot.autonomy import AutonomyStateMachine

# Initialize
recorder = VideoRecorder()
camera = DepthCamera()
sm = AutonomyStateMachine(...)

# Start recording
recorder.start()

# In your main loop:
while not_done:
    # Capture frame
    rgb_frame = camera.capture_rgb()
    
    # Build overlay data
    overlay = InferenceOverlay(
        object_type="bottle",
        confidence=0.95,
        apriltag_id=123,
        image_center_x=640,
        image_center_y=360,
    )
    
    # Write frame with overlays
    recorder.write_frame(
        frame=rgb_frame.rgb_image,
        state=sm.state.value,
        inference_result=overlay,
        distance_mm=300,
    )
    
    # Step your sequence
    sm.step()

# Stop and save
output_path = recorder.stop()
print(f"Video saved to {output_path}")
```

---

## Overlay Details

### Timecode (Bottom-Left)
- Format: `HH:MM:SS.mmm`
- Color: Cyan
- Example: `00:00:05.250`
- Updates every frame (1ms precision)

### Autonomy State (Top-Left)
- Format: `State: APPROACH`
- Color: Green (or red if ERROR)
- Reflects current state machine state

### Inference Results (Top-Right)
- Format:
  ```
  Object: bottle
  Confidence: 0.95
  AprilTag: 123
  ```
- Color: Blue
- Appears only if inference result available

### Distance (Right-Center)
- Format: `Distance: 300mm`
- Color: Orange
- Depth sensor reading, updates every frame

### Object Bounding Box (Center)
- Bounding box (square) around detected object center
- Crosshair in center (+ symbol)
- Color: Green
- Size: ±80 pixels from center

---

## Video File Specs

| Property | Value |
|----------|-------|
| Codec | H.264 (mp4v) |
| Resolution | 1280×720 |
| Frame Rate | 30 FPS |
| Container | MP4 |
| Color Space | BGR (OpenCV) |
| Output Dir | `data/videos/` |
| Filename Format | `demo_run_YYYYMMDD_HHMMSS.mp4` |

### File Size Estimate
- 30 FPS, 1280×720, ~1-2 Mbps bitrate
- ~1 minute video = ~75-150 MB
- 10-minute video = ~750MB-1.5GB

---

## Playback & Sharing

### Play Video Locally
```bash
ffplay data/videos/demo_run_20260527_142530.mp4
```

### Convert to Other Formats (if needed)
```bash
# Convert to WebM (better for web)
ffmpeg -i demo_run_20260527_142530.mp4 -c:v libvpx-vp9 -crf 30 output.webm

# Convert to H.265 (smaller file size)
ffmpeg -i demo_run_20260527_142530.mp4 -c:v libx265 -crf 28 output.mp4
```

### Share Video
Videos are already in MP4 format compatible with:
- YouTube, TikTok, Instagram
- Email, Slack, Discord
- GitHub (upload to releases)
- Dropbox, Google Drive, OneDrive

---

## Troubleshooting

### Video file is 0 bytes
- Make sure `data/videos/` directory exists and is writable
- Check that `recorder.stop()` was called
- Verify `recorder.writer` was successfully opened

### No RGB frames in overlay
- Depth camera not initialized properly
- Check USB connection: `lsusb | grep Orbbec`
- Check camera light (needs visible light)

### Overlays missing or cut off
- Frame size mismatch (expected 1280×720)
- Text position out of frame bounds
- Check frame dimensions in your capture code

### Video plays but overlays are scrambled
- Frame encoding mismatch (check BGR vs RGB)
- OpenCV drawing happens on wrong frame
- Verify `frame.shape` is (720, 1280, 3)

### Video plays slow/fast
- Check FPS setting (should be 30)
- Verify frame timing in capture loop
- Use `ffmpeg -i video.mp4` to inspect actual FPS

---

## Example: 10-Trial Demo

Record multiple runs back-to-back:

```bash
for trial in {1..10}; do
    echo "Trial $trial/10"
    python3 scripts/run_autonomy_with_video.py
    sleep 2  # Reset between trials
done

# Check output
ls -lh data/videos/demo_run_*.mp4 | wc -l
# Should show 10 video files
```

---

## Performance Notes

- Video recording adds ~10-20ms latency per frame (encoding overhead)
- Depth camera capture is ~33ms per frame (30 FPS)
- Total: ~50-70ms per iteration (still well within autonomy control loop timing)
- If latency is critical, reduce overlay complexity or lower frame rate to 15 FPS

---

**Videos are proof of end-to-end success.** Use them to debug, verify, and demonstrate the robot's autonomous retrieval capability.
