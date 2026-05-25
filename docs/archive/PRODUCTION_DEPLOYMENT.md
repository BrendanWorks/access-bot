# AccessBot Production Deployment Guide

**Dual-Camera Multiprocessing Architecture**  
Optimized for Jetson Orin Nano with IMX219 RGB + Astra Pro Depth

---

## Architecture Overview

### Process Model (Multiprocessing, not Threading)

```
├── Main Flask Process (app.py)
│   ├── HTTP endpoints (/api/frame, /api/state, /api/infer)
│   ├── Inference worker thread (Claude + Molmo)
│   └── Frame polling from queues
│
├── RGB Camera Process (bot/camera_process.py)
│   ├── GStreamer pipeline (nvarguscamerasrc → appsink)
│   ├── 1280x720 @ 30 FPS
│   └── Output → multiprocessing.Queue (max 2 frames, drop old)
│
└── Depth Camera Process (bot/depth_process.py)
    ├── Astra Pro sensor (OpenNI2 or pyorbbecsdk)
    ├── 640x480 @ ~10 FPS
    └── Output → multiprocessing.Queue (max 1 frame, drop old)
```

**Why Multiprocessing?**
- Each camera process has its own Python GIL, allowing true parallelism
- USB errors in one camera don't crash the main Flask process
- Better resource isolation and fault tolerance on Jetson

---

## Pre-Flight Checklist

### 1. Jetson System Configuration

```bash
# Enter high-performance mode (required for dual capture + inference)
sudo nvpmodel -m 0
sudo jetson_clocks

# Verify you're in mode 0 (MAXN)
sudo nvpmodel -q
# Output should show: "NV Power Model: MAXN"
```

### 2. Check Hardware

**RGB Camera (IMX219):**
```bash
# List video devices
ls -la /dev/video*

# Verify with GStreamer
gst-launch-1.0 nvarguscamerasrc sensor-id=0 ! nvvidconv ! videoconvert ! autovideosink
# Should show live camera feed (close with Ctrl+C)
```

**Depth Camera (Astra Pro):**
```bash
# Check USB enumeration
lsusb | grep 2bc5  # Should show Orbbec device

# Or for OAK-D:
lsusb | grep 03e7
```

### 3. Power Considerations

- **RGB Camera:** ~500mA @ 5V (from Jetson CSI interface)
- **Depth Camera:** ~1-2A @ 5V (requires external power hub)

**Recommended Setup:**
```
USB 3.0 Hub (externally powered, ≥2A capacity)
 ├── OAK-D / Astra Pro (1.5A)
 └── Optional: USB HDD, WiFi adapter
```

---

## Installation & Testing

### Step 1: Test RGB Camera Independently

```bash
cd ~/porch-patrol
source venv/bin/activate
python3 rgb_only.py
```

**Expected Output:**
```
INFO - 🎥 RGB camera process starting...
INFO - ✓ RGB camera opened: 1280x720 @ 30 FPS
DEBUG - RGB: 100 frames captured
```

**Troubleshooting:**
- "Failed to open GStreamer pipeline" → Check `/opt/nvidia/jetson-multimedia-api/samples/` for GStreamer examples
- No frames captured → Verify USB CSI cable and camera LED is on

### Step 2: Test Depth Camera Independently

```bash
cd ~/porch-patrol
source venv/bin/activate
python3 depth_only.py
```

**Expected Output:**
```
INFO - 📡 Depth camera process starting...
INFO - ✓ Depth camera initialized: openni2
DEBUG - Depth: 50 frames captured
Frame 1: 640x480 depth, range 300-2500mm
```

**Troubleshooting:**
- "No Astra devices found" → Check udev rules: `cat /etc/udev/rules.d/50-astra.rules`
- "DeviceList has no attribute get_device_count" → Run `python3 discover_pyorbbecsdk_api.py` to check API

### Step 3: Start Full Application

```bash
cd ~/porch-patrol
source venv/bin/activate
sudo nvpmodel -m 0
sudo jetson_clocks
python3 app.py
```

**Expected Output:**
```
INFO - =====AccessBot - Production Dual-Camera Capture=====
INFO - 🔍 Validating cameras...
INFO - ✓ RGB camera validation deferred to process startup
INFO - ✓ Depth camera available (openni2)
INFO - Loading YOLO model...
INFO - ✓ YOLO model loaded
INFO - 🎥 Starting RGB camera process...
INFO - 📡 Starting depth camera process...
INFO - ✓ Both camera processes running
INFO - 🚀 AccessBot UI running on http://0.0.0.0:5000
```

**Access the UI:** Open `http://<jetson-ip>:5000` in your browser

---

## System Behavior

### Frame Polling

