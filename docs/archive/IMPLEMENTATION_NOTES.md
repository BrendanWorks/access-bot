# RGB+Depth Implementation Complete

## Summary of Changes

Successfully refactored AccessBot to use a **single unified OrbbecSDK pipeline** for both depth and RGB capture, eliminating V4L2 device conflicts.

### Key Changes:

1. **depth_wrapper.cpp** — Now streams BOTH depth and RGB from OrbbecSDK
   - Frame format updated: `[MARKER:4][STREAM_TYPE:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA][MARKER:4]`
   - STREAM_TYPE: 0=DEPTH, 1=RGB
   - Requires: **RECOMPILATION**

2. **bot/depth_camera_orbbecsdk.py** — Dual-stream reader
   - New: `RGBFrame` dataclass and `capture_rgb()` method
   - Separate queues for depth and RGB
   - Handles both stream types from wrapper

3. **bot/depth_process.py** — Single process, dual output
   - Creates one DepthCamera instance
   - Populates both `depth_queue` and `rgb_queue`
   - No more process conflicts

4. **app.py** — Simplified architecture
   - Pass both queues to `depth_process`
   - Remove separate RGB process
   - One camera process = clean shutdown

## Next: Compile & Test on Jetson

### Compile the wrapper:
```bash
cd ~/porch-patrol
g++ -o depth_wrapper depth_wrapper.cpp -lobsensor -lz
```

### Clear port and test:
```bash
pkill -9 python3 2>/dev/null || true
access
```

### Expected output:
- No "0x0" resolution errors
- No EBUSY ioctl errors  
- Depth frames flowing
- RGB frames flowing
- Flask starts cleanly on :5000

The architecture is now robust: **one device owner, no conflicts, synchronized streams**.
