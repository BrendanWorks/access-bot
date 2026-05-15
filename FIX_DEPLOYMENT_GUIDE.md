# Depth Serialization Fix — Deployment Guide

**Status:** ✅ Code complete, needs deployment to Jetson  
**Date:** May 14, 2026

---

## Problem: Binary Not Updated After Rebuild

The depth_wrapper binary on Jetson is **still using the old frame format** even though rebuild scripts were run. This happens because:

1. **Source code was updated locally** (new FRAME_MARKER and CRC32 code)
2. **Commit was created:** `43443f7 Fix depth frame serialization with robust protocol and CRC32`
3. **Changes may not have been deployed to Jetson yet**
4. **When tests ran, the old binary was still in use**

The test output showed:
```
⚠️  Data read failed: got 5418532 bytes, expected 1332123686332889814
```

This is the **original error** (corrupted 8-byte size field), proving the wrapper is still using the old protocol.

---

## Solution: Deploy Updated Files and Rebuild

### Option 1: Quick Deployment (Recommended)

**On your Mac (porch-patrol directory):**

```bash
# Find your Jetson's IP address (ask: what IP is your Jetson at?)
# Then run:
bash deploy_to_jetson.sh 192.168.1.100

# Or if you have it configured:
bash deploy_to_jetson.sh jetson@192.168.1.100
```

This script will:
1. ✅ Deploy source files to Jetson
2. ✅ Run debug build with verbose output
3. ✅ Show any compilation errors
4. ✅ Verify the new binary has the correct code

Then test on Jetson:
```bash
ssh jetson@192.168.1.100 "cd ~/porch-patrol && python3 depth_only.py --frames 50"
```

---

### Option 2: Manual Deployment on Jetson

**If automatic deployment doesn't work, manually run on Jetson:**

```bash
# SSH to Jetson
ssh jetson@192.168.1.100

# Navigate to porch-patrol
cd ~/porch-patrol

# Verify source code has new protocol
grep "FRAME_MARKER" depth_wrapper.cpp
# Should output: const uint32_t FRAME_MARKER = 0xDEADBEEF;

# If source is old, pull latest from git
git pull origin main

# Rebuild with zlib support
bash build_depth_wrapper.sh

# Test briefly
timeout 3 ./depth_wrapper || true
# Should show debug messages with frame format info

# Run full test
python3 depth_only.py --frames 50 --timeout 30
# Should NOT show "expected 1332123686332889814" error
# Should show frames with CRC32 validation
```

---

## What Changed

### depth_wrapper.cpp
- ✅ Added `#include <zlib.h>` for CRC32
- ✅ Added `FRAME_MARKER = 0xDEADBEEF` constant
- ✅ Added `calculate_crc32()` function
- ✅ Modified `write_frame()` to output robust format:
  ```
  [MARKER:4][WIDTH:4][HEIGHT:4][SIZE:4][CRC32:4][DATA:SIZE][MARKER:4]
  ```

### bot/depth_camera_orbbecsdk.py
- ✅ Added `import zlib` for CRC32 verification
- ✅ Updated `_reader_loop()` to:
  - Read and validate FRAME_MARKER
  - Verify CRC32 checksum
  - Perform dimension sanity checks
  - Resynchronize if corruption detected

### Build Scripts
- ✅ Added `-lz` flag to link against zlib library

---

## Expected Results After Fix

When the test runs with the new binary:

**Before (OLD binary):**
```
⚠️  Data read failed: got 5418532 bytes, expected 1332123686332889814
```

**After (NEW binary):**
```
✓ Frame 1: 160x120, size=38400, crc32=0xabcd1234
✓ Frame 2: 160x120, size=38400, crc32=0xabcd5678
✓ Frame 3: 160x120, size=38400, crc32=0xabce0912
...
✅ All 50 frames captured cleanly!
```

Key indicators of success:
- ✅ No "expected 1332123686332889814" corruption errors
- ✅ All frame CRC32 values display correctly
- ✅ Frames captured at ~10-15 FPS (same as before)
- ✅ No "CRC32 mismatch" warnings (unless data is actually corrupt)
- ✅ No "Invalid frame marker" warnings (unless desynchronized)

---

## Verification Steps

### Step 1: Confirm source code is correct
```bash
ssh jetson@192.168.1.100 "grep 'FRAME_MARKER\|calculate_crc32' ~/porch-patrol/depth_wrapper.cpp | wc -l"
# Should output: 4 or more
```

### Step 2: Confirm binary is new
```bash
ssh jetson@192.168.1.100 "bash ~/porch-patrol/debug_depth_build.sh 2>&1 | tail -20"
# Should show successful compilation and frame test output
```

### Step 3: Run full test
```bash
ssh jetson@192.168.1.100 "cd ~/porch-patrol && python3 depth_only.py --frames 100 --timeout 30"
# Should complete without corruption errors
```

---

## Git Commit Info

The fix is in commit:
```
43443f7 Fix depth frame serialization with robust protocol and CRC32
```

This commit includes:
- Modified: `depth_wrapper.cpp` — robust frame format with markers + CRC32
- Modified: `bot/depth_camera_orbbecsdk.py` — parse and verify new format
- Modified: `build_depth_wrapper.sh` — link against zlib
- Modified: `build_and_test_wrapper.sh` — link against zlib

To verify locally:
```bash
git show 43443f7 --stat
git show 43443f7 depth_wrapper.cpp | head -100
```

---

## Troubleshooting

### ❌ "zlib.h: No such file or directory"
**On Jetson:**
```bash
sudo apt update
sudo apt install zlib1g-dev
```

Then rebuild:
```bash
bash build_depth_wrapper.sh
```

### ❌ "Still getting 'expected 1332123686332889814' error"

The binary is still old. Verify:
```bash
# Check if source has new code
grep "FRAME_MARKER" ~/porch-patrol/depth_wrapper.cpp

# If output is EMPTY:
# Source is old - run: git pull origin main

# Then rebuild:
bash ~/porch-patrol/build_depth_wrapper.sh

# Verify binary is new:
bash ~/porch-patrol/debug_depth_build.sh
```

### ❌ "CRC32 mismatch" errors

This means:
- ✅ New protocol is working (it's detecting corruption!)
- ⚠️ Depth data is being corrupted during transmission
- Check: USB cable, port 3.0 vs. 2.0, cable length

If you see occasional CRC32 mismatches (1-2 per 100 frames), that's normal and the protocol handles it by skipping corrupted frames.

---

## Next Steps

1. **Determine your Jetson's IP address** — needed for deployment
2. **Run:** `bash deploy_to_jetson.sh 192.168.1.100` (substitute actual IP)
3. **Verify:** `ssh jetson@192.168.1.100 'python3 ~/porch-patrol/depth_only.py --frames 50'`
4. **Confirm:** Frames are captured cleanly without corruption errors

---

## Files Provided

- **debug_depth_build.sh** — Verify source and binary state, rebuild if needed
- **deploy_to_jetson.sh** — Deploy all files and run debug build
- **DEPTH_SERIALIZATION_FIX.md** — Detailed technical explanation of the fix

---

**Last Updated:** May 14, 2026  
**Status:** Ready to deploy — just need Jetson IP address
