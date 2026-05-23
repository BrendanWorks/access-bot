# Depth-Only Wrapper Fix

## Problem Summary

The dual-stream wrapper (depth + RGB) was crashing on this Astra Pro + Jetson Nano combo because:
1. `colorFrame = frameset->colorFrame()` was returning `nullptr` 
2. The `continue` statement would skip writing frames
3. This caused the binary stream to misalign
4. Python reader would interpret the frame marker (0xDEADBEEF) as the width field
5. Result: "Invalid dimensions: 3735928559x0" (where 3735928559 = 0xDEADBEEF in decimal)

## Solution: Depth-Only Wrapper

Removed RGB stream configuration. Wrapper now:
- Enables ONLY `OB_STREAM_DEPTH`
- Writes only depth frames
- No more skipped frames = no more desync

## Deployment Steps

### Step 1: Copy Files to Jetson

```bash
# On Mac:
scp /Users/brendanworks/porch-patrol/depth_wrapper.cpp jetson@10.0.0.193:~/porch-patrol/
scp /Users/brendanworks/porch-patrol/rebuild_depth_only.sh jetson@10.0.0.193:~/porch-patrol/
scp /Users/brendanworks/porch-patrol/test_depth_only_fix.py jetson@10.0.0.193:~/porch-patrol/
```

Or if files are already on Jetson with the new Python reader code, just need to update wrapper source.

### Step 2: Rebuild Wrapper on Jetson

```bash
# On Jetson:
cd ~/porch-patrol
chmod +x rebuild_depth_only.sh
./rebuild_depth_only.sh
```

Expected output:
```
[wrapper] Frame 0: Depth 160x120 (38400 bytes)
[wrapper] Frame 1: Depth 160x120 (38400 bytes)
...
```

If you see "Depth 160x120" (without RGB), the fix worked! ✅

### Step 3: Test the Fix

```bash
# On Jetson:
python3 test_depth_only_fix.py
```

This will:
- ✓ Verify wrapper outputs correct binary format
- ✓ Parse 5 frames without desync
- ✓ Test DepthCamera class with new reader

Expected results:
```
✅ PASS: Wrapper binary format
✅ PASS: Python reader sync
✅ PASS: DepthCamera class
```

### Step 4: Start Flask App

```bash
# On Jetson:
pkill -9 python3  # Kill any old instances
export LD_LIBRARY_PATH=$HOME/OrbbecSDK/lib/arm64:$LD_LIBRARY_PATH
cd ~/porch-patrol
python3 app.py
```

### Step 5: Verify in Browser

Visit: `http://10.0.0.193:5000`

You should see:
- Depth stream working
- No "0x0 resolution" errors
- No "Invalid dimensions" errors in logs
- Frames incrementing smoothly

## What Changed

### C++ Wrapper (depth_wrapper.cpp)
- **Removed:** `config->enableVideoStream(OB_STREAM_COLOR);`
- **Simplified:** Main loop only reads `depthFrame`, never tries to read `colorFrame`
- **Result:** Always writes exactly one frame per capture iteration

### Python Reader (bot/depth_camera_orbbecsdk.py)
- **Added:** Critical check for desync marker detection
  - If `stream_type == 0xDEADBEEF`, we know we've read the next frame's marker as part of the header
  - Automatically resyncs
- **Enhanced:** Dimension validation with stream_type logging for debugging

## Key Insight

The magic number `3735928599 == 0xDEADBEEF` was the smoking gun:
- It proved the reader was reading the frame marker as the width field
- This happens when the wrapper skips a frame due to `colorFrame()` failing
- Removing the color stream entirely prevents any skip logic
- No skips = no desync = clean binary stream

## Rollback (if needed)

If this still doesn't work:
```bash
# Check what's actually happening:
./depth_wrapper 2>&1 | xxd -l 200 | head -20

# The first line should show: efbe adde (0xDEADBEEF) as the marker
```

## Next Steps

Once depth-only is stable:
- Flask app should work cleanly
- No V4L2 device conflicts (we're not trying to open two streams)
- If RGB is needed later, will require a separate V4L2 camera or careful OrbbecSDK D2C (Depth-to-Color) configuration

## Questions?

If you see different output, save the first 100 bytes and check:
```bash
./depth_wrapper 2>&1 | xxd | head -20
```

The hex should show:
```
00000000: efbe adde 0000 0000 a000 0000 7800 0000
          ^^^^^ ^^^^              ^^^^^ ^^^^
          DEADBEEF (marker)       0xa0=160, 0x78=120
```

Good luck! 🚀
