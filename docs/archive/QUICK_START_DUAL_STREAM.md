# Quick Start: Complete Dual-Stream Implementation

The dual-stream depth+RGB implementation is 95% complete. All source code is modified and ready. You just need to **recompile the wrapper on Jetson**.

## TL;DR - 3 Steps to Fix

### Step 1: Copy Rebuild Script to Jetson

```bash
# On Mac:
scp rebuild_wrapper_correct.sh jetson@192.168.0.174:~/porch-patrol/
```

Or if you can SSH directly, just run the rebuild script that's already there.

### Step 2: Rebuild the Wrapper on Jetson

```bash
# On Jetson:
cd ~/porch-patrol
bash rebuild_wrapper_correct.sh
```

This will:
- Auto-detect your OrbbecSDK location
- Clean old binaries
- Recompile with correct C++17 flags
- Test the output

Expected output:
```
[wrapper] Frame 0: Depth 160x120 (38400 bytes) + RGB 640x480 (921600 bytes)
[wrapper] Frame 1: Depth 160x120 (38400 bytes) + RGB 640x480 (921600 bytes)
...
```

If you see "Depth ... + RGB ...", you're done! ✅

### Step 3: Start Flask App

```bash
# On Jetson:
pkill -9 python3
export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH
cd ~/porch-patrol
python3 app.py
```

Visit: `http://192.168.0.174:5000` in browser

## Verify Everything Works

After starting the Flask app, run:

```bash
# On Jetson:
bash verify_dual_stream.sh
```

This will check:
- ✓ Binary contains new dual-stream code
- ✓ Wrapper outputs correct format
- ✓ Python has RGBFrame class
- ✓ depth_process accepts rgb_queue
- ✓ Process can start with both queues

## Files Available to Help

| File | Purpose |
|------|---------|
| `rebuild_wrapper_correct.sh` | Auto-detect SDK path, clean rebuild |
| `verify_dual_stream.sh` | Verify all components are working |
| `DUAL_STREAM_FIX.md` | Detailed troubleshooting guide |
| `DUAL_STREAM_STATUS.md` | Complete status of implementation |

## Why This Happened

The source code modifications were completed and saved, but the compiled binary on Jetson was built with an incorrect SDK path. The binary didn't get updated with the new dual-stream code.

**Root cause:** SDK installed at `$HOME/Downloads/OrbbecSDK_v1.10.35/SDK`, but previous compilation command may have used wrong path.

**Solution:** Rebuild with auto-detected correct path.

## What Each Script Does

### `rebuild_wrapper_correct.sh`
1. Finds OrbbecSDK (tries 4 common locations)
2. Deletes old binary/object files
3. Compiles with: `g++ -std=c++17 -I$SDK/include -L$SDK/lib -o depth_wrapper depth_wrapper.cpp -lOrbbecSDK -lz`
4. Sets runtime library path with `-Wl,-rpath`
5. Tests wrapper output
6. Verifies binary contains new code

Takes ~30 seconds.

### `verify_dual_stream.sh`
Comprehensive check of:
1. Binary exists and contains dual-stream code
2. Wrapper outputs correct format
3. Python dependencies available
4. Python wrapper imports successfully
5. RGBFrame dataclass is defined
6. DepthCamera has capture_rgb() method
7. depth_process accepts rgb_queue
8. Process can start

Takes ~10 seconds.

## Expected Output Comparison

**OLD (single-stream, before fix):**
```
[wrapper] Frame 0: 160x120 (38400 bytes)
```

**NEW (dual-stream, after fix):**
```
[wrapper] Frame 0: Depth 160x120 (38400 bytes) + RGB 640x480 (921600 bytes)
```

## Code Changes Summary

### C++ Wrapper (depth_wrapper.cpp)
- ✅ Line 97: Enable RGB stream
- ✅ Lines 124-127: Capture RGB frame
- ✅ Lines 147-148: Write both streams

### Python Reader (bot/depth_camera_orbbecsdk.py)
- ✅ Lines 44-50: RGBFrame class
- ✅ Lines 60-61: Separate queues
- ✅ Lines 286-292: Parse stream_type
- ✅ Lines 420-462: Route frames to correct queue
- ✅ Lines 492-505: capture_rgb() method

### Process Manager (bot/depth_process.py)
- ✅ Line 28: Accept rgb_queue parameter
- ✅ Lines 93-102: Call capture_rgb(), output to rgb_queue

### Flask App (app.py)
- ✅ Pass both queues to depth_process
- ✅ No separate rgb_camera_process

## Common Issues

**"Binary not found"**
```bash
bash rebuild_wrapper_correct.sh
```

**"Old format output"**
```bash
# Clean rebuild
rm -f depth_wrapper
bash rebuild_wrapper_correct.sh
```

**"Library not found at runtime"**
```bash
export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH
./depth_wrapper
```

**"Port already in use"**
```bash
pkill -9 python3  # Kill old Flask instances
sleep 1
python3 app.py
```

## Estimated Timeline

- Copy script: 30 seconds
- Rebuild wrapper: 30 seconds
- Verify: 10 seconds
- Start Flask: 5 seconds
- **Total: ~75 seconds** ⏱️

## Next: Full Testing

Once Flask is running:

1. **Web UI test:**
   - Visit http://192.168.0.174:5000
   - Click buttons and verify both depth and RGB streams show

2. **Log inspection:**
   ```bash
   # Watch logs in another terminal
   tail -f ~/porch-patrol/access.log
   ```

3. **Frame rate check:**
   - Should see depth and RGB frames at ~30 FPS
   - Look for log messages every 10 frames

## Success Criteria

✅ All of these should be true:

- [ ] Rebuild script runs without errors
- [ ] Wrapper outputs "Depth X x Y + RGB X x Y" format
- [ ] verify_dual_stream.sh passes all checks
- [ ] Flask starts without "Address already in use"
- [ ] Web UI loads at http://192.168.0.174:5000
- [ ] No "0x0 resolution" errors
- [ ] No EBUSY ioctl errors
- [ ] Frame numbers incrementing in logs
- [ ] Both depth and RGB frame logs appearing

## Questions?

See `DUAL_STREAM_FIX.md` for detailed troubleshooting.

---

**You're almost there!** Just rebuild and you're done. 🎯