- **RGB frames:** Captured @ 30 FPS, queue size = 2 (drops oldest if main process can't keep up)
- **Depth frames:** Captured @ ~10 FPS, queue size = 1 (drops oldest)
- **Flask endpoints:** Poll queues non-blocking (~2ms overhead)
- **Web UI:** Updates @ 10 FPS for RGB, real-time for inference results

### Error Handling

**If RGB camera process crashes:**
- Flask app continues running (graceful degradation)
- Video feed becomes unavailable (UI shows "No frame available")
- Inference still works with last cached frame
- Process auto-restarts on Flask restart

**If depth camera process crashes:**
- Flask app continues running
- Depth measurements unavailable (inference shows `distance_mm: null`)
- RGB detection still works
- Process continues with mock depth data if applicable

**If inference process hangs:**
- Flask endpoints respond immediately (they poll queues, not block)
- Camera frames keep flowing
- User can retry "Locate Object" button

---

## Performance Metrics

| Component | Performance | CPU | Memory |
|-----------|-------------|-----|--------|
| RGB capture (30 FPS) | Real-time | 15-20% | 150 MB |
| Depth capture (~10 FPS) | Real-time | 10-15% | 120 MB |
| YOLO detection (30 FPS) | 10-15ms | 5-10% | 200 MB |
| Flask server | <5ms response | <5% | 100 MB |
| Claude inference | ~13.5s (blocking) | 80%+ | 1 GB+ |
| **Total at rest** | — | 30-40% | 600-800 MB |

---

## Production Systemd Service

**Create `/etc/systemd/system/accessbot.service`:**

```ini
[Unit]
Description=AccessBot Dual-Camera Object Detection
After=network.target
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
Type=simple
User=jetson
WorkingDirectory=/home/jetson/porch-patrol
Environment="PATH=/home/jetson/porch-patrol/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

# High-performance Jetson mode
ExecStartPre=/usr/bin/sudo /usr/bin/nvpmodel -m 0
ExecStartPre=/usr/bin/sudo /usr/bin/jetson_clocks

# Start Flask app
ExecStart=/home/jetson/porch-patrol/venv/bin/python3 /home/jetson/porch-patrol/app.py

Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

**Enable and start:**
```bash
sudo cp /path/to/accessbot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable accessbot
sudo systemctl start accessbot

# Monitor logs
journalctl -u accessbot -f
```

---

## Troubleshooting

### "Both camera processes running" but no frames in UI

1. Check process status:
```bash
ps aux | grep -E "camera_process|depth_process|app.py"
```

2. Check logs:
```bash
# If running manually:
# Look for errors in console output

# If running via systemd:
sudo journalctl -u accessbot -n 100
```

3. Verify queues are populated:
```bash
# Add temporary debug logging in poll_camera_queues():
logger.debug(f"RGB queue size: {camera_rgb_queue.qsize()}")
logger.debug(f"Depth queue size: {depth_frame_queue.qsize()}")
```

### GStreamer pipeline not found

```bash
# Check installed plugins
gst-inspect-1.0 | grep nvargus

# Install if missing
sudo apt-get install gstreamer1.0-plugins-nvarguscamerasrc

# Verify with test:
gst-launch-1.0 -v nvarguscamerasrc sensor-id=0 ! nvvidconv ! videoconvert ! fakesink
```

### Depth camera "RuntimeError: pyorbbecsdk capture failed"

```bash
# Run discovery to check which enumeration pattern works
python3 discover_pyorbbecsdk_api.py

# If iteration works but indexing doesn't (or vice versa),
# bot/depth_camera.py already handles all three patterns (lines 142-165)
```

### Memory usage grows over time

- **RGB frames:** Each frame is ~500 KB; queue size 2 = ~1 MB overhead
- **Depth frames:** Each ~1 MB; queue size 1 = ~1 MB overhead
- **Check for frame leaks:** Verify poll_camera_queues() is being called

---

## Development Testing

### Run tests without hardware

```bash
# Mock mode (fake depth, skip RGB if no GStreamer)
export PORCH_MOCK=1
python3 app.py

# Test only RGB
python3 rgb_only.py

# Test only depth
python3 depth_only.py

# Test inference client
python3 -m bot.test_inference path/to/image.jpg
```

### Profile performance

```bash
# Monitor CPU/memory during capture
watch -n 1 'ps aux | grep -E "camera_process|depth_process"'

# Check process wait time (I/O bound?)
ps -eo pid,comm,wchan | grep camera_process
```

---

## Next Steps

1. **Deploy to production:** Use systemd service above
2. **Monitor remotely:** Add metrics export (Prometheus) or syslog forwarding
3. **Scale to multiple devices:** Each Jetson runs independently
4. **Integrate with robot:** Add motor control endpoints that poll depth queue

---

## References

- [Jetson Performance Tuning](https://docs.nvidia.com/jetson/l4t/index.html)
- [GStreamer IMX219](https://docs.nvidia.com/jetson/archives/r34.1/DeveloperGuide/text/SD/CameraDevelopment/JetsonXavierNXCameraDevelopmentGuide.html)
- [pyorbbecsdk](https://github.com/orbbec/pyorbbecsdk)
- [OpenNI2 Astra Pro](https://astra.orbbec.com/)
