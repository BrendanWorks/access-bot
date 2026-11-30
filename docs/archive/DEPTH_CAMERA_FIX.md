# Depth Camera Fix - COMPLETED (May 23, 2026)

## Problem Identified
The C++ wrapper was NOT outputting the STREAM_TYPE field in the frame header, causing Python reader to misalign all subsequent fields by one uint32 (4 bytes):

**Wrapper was outputting (WRONG):**
```
[MARKER:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA][MARKER:4]
```

**Reader was incorrectly interpreting as:**
```
stream_type=160 (actually WIDTH)
width=120 (actually HEIGHT) 
height=38400 (actually SIZE)
```

## Root Cause
Jetson binary had old `write_frame()` signature missing `stream_type` parameter. Recompilation with correct source fixed it.

## Fixes Applied

### 1. Recompiled depth_wrapper.cpp
- Ensured correct `write_frame(stream_type, width, height, data, data_size)` signature
- Verified binary outputs correct frame format: `[MARKER:4][STREAM_TYPE:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA][MARKER:4]`
- Tested: Frame 0 correctly shows 160x120 with STREAM_TYPE=0 (DEPTH)

### 2. Fixed depth_camera_orbbecsdk.py
- **Line 169**: Added `SEARCH_LIMIT = 1000` constant (was hardcoded as 100000 in multiple places)
- **Lines 191, 356, 395**: Replaced hardcoded `100000` with `SEARCH_LIMIT`
- **Line 176**: Added safe reference: `process_alive = self._process.poll() is None if self._process else False`
- **Lines 106-128**: Removed RGB frame waiting (disabled anyway); now only waits for depth frames

### 3. Re-enabled multiprocessing in app.py
- Uncommented `depth_process = Process(target=depth_camera_worker, ...)`
- Updated status messages: "✓ Flask ready with live depth camera"

## Verification
Tested on Jetson Orin Nano (<jetson-ip>):
- ✅ Wrapper streams frames continuously (~30 FPS)
- ✅ Reader correctly parses frame format with STREAM_TYPE
- ✅ 300+ frames captured and queued in first 10 seconds
- ✅ Multiprocessing worker receives frames (logs show Frame 10, 20, etc. queued)
- ✅ Flask initializes successfully
- ✅ Motor controller ready on /dev/ttyACM0
- ✅ YOLO model loaded

## Frame Format (Fixed)

```
Binary frame structure (little-endian uint32):
[FRAME_MARKER:4][STREAM_TYPE:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA:SIZE][FRAME_MARKER:4]

FRAME_MARKER = 0xDEADBEEF (synchronization point)
STREAM_TYPE:
  0 = DEPTH (uint16 pixel data, 160x120 = 38400 bytes)
  1 = RGB (uint8 x 3 channels)
WIDTH/HEIGHT = Frame dimensions
SIZE = Data payload size in bytes
CRC32 = Checksum of frame data
DATA = Raw frame bytes
```

## Hardware Status

- **Astra Pro USB**: Connected and responsive
- **OrbbecSDK**: Initialized correctly
- **Depth Frames**: Streaming at 160x120, 30+ FPS, 0-700mm range
- **Frame Format**: Valid with CRC32 checksums
- **Motor Controller**: /dev/ttyACM0 active

## Remaining Issues

1. **RGB Camera**: Disabled (Astra Pro does not support simultaneous depth+color on Jetson - hardware limitation)
2. **Inference button**: Control UI integration pending
3. **Dual camera sync**: If RGB is needed, consider OAK-D or alternative depth+RGB camera

## Files Modified

- `depth_wrapper.cpp` - C++ source code (recompiled binary synced to Jetson)
- `bot/depth_camera_orbbecsdk.py` - Python frame reader (synced to Jetson)
- `app.py` - Flask initialization (synced to Jetson)

## Next Steps

1. Verify motor control is working through control UI
2. Test inference button with depth frames
3. If RGB needed: implement OAK-D or alternative camera
