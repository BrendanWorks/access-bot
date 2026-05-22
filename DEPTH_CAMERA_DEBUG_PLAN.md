# Depth Camera Debugging Plan (May 22, 2026)

**Status:** Ready for Jetson hardware testing  
**Hardware:** Astra Pro depth sensor (Orbbec, USB)  
**Platform:** Jetson Orin Nano  
**Integration:** Multi-backend (OrbbecSDK C++, pyorbbecsdk, OpenNI2) with fallback to mock

---

## What's Already Fixed

✅ **Mock mode test** - Working with 10+ frames  
✅ **Depth frame structure** - Robust serialization with CRC32 checksums  
✅ **pyorbbecsdk API compatibility** - Three fallback patterns for device enumeration  
✅ **Flask integration** - Web UI ready to display depth measurements  
✅ **Multiprocessing** - Isolated depth_process.py with exponential backoff retry  

---

## Debugging Sequence (On Jetson)

### Phase 1: Hardware Detection
**Location:** `/home/ubuntu/porch-patrol/` (or wherever deployed on Jetson)

```bash
# Step 1: Check USB connection
lsusb | grep 2bc5
# Expected: Bus XXX Device YYY: ID 2bc5:0403 Orbbec Astra Pro

# Step 2: Check device file
ls -la /dev/video* | head -10
# Expected: /dev/videoX entries for depth camera

# Step 3: Verify udev rules (should allow non-root access)
cat /etc/udev/rules.d/50-astra.rules | grep 2bc5
# Expected: SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5"

# Step 4: Test Python import
python3 -c "import pyorbbecsdk; print('✓ pyorbbecsdk installed')" 2>&1 | grep "✓" || echo "❌ pyorbbecsdk missing"
```

**Exit Condition:** All 4 checks pass. If any fail, resolve before moving to Phase 2.

---

### Phase 2: Mock Mode Baseline
**Test:** Verify infrastructure works without hardware

```bash
cd /home/ubuntu/porch-patrol
source venv/bin/activate

# Run mock mode test
python3 -m bot.test_depth_camera --mock -v > /tmp/depth_mock.log 2>&1

# Verify output
grep "✅ Depth camera test successful" /tmp/depth_mock.log && echo "✓ Mock mode works" || cat /tmp/depth_mock.log
```

**Expected Output:**
- 10 frames captured (480x640 resolution)
- Depth range: 500-2000mm
- FPS: 1000+ (fast mock generation)

**Exit Condition:** Mock test passes with all metrics shown.

---

### Phase 3: Real Hardware - Initialization
**Test:** Can we detect and initialize the Astra Pro?

```bash
cd /home/ubuntu/porch-patrol
source venv/bin/activate

# Run verbose real hardware test (no --mock flag)
python3 -m bot.test_depth_camera -v > /tmp/depth_real.log 2>&1 &
PID=$!

# Let it run for 10 seconds
sleep 10
kill $PID 2>/dev/null || true

# Check results
cat /tmp/depth_real.log
```

**Success Indicators:**
- "✓ Depth camera initialized" message
- Backend type shown (should be: orbbecsdk_c, pyorbbecsdk, or openni2)
- At least 1 frame captured before timeout

**Failure Cases:**
| Error | Solution |
|-------|----------|
| "No Astra devices found" | Check udev rules, USB cable, `lsusb` |
| "OrbbecSDK C API failed" | depth_wrapper binary needs compilation with `./build_depth_wrapper.sh` |
| "pyorbbecsdk init failed" | Install: `pip install pyorbbecsdk` |
| "OpenNI2 init failed" | Install: `sudo apt-get install libopenni2-0 libopenni2-dev` |

---

### Phase 4: Real Hardware - Streaming
**Test:** Sustained frame capture and data validation

```bash
cd /home/ubuntu/porch-patrol
source venv/bin/activate

# Test 50 frames (fast check)
python3 -m bot.test_depth_camera -n 50 -v > /tmp/depth_stream.log 2>&1

# Check for anomalies
tail -100 /tmp/depth_stream.log
```

**Validation Checklist:**
- [ ] All 50 frames captured successfully
- [ ] Depth range is realistic (300-3000mm for a typical room)
- [ ] No "Data read failed" errors
- [ ] FPS is consistent (no sudden drops)
- [ ] Center distance changes with object movement

**Common Issues:**
- **Frame drops after N frames:** Check depth_wrapper process (memory leak). Restart with `pkill -f depth_wrapper`.
- **All zeros in depth map:** Camera not pointed at anything. Ensure good lighting and reflective surface.
- **FPS drops over time:** Possible USB bandwidth saturation. Check other USB devices.

---

### Phase 5: Web UI Integration
**Test:** Flask app displays real depth measurements

```bash
cd /home/ubuntu/porch-patrol
source venv/bin/activate

# Start Flask (it imports depth_camera internally)
python3 app.py

# In another terminal:
curl http://localhost:5000/api/status | jq .depth_available
# Expected: true

# Visit web UI at http://<jetson-ip>:5000
# Click "Locate Object" and verify:
#   - Distance shown in mm (not always 900mm mock value)
#   - Changes when you move objects closer/farther
#   - Bounding box updates with real depth
```

