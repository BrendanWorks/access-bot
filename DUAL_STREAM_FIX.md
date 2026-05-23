# Dual-Stream Wrapper Fix - Action Plan

## Problem
The compiled `depth_wrapper` binary outputs only depth frames (old format) instead of dual-stream depth+RGB (new format), despite source code modifications being present.

**Expected output:**
```
[wrapper] Frame 0: Depth 160x120 (38400 bytes) + RGB 640x480 (921600 bytes)
```

**Actual output:**
```
[wrapper] Frame 0: 160x120 (38400 bytes)
```

## Root Cause
The SDK path used in previous compilation was inconsistent with where the SDK is actually installed. The source was modified correctly, but the binary may be cached or the compilation didn't pick up the changes.

## Solution: Clean Rebuild with Correct Paths

### On Jetson, run:

```bash
cd ~/porch-patrol

# Step 1: Verify SDK location
echo "Checking SDK locations..."
test -d $HOME/OrbbecSDK && echo "✓ Found at \$HOME/OrbbecSDK" || echo "✗ Not at \$HOME/OrbbecSDK"
test -d $HOME/Downloads/OrbbecSDK_v1.10.35/SDK && echo "✓ Found at \$HOME/Downloads/OrbbecSDK_v1.10.35/SDK" || echo "✗ Not at \$HOME/Downloads"

# Step 2: Use the auto-detecting build script
bash rebuild_wrapper_correct.sh

# Step 3: If still using Downloads path, explicitly set it
# (Only needed if first attempt doesn't show dual-stream output)
bash rebuild_wrapper_correct.sh $HOME/Downloads/OrbbecSDK_v1.10.35/SDK
```

### Verification: Check Binary Contains New Code

```bash
# Strings should show markers from new code
strings ./depth_wrapper | grep -E "DEADBEEF|STREAM_TYPE|robust"

# Should output similar to:
# Robust OrbbecSDK
# [wrapper] Configuring streams...
# STREAM_TYPE
```

### Test Output

Run the rebuilt binary:

```bash
export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH
./depth_wrapper 2>&1 | head -50
```

**Expected output:**
```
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

If you see the dual-stream format (both "Depth X x Y" and "RGB X x Y"), the fix worked!

## Next Steps

### 1. Test Python Reader
Once wrapper outputs dual-stream format, test the Python reader:

```bash
python3 -c "
from bot.depth_camera_orbbecsdk import DepthCamera
from multiprocessing import Queue
import sys

depth_q = Queue(maxsize=1)
rgb_q = Queue(maxsize=2)

try:
    cam = DepthCamera()
    
    # Capture one frame
    print('Capturing depth+RGB...')
    depth_frame = cam.capture_depth()
    if depth_frame:
        print(f'✓ Depth frame: {depth_frame.depth_map.shape}')
    else:
        print('✗ No depth frame')
    
    rgb_frame = cam.capture_rgb()
    if rgb_frame:
        print(f'✓ RGB frame: {rgb_frame.rgb_image.shape}')
    else:
        print('✗ No RGB frame')
    
except Exception as e:
    print(f'Error: {e}')
    sys.exit(1)
"
```

### 2. Test Full Pipeline
Start the depth camera process:

```bash
pkill -9 python3 2>/dev/null || true
export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH
python3 -c "
from multiprocessing import Queue, Process
from bot.depth_process import depth_camera_worker
import time

depth_q = Queue(maxsize=1)
rgb_q = Queue(maxsize=2)

proc = Process(target=depth_camera_worker, args=(depth_q, rgb_q))
proc.daemon = True
proc.start()

print('Waiting for frames...')
for i in range(5):
    try:
        depth = depth_q.get(timeout=2.0)
        rgb = rgb_q.get(timeout=2.0)
        
        if depth:
            h, w = depth.depth_map.shape[:2]
            print(f'Frame {i}: Depth {w}x{h}, RGB {rgb.shape[:2] if rgb is not None else \"None\"}')
    except:
        print(f'Frame {i}: Timeout')
    
    time.sleep(0.2)

proc.terminate()
"
```

### 3. Start Flask App
Once both streams work:

```bash
pkill -9 python3 2>/dev/null || true
export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH
cd ~/porch-patrol
python3 app.py
```

Watch for:
- ✓ No "0x0 resolution" errors
- ✓ No EBUSY ioctl errors
- ✓ Flask starts on port 5000
- ✓ "Depth camera process starting"
- ✓ Frames being captured

Visit: `http://192.168.0.174:5000` in your browser and test the depth stream.

## Troubleshooting

### "cannot find -lOrbbecSDK" error
The SDK library wasn't found. Check:
```bash
ls -la $HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib/
# Should show: libOrbbecSDK.so (or libOrbbecSDK.so.1.10)
```

### "cannot open shared object file: libOrbbecSDK.so.1.10"
Set LD_LIBRARY_PATH before running:
```bash
export LD_LIBRARY_PATH=$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib:$LD_LIBRARY_PATH
./depth_wrapper
```

### Binary still shows old output format after rebuild
1. Verify source code was saved:
   ```bash
   grep -n "STREAM_TYPE_RGB" depth_wrapper.cpp
   # Should show line ~26: const uint32_t STREAM_TYPE_RGB = 1;
   ```

2. Force absolute clean rebuild:
   ```bash
   rm -f depth_wrapper *.o
   bash rebuild_wrapper_correct.sh
   ```

3. Check if compiler is picking up source:
   ```bash
   g++ -std=c++17 -I$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/include \
     depth_wrapper.cpp -E | grep "STREAM_TYPE_RGB"
   # Should show the #define line
   ```

## File Checklist

These files should have been modified to support dual-stream:

- ✓ `depth_wrapper.cpp` — C++ source (already modified)
  - Line ~97: `config->enableVideoStream(OB_STREAM_COLOR);`
  - Lines ~124-127: Capture RGB frame
  - Lines ~147-148: Write both streams

- ✓ `bot/depth_camera_orbbecsdk.py` — Python wrapper (already modified)
  - RGBFrame dataclass defined
  - capture_rgb() method added
  - _reader_loop handles stream_type field

- ✓ `bot/depth_process.py` — Multiprocess manager (already modified)
  - depth_camera_worker accepts rgb_queue parameter
  - Calls capture_rgb() and outputs to rgb_queue

- ✓ `app.py` — Flask app (already modified)
  - Passes both queues to depth_camera_worker
  - No separate rgb_camera_process

## Questions?

If the rebuild still produces old-format output after all these steps, verify:

1. **Is the wrapper actually being called?**
   ```bash
   strace -e execve ./depth_wrapper 2>&1 | head
   ```

2. **Are the source files on disk correct?**
   ```bash
   wc -l depth_wrapper.cpp  # Should be ~161 lines
   grep -c "STREAM_TYPE_RGB" depth_wrapper.cpp  # Should be 1
   ```

3. **Is the compiler using the right headers?**
   ```bash
   g++ -std=c++17 -I$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/include \
     -E depth_wrapper.cpp 2>&1 | grep -c "libobsensor/hpp/Pipeline.hpp"
   # Should be > 0
   ```

Good luck! 🚀
