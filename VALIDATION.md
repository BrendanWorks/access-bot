# AccessBot Pipeline Validation Guide

**Purpose:** Verify that the complete inference pipeline works end-to-end with real hardware and real API calls.

**Status:** Ready for testing  
**Last Updated:** May 14, 2026

---

## What's Been Completed

✅ **Depth Camera Integration**
- OrbbecSDK C++ subprocess wrapper (`depth_wrapper`) successfully captures real depth frames
- Binary frame protocol working: [width:4][height:4][depth_data:uint16]
- Tested with 30 consecutive frames at 160x120 resolution
- Python reader thread handles chunked binary reading (64KB chunks) without MemoryError

✅ **Inference Client Extraction**
- Two-stage pipeline extracted from `ui/server.py` → `bot/inference_client.py`
- Stage 1: Claude Opus 4.1 vision (object classification, 2-3s)
- Stage 2: Molmo2-ER grasp planning (10-11s)
- Now makes **real API calls** to Modal endpoint (mock mode removed)

✅ **Configuration & Secrets Management**
- `.env.example` provides template for API keys
- `bot/config.py` loads from environment variables
- `bot/test_inference.py` validates pipeline without hardware

✅ **Deployment Documentation**
- `DEPLOYMENT.md` provides complete Jetson setup guide
- Covers SCP transfer, venv setup, systemd integration, troubleshooting

✅ **Hardware Process Architecture**
- `app.py` spawns separate processes for RGB + depth capture
- Multiprocessing queues prevent device contention
- 0.5s stagger between RGB and depth startup
- Graceful exponential backoff retry (2^n seconds) for depth init

---

## What Needs Verification (Next Steps)

### Phase 1: Local Testing (Your Laptop)

#### 1.1 Verify Inference Client Works

```bash
cd ~/porch-patrol
source venv/bin/activate

# Copy .env template
cp .env.example .env

# Edit with real keys
nano .env
# Required:
#   ANTHROPIC_API_KEY=sk-ant-...
#   DROPPED_OBJECT_ENDPOINT=https://...modal.run

# Test inference with a test image
python3 -m bot.test_inference data/test_images/Mug.jpg

# Expected output:
# 📊 Results:
#    Object Type:   mug
#    Confidence:    0.80
#    Grasp Point:   ...
#    ✅ Inference pipeline test successful!
```

**What to verify:**
- [ ] Stage 1 (Claude) completes in ~2-3 seconds
- [ ] Stage 2 (Molmo2-ER) completes in ~10-11 seconds  
- [ ] Object type matches what you see in image
- [ ] Confidence score is reasonable (0.5-1.0)
- [ ] Grasp point makes sense for that object

**If this fails:** Check DEPLOYMENT.md Troubleshooting section

---

#### 1.2 Test with Mock Hardware

```bash
# Test without requiring real API keys
PORCH_MOCK=1 python3 -m bot.test_inference data/test_images/RX_Bottle.jpg

# Expected output:
# Object Type:   water bottle (or similar)
# Confidence:    0.85
# Reasoning:     Mock grasp strategy...
```

**What to verify:**
- [ ] Works without internet
- [ ] Returns reasonable mock results
- [ ] Useful for CI/CD or offline testing

---

### Phase 2: Jetson Hardware Testing

#### 2.1 Initial Setup

```bash
# On your laptop:
cd ~/porch-patrol
scp -r bot/ requirements.txt .env.example DEPLOYMENT.md .gitignore \
    jetson@192.168.1.100:/home/jetson/porch-patrol/

# Then SSH to Jetson:
ssh jetson@192.168.1.100
cd ~/porch-patrol

# Create venv
python3 -m venv --system-site-packages venv
source venv/bin/activate
pip install -r requirements.txt

# Copy .env
cp .env.example .env
nano .env  # Fill in keys
```

#### 2.2 Test Inference on Jetson

```bash
source venv/bin/activate
export $(cat .env | xargs)

# Test with mock (no hardware needed)
python3 -m bot.test_inference --mock data/test_images/Mug.jpg

# Test with real APIs (requires internet)
python3 -m bot.test_inference data/test_images/RX_Bottle.jpg
```

**What to verify:**
- [ ] Inference completes successfully
- [ ] Modal endpoint is reachable (check with `curl` if it fails)
- [ ] Latency is acceptable (~13-15 seconds total)

---

#### 2.3 Test Depth Camera Standalone

```bash
# Verify depth wrapper binary exists
ls -lh ~/porch-patrol/depth_wrapper

# Test depth capture in isolation
python3 -m bot.depth_process

# Or run the test directly:
python3 << 'EOF'
import sys
sys.path.insert(0, '/home/jetson/porch-patrol')
from bot.depth_process import test_depth_camera
test_depth_camera()
EOF
```

**Expected output:**
```
Frame 1: 640x480 depth, range 100-2500mm
Frame 2: 640x480 depth, range 100-2500mm
...
```

**If depth camera doesn't work:**
- Check if Astra Pro is connected: `lsusb | grep Orbbec`
- Verify depth_wrapper binary: `./depth_wrapper` should output binary frames
- Check USB permissions: `sudo usermod -aG plugdev jetson`

---

#### 2.4 Test Full Bot Loop (Phase A)