**Expected Web UI Behavior:**
```
Distance: 1234 mm (1.23 m)
3D Position: X=120, Y=45, Z=1234 mm
Confidence: 0.85
```

**Exit Condition:** Web UI shows changing distance values that match real object positions.

---

## Debugging Tools

### 1. **Direct Frame Capture**
```bash
# Python REPL
python3 << 'EOF'
from bot.depth_camera import DepthCamera
import numpy as np

cam = DepthCamera()
frame = cam.capture_depth()
print(f"Shape: {frame.depth_map.shape}")
print(f"Range: {frame.depth_map.min()}-{frame.depth_map.max()} mm")
print(f"Center: {frame.depth_map[240, 320]} mm")
cam.close()
EOF
```

### 2. **Real-Time Monitoring**
```bash
# Watch frame updates in real-time
watch -n 0.2 'python3 << "EOF"
from bot.depth_camera import DepthCamera
cam = DepthCamera()
f = cam.capture_depth()
print(f"Frames: {cam._frame_count}, Center: {f.depth_map[240,320]} mm")
cam.close()
EOF'
```

### 3. **USB Diagnostics**
```bash
# Monitor USB traffic
dmesg | grep -i "astra\|orbbec\|usb" | tail -20

# Check USB bandwidth
lsusb -v -s 001:007 | grep "wMaxPacketSize"

# Monitor depth_wrapper process
ps aux | grep depth_wrapper
```

### 4. **Frame Serialization Validation**
```bash
# If using depth_wrapper, verify frame format
python3 << 'EOF'
import struct

# Read raw frame header from wrapper stdout
header = read(24)  # First 24 bytes
marker_start, width, height, size, crc32 = struct.unpack('<5I', header)

print(f"Start marker: 0x{marker_start:08x} (expect 0xDEADBEEF)")
print(f"Dimensions: {width}x{height}")
print(f"Size: {size} bytes (expect {width*height*2})")
print(f"CRC32: 0x{crc32:08x}")
EOF
```

---

## Acceptance Criteria

✅ **All phases complete**
- Phase 1: USB detection works
- Phase 2: Mock mode test passes
- Phase 3: Real hardware initialization
- Phase 4: 50 frames captured without errors
- Phase 5: Web UI shows changing depth values

✅ **Performance targets**
- Capture latency: <50ms per frame
- FPS: 20+ sustained
- Frame drops: 0/1000+ frames
- Valid pixels: >80% of frame

✅ **No critical errors**
- No USB disconnections during 1min test
- No memory leaks (process memory stable)
- No desynchronization (frame headers valid)

---

## Rollback Plan (If Hardware Fails)

If real hardware doesn't work after full debugging:

1. **Keep mock mode working** (for sim/demo)
   ```bash
   export PORCH_MOCK=1  # Falls back to synthetic depth
   ```

2. **Fall back to vision-only pipeline** (no depth)
   - Molmo-7B-D can still classify objects
   - Loses precise distance measurement
   - Grasp planning uses vision bounding box instead

3. **Alternative depth sensor** (OAK-D)
   - Already supported in depth_camera.py
   - Easier USB integration (no custom C++ wrapper needed)
   - Command: `pip install depthai`

---

## Files Involved

| File | Purpose | Status |
|------|---------|--------|
| `bot/depth_camera.py` | Main Python API (3 backends) | ✅ Working |
| `bot/depth_camera_orbbecsdk.py` | C++ wrapper subprocess | ⏳ Needs Jetson compile |
| `depth_wrapper.cpp` | C++ source for Astra SDK | ✅ Ready |
| `build_depth_wrapper.sh` | Compile script for Jetson | ✅ Ready |
| `bot/test_depth_camera.py` | Full integration test | ✅ Fixed (mock mode) |
| `bot/depth_process.py` | Multiprocessing integration | ✅ Working |
| `app.py` | Flask web UI | ✅ Ready for depth data |

---

## Next Steps (On Jetson, May 22+)

1. **SSH to Jetson**
   ```bash
   ssh ubuntu@<jetson-ip>
   cd ~/porch-patrol && source venv/bin/activate
   ```

2. **Run Phase 1-5 in order**
   - Note any errors in `/tmp/depth_*.log`
   - Keep error logs for diagnosis

3. **Report findings**
   - Which phase succeeded/failed
   - Exact error messages (especially from Phase 3)
   - USB device details (from `lsusb -v`)

4. **Iterate**
   - Resolve issues with appropriate backend
   - Re-run failed phase
   - Move to next phase when current passes

---

## Contact / Debug Support

If hardware test hits issues:
1. Save all logs: `tar czf depth_debug_$(date +%s).tar.gz /tmp/depth_*.log`
2. Include output from Phase 1 (hardware detection)
3. Include output from first failure point
4. Include: `python3 -c "import platform; print(platform.platform())"`

