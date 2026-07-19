#!/bin/bash
# Comprehensive verification that dual-stream (depth+RGB) is working
# Run on Jetson after recompiling wrapper

set -e

echo "=========================================="
echo "DUAL-STREAM VERIFICATION"
echo "=========================================="
echo ""

cd "$(dirname "$0")"

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

check_ok() { echo -e "${GREEN}✓${NC} $1"; }
check_fail() { echo -e "${RED}✗${NC} $1"; exit 1; }
check_warn() { echo -e "${YELLOW}⚠${NC} $1"; }

# ====================
# 1. Check wrapper binary
# ====================
echo "1️⃣  WRAPPER BINARY"
echo "---"

if [ ! -f depth_wrapper ]; then
    check_fail "depth_wrapper binary not found - run: bash rebuild_wrapper_correct.sh"
fi
check_ok "Binary exists"

if ! strings depth_wrapper 2>/dev/null | grep -q "DEADBEEF\|STREAM_TYPE\|robust"; then
    check_warn "Binary might not contain new dual-stream code"
    check_warn "Try recompiling: bash rebuild_wrapper_correct.sh"
else
    check_ok "Binary contains new dual-stream markers"
fi

# ====================
# 2. Test wrapper output format
# ====================
echo ""
echo "2️⃣  WRAPPER OUTPUT FORMAT"
echo "---"

# Find SDK path
SDK_PATH=""
if [ -d "$HOME/OrbbecSDK" ]; then
    SDK_PATH="$HOME/OrbbecSDK"
elif [ -d "$HOME/Downloads/OrbbecSDK_v1.10.35/SDK" ]; then
    SDK_PATH="$HOME/Downloads/OrbbecSDK_v1.10.35/SDK"
else
    check_fail "OrbbecSDK not found - check installation"
fi

echo "Using SDK: $SDK_PATH"
export LD_LIBRARY_PATH="$SDK_PATH/lib:$LD_LIBRARY_PATH"

# Run wrapper and capture output
WRAPPER_OUTPUT=$(timeout 3 ./depth_wrapper 2>&1 || true)

# Check for dual-stream format
if echo "$WRAPPER_OUTPUT" | grep -q "Depth.*RGB"; then
    check_ok "Wrapper outputs DUAL-STREAM format"
    echo "   Sample: $(echo "$WRAPPER_OUTPUT" | grep "Depth.*RGB" | head -1)"
elif echo "$WRAPPER_OUTPUT" | grep -q "Frame.*bytes)"; then
    check_fail "Wrapper outputs OLD SINGLE-STREAM format - recompile: bash rebuild_wrapper_correct.sh"
else
    check_warn "Could not determine wrapper output format"
    echo "   Output: $(echo "$WRAPPER_OUTPUT" | head -5)"
fi

# ====================
# 3. Check Python dependencies
# ====================
echo ""
echo "3️⃣  PYTHON DEPENDENCIES"
echo "---"

python3 -c "import numpy; print('numpy OK')" 2>/dev/null && check_ok "numpy installed" || check_fail "numpy not installed"
python3 -c "import zlib; print('zlib OK')" 2>/dev/null && check_ok "zlib available" || check_fail "zlib not available"
python3 -c "import struct; print('struct OK')" 2>/dev/null && check_ok "struct available" || check_fail "struct not available"

# ====================
# 4. Check Python wrapper can import
# ====================
echo ""
echo "4️⃣  PYTHON WRAPPER CODE"
echo "---"

python3 << 'EOF'
import sys
sys.path.insert(0, '.')

# Check that classes are defined
try:
    from bot.depth_camera_orbbecsdk import DepthCamera, DepthFrame, RGBFrame
    print("✓ Classes import OK")

    # Check RGBFrame has expected fields
    import inspect
    rgb_fields = [f.name for f in RGBFrame.__dataclass_fields__.values()]
    expected = {'rgb_image', 'frame_id', 'timestamp_ms'}
    if expected.issubset(set(rgb_fields)):
        print("✓ RGBFrame has all expected fields")
    else:
        print(f"✗ RGBFrame missing fields: {expected - set(rgb_fields)}")
        sys.exit(1)

    # Check DepthCamera has capture_rgb method
    if hasattr(DepthCamera, 'capture_rgb'):
        print("✓ DepthCamera.capture_rgb() method exists")
    else:
        print("✗ DepthCamera missing capture_rgb() method")
        sys.exit(1)

except Exception as e:
    print(f"✗ Python import error: {e}")
    sys.exit(1)
EOF

if [ $? -ne 0 ]; then
    check_fail "Python wrapper validation failed"
fi
check_ok "Python wrapper code OK"

# ====================
# 5. Check depth_process has both queues
# ====================
echo ""
echo "5️⃣  DEPTH PROCESS CONFIGURATION"
echo "---"

if grep -q "def depth_camera_worker(depth_queue: Queue, rgb_queue" bot/depth_process.py; then
    check_ok "depth_camera_worker accepts rgb_queue"
else
    check_fail "depth_camera_worker signature incorrect"
fi

if grep -q "capture_rgb()" bot/depth_process.py; then
    check_ok "depth_process calls capture_rgb()"
else
    check_fail "depth_process doesn't call capture_rgb()"
fi

if grep -q "rgb_queue.put_nowait" bot/depth_process.py; then
    check_ok "depth_process outputs to rgb_queue"
else
    check_fail "depth_process doesn't output RGB frames"
fi

# ====================
# 6. Quick sanity test
# ====================
echo ""
echo "6️⃣  QUICK SANITY TEST"
echo "---"

python3 << 'EOF'
import sys
import os
import time
from multiprocessing import Queue, Process

sys.path.insert(0, '.')

try:
    from bot.depth_process import depth_camera_worker

    depth_q = Queue(maxsize=1)
    rgb_q = Queue(maxsize=2)

    print("Starting depth process with both queues...")
    proc = Process(target=depth_camera_worker, args=(depth_q, rgb_q))
    proc.daemon = True
    proc.start()

    # Give it time to initialize
    time.sleep(2)

    # Check if process is still running
    if proc.is_alive():
        print("✓ Process started successfully")
        proc.terminate()
    else:
        print("✗ Process exited unexpectedly")
        sys.exit(1)

except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
EOF

if [ $? -ne 0 ]; then
    check_fail "Sanity test failed"
fi
check_ok "Process starts and initializes"

# ====================
# Summary
# ====================
echo ""
echo "=========================================="
echo "✅ VERIFICATION COMPLETE"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Kill old processes:     pkill -9 python3"
echo "  2. Start Flask app:        python3 app.py"
echo "  3. Visit web UI:           http://$(hostname -I | awk '{print $1}'):5000"
echo ""
echo "Watch for:"
echo "  ✓ Depth camera process starting"
echo "  ✓ Frame numbers incrementing"
echo "  ✓ Both depth and RGB logs appearing"
echo "  ✓ Flask server on port 5000"
echo ""