```bash
# Test the main inference loop
source venv/bin/activate
export $(cat .env | xargs)
python3 -m bot.main

# Expected output:
# Logging to data/logs/run-20260514-hhmmss.jsonl
# Camera: ✓ Real (or ⚠️ Mock)
# Listening on port 5000
# [timestamp] NORMAL (confidence) [latency]ms → [action]
```

**Press Ctrl+C to stop**

**What to verify:**
- [ ] Bot starts without errors
- [ ] RGB camera frames are captured
- [ ] Depth frames are available (or mock fallback)
- [ ] Inference executes in 13-15s per frame
- [ ] JSONL logs are written to data/logs/

---

#### 2.5 Test Web UI (Flask/app.py)

```bash
# In one terminal:
source venv/bin/activate
export $(cat .env | xargs)
python3 app.py

# In another terminal (on same Jetson or via IP):
curl http://localhost:5000/
# Should return HTML page

# Or open browser:
# http://jetson-ip:5000/
```

**What to verify on web page:**
- [ ] Live RGB video feed displays
- [ ] "Classify" button works
- [ ] Inference results show object type + confidence
- [ ] Depth data appears in overlay (if depth camera working)

---

### Phase 3: Integration Testing

#### 3.1 End-to-End with Real Object

```bash
# Place a real dropped object on the floor in front of Jetson
# Open web UI: http://jetson-ip:5000/
# Click "Capture and Classify"

# Verify in UI:
# - Object type is correctly identified
# - Confidence score is high (>0.70)
# - Grasp point makes sense
# - Depth measurement is reasonable (if camera working)
```

**Test a variety of objects:**
- [ ] Keys
- [ ] Phone
- [ ] Pen
- [ ] Bottle
- [ ] Remote control
- [ ] Mug

**Document results** with screenshots or notes

---

#### 3.2 Performance Benchmarking

Measure latency across the pipeline:

```bash
# Check app.py logs or web UI for "latency_ms" field
tail -20 data/logs/run-*.jsonl | python3 -m json.tool

# Expected breakdown:
# Stage 1 (Claude vision): 2-3 seconds
# Stage 2 (Molmo2-ER):     10-11 seconds
# Network overhead:        0.5-1 second
# Total:                   12-15 seconds
```

---

#### 3.3 Depth Camera Accuracy

Compare depth measurements with manual measurement:

```bash
# Place object at known distance (e.g., 0.5m = 500mm)
# Run inference
# Check depth_map.min() and depth_map.max() in bot logs

# Expected accuracy: ±50mm for depth < 1m
```

---

### Phase 4: Stress Testing

#### 4.1 Memory Usage

```bash
# Monitor while bot runs
watch -n 1 free -h

# Expected: Stable ~200-300MB during capture
# If increasing: Possible memory leak in frame queue
```

#### 4.2 USB Stability

```bash
# Monitor USB device
lsusb | grep Orbbec

# After 1 hour of continuous capture:
# Device should still be present
# No disconnects/reconnects in dmesg
```

#### 4.3 Concurrent Requests

```bash
# If running Flask UI, test with multiple clients:
for i in {1..5}; do
  curl http://localhost:5000/capture &
done
wait
```

---

## Troubleshooting

### Inference Returns Confidence 0.0

**Cause:** Mock grasp response (shouldn't happen now, but check)  
**Fix:** Verify inference_client.py doesn't have `USE_MOCK_GRASP = True`

### "Modal endpoint timeout"

**Cause:** Network issue or endpoint URL wrong  
**Fix:**
```bash
# Verify URL
cat .env | grep ENDPOINT

# Test connectivity
curl -v https://your-endpoint-url.modal.run

# Redeploy if needed
modal deploy modal_app/inference.py
```

### Depth Camera Shows 0x0 Resolution

**Cause:** Device contention with RGB camera  
**Fix:** Already handled in app.py with 0.5s stagger. Verify in depth_process.py logs.

### "ANTHROPIC_API_KEY not set"

**Cause:** Environment not loaded  
**Fix:**
```bash
export $(cat .env | xargs)
echo $ANTHROPIC_API_KEY  # Should print sk-ant-...
```

---

## Checklist for Production Readiness

Before shipping to field:

- [ ] All unit tests pass
- [ ] Inference works with 10+ varied objects
- [ ] Depth camera accuracy validated (±50mm)
- [ ] Memory usage stable (<500MB)
- [ ] USB connection stable (1+ hour runtime)
- [ ] Graceful shutdown (Ctrl+C) works
- [ ] Systemd auto-start configured and tested
- [ ] Logs are being written and are parseable
- [ ] Error recovery works (camera disconnect → reinit)
- [ ] Web UI responsive on mobile

---

## Next Steps After Validation

1. **Collect training data:** 30+ real objects with depth measurements
2. **Fine-tune grasp planning:** Use collected data to improve Molmo2-ER prompts
3. **Hardware integration:** Connect motors + gripper for Phase B
4. **Demo preparation:** Set up for May 23-26 hardware build, June 4 demo

---

## Support & Documentation

- **Depth camera:** Read `DEPTH_CAMERA_SETUP.md` for hardware details
- **Deployment:** See `DEPLOYMENT.md` for Jetson setup
- **Inference:** See `bot/inference_client.py` docstrings
- **Logs:** Parse JSONL with `python3 -m json.tool`

---

**Generated:** 2026-05-14  
**Version:** 1.0.0  
**Author:** Claude
