# Dual-Stream Implementation Status

## What's Implemented ✅

All code modifications for dual-stream depth+RGB are **complete and verified on disk**:

### 1. C++ Wrapper (depth_wrapper.cpp) ✅
- **Status:** Source code modified, ready for compilation
- **Location:** `/Users/brendanworks/porch-patrol/depth_wrapper.cpp`
- **Changes:**
  - Line 97: `config->enableVideoStream(OB_STREAM_COLOR);` enables RGB stream
  - Lines 124-127: Captures `colorFrame` from OrbbecSDK
  - Lines 141-143: Logs both depth and RGB frame sizes
  - Lines 147-148: Writes both streams with proper `STREAM_TYPE` identifiers
  - Frame format: `[MARKER:4][STREAM_TYPE:4][W:4][H:4][SIZE:4][CRC32:4][DATA][MARKER:4]`
  - STREAM_TYPE: 0=DEPTH, 1=RGB

### 2. Python Reader (bot/depth_camera_orbbecsdk.py) ✅
- **Status:** Ready to read dual-stream format from wrapper
- **Location:** `/Users/brendanworks/porch-patrol/bot/depth_camera_orbbecsdk.py`
- **Changes:**
  - Lines 44-50: `RGBFrame` dataclass defined
  - Lines 60-61: Separate queues for depth and RGB
  - Lines 207-208: Reads 20-byte header (includes stream_type field)
  - Lines 262, 286-292: Parses stream_type and routes to appropriate queue
  - Lines 420-462: Converts both stream types to numpy arrays
  - Lines 492-505: `capture_rgb()` method to read RGB frames

### 3. Depth Process Manager (bot/depth_process.py) ✅
- **Status:** Ready to manage both streams
- **Location:** `/Users/brendanworks/porch-patrol/bot/depth_process.py`
- **Changes:**
  - Lines 28: `depth_camera_worker(depth_queue, rgb_queue)` signature accepts both
  - Lines 93-102: Calls `capture_rgb()` and outputs to `rgb_queue`
  - Single DepthCamera instance feeds both queues

### 4. Flask App (app.py) ✅
- **Status:** Passes both queues to depth process
- **Changes:**
  - Passes `depth_frame_queue` and `camera_rgb_queue` to `depth_camera_worker`
  - Removed separate `rgb_camera_process`

## What's Missing ❌

**Only one thing:** The C++ wrapper binary on Jetson needs to be **recompiled from the modified source**.

**Current situation:**
- Source code: ✅ Correct modifications saved locally
- Compiled binary on Jetson: ❌ Still outputs old single-stream format
- Python code: ✅ Ready to read dual-stream format

## Why the Binary Isn't Updated

The previous compilation command likely used the wrong SDK path or didn't properly clean old object files. The binary was compiled but doesn't contain the new code.

**Evidence:**
- Running `./depth_wrapper` outputs: `[wrapper] Frame 0: 160x120 (38400 bytes)` (OLD FORMAT, depth only)
- Expected: `[wrapper] Frame 0: Depth 160x120 (38400 bytes) + RGB 640x480 (921600 bytes)` (NEW FORMAT, dual-stream)

## Solution

Run this **on Jetson** to rebuild with correct paths:

```bash
cd ~/porch-patrol
bash rebuild_wrapper_correct.sh
```

This script:
1. Auto-detects OrbbecSDK location (tries common paths)
2. Cleans old binary/object files
3. Compiles with correct flags: `-std=c++17 -lOrbbecSDK -lz`
4. Sets runtime library path with `-Wl,-rpath`
5. Verifies binary contains new code markers
6. Tests output format

**If rebuild script is not yet on Jetson:** Copy from Mac to Jetson:
```bash
# On Mac:
scp /Users/brendanworks/porch-patrol/rebuild_wrapper_correct.sh jetson@192.168.0.174:~/porch-patrol/

# Or manually create it on Jetson with the content from:
# https://github.com/your-repo/porch-patrol/blob/main/rebuild_wrapper_correct.sh
```

## Expected Output After Rebuild

```bash
$ export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH
$ ./depth_wrapper
[wrapper] Starting robust depth wrapper...
[wrapper] Frame format: [MARKER:4][STREAM_TYPE:4][W:4][H:4][SIZE:4][CRC32:4][DATA:SIZE][MARKER:4]
[wrapper] Creating pipeline...
[wrapper] Configuring streams...
[wrapper] Depth and RGB streams enabled
[wrapper] Starting pipeline...
[wrapper] Frame 0: Depth 160x120 (38400 bytes) + RGB 640x480 (921600 bytes)
[wrapper] Frame 1: Depth 160x120 (38400 bytes) + RGB 640x480 (921600 bytes)
...
```

## Then Test the Full Pipeline

Once wrapper outputs dual-stream format:

```bash
# 1. Kill old processes
pkill -9 python3

# 2. Set library path
export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH

# 3. Start Flask
cd ~/porch-patrol
python3 app.py
```

Should see:
- ✅ No "0x0 resolution" errors
- ✅ No EBUSY ioctl errors
- ✅ Depth frames captured
- ✅ RGB frames captured
- ✅ Flask starts on port 5000

## File Checklist

| File | Status | Notes |
|------|--------|-------|
| `depth_wrapper.cpp` | ✅ Ready | Source modified, needs recompilation |
| `bot/depth_camera_orbbecsdk.py` | ✅ Ready | Has RGBFrame, capture_rgb(), stream_type parsing |
| `bot/depth_process.py` | ✅ Ready | Accepts rgb_queue, calls capture_rgb() |
| `app.py` | ✅ Ready | Passes both queues, removed separate rgb process |
| `rebuild_wrapper_correct.sh` | ✅ Ready | Auto-detects SDK path, cleans, recompiles |
| `DUAL_STREAM_FIX.md` | ✅ Ready | Detailed troubleshooting guide |
| `depth_wrapper` (binary) | ❌ Outdated | Needs recompilation on Jetson |

## Next Actions

1. **Copy rebuild script to Jetson** (if not already there)
2. **Run rebuild script on Jetson:** `bash rebuild_wrapper_correct.sh`
3. **Verify output format is dual-stream** (both "Depth" and "RGB" in log)
4. **Test Python reader** (see DUAL_STREAM_FIX.md)
5. **Start Flask app** and test web UI

**Estimated time to complete:** 5-10 minutes (compilation + testing)

## Deployment Checklist

- [ ] Binary recompiled with correct SDK path
- [ ] Binary outputs dual-stream format (both depth and RGB)
- [ ] Python can parse both stream types
- [ ] Flask app starts without errors
- [ ] Web UI shows both depth and RGB streams
- [ ] No device conflicts (no EBUSY errors)

Good luck! 🚀
