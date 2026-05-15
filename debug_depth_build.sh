#!/bin/bash
# Debug script: Verify depth_wrapper source and binary state
# Run on Jetson: bash debug_depth_build.sh

set -e

cd "$(dirname "$0")"

echo "============================================"
echo "DEPTH WRAPPER BUILD DEBUGGING"
echo "============================================"
echo ""

echo "1️⃣  CHECKING SOURCE CODE..."
echo "---"

if grep -q "FRAME_MARKER" depth_wrapper.cpp; then
    echo "✅ Source HAS new FRAME_MARKER code"
    grep -n "const uint32_t FRAME_MARKER" depth_wrapper.cpp || true
else
    echo "❌ Source MISSING FRAME_MARKER code - likely old version"
    exit 1
fi

if grep -q "calculate_crc32" depth_wrapper.cpp; then
    echo "✅ Source HAS CRC32 function"
else
    echo "❌ Source MISSING CRC32 function"
    exit 1
fi

echo ""
echo "2️⃣  CHECKING BINARY..."
echo "---"

if [ ! -f depth_wrapper ]; then
    echo "❌ depth_wrapper binary does not exist"
    echo "   Need to build: bash build_depth_wrapper.sh"
    exit 1
fi

echo "✓ Binary exists"
ls -lh depth_wrapper

# Check if binary contains the FRAME_MARKER value (0xDEADBEEF)
if strings depth_wrapper 2>/dev/null | grep -i "deadbeef\|robust" > /dev/null 2>&1; then
    echo "✅ Binary contains NEW code markers"
else
    echo "⚠️  Binary might be OLD version (no 'robust' strings found)"
    echo "   Rebuilding..."
    bash build_depth_wrapper.sh
    echo ""
    echo "   If rebuild still shows old code, check:"
    echo "   1. OrbbecSDK path exists: ls -la ~/OrbbecSDK"
    echo "   2. zlib installed: ldconfig -p | grep zlib"
fi

echo ""
echo "3️⃣  CHECKING COMPILATION FLAGS..."
echo "---"

if [ ! -f build_and_test_wrapper.sh ]; then
    echo "❌ build_and_test_wrapper.sh not found"
    exit 1
fi

if grep -q "\-lz" build_and_test_wrapper.sh; then
    echo "✅ Build script includes -lz (zlib linking)"
else
    echo "❌ Build script MISSING -lz flag"
    exit 1
fi

echo ""
echo "4️⃣  REBUILDING WITH VERBOSE OUTPUT..."
echo "---"

rm -f depth_wrapper

SDK_PATH="$HOME/OrbbecSDK"
if [ ! -d "$SDK_PATH" ]; then
    echo "❌ OrbbecSDK not found at $SDK_PATH"
    exit 1
fi

# Clean rebuild with full output
echo "Running: g++ -std=c++17 -I$SDK_PATH/include -L$SDK_PATH/lib/arm64 -o depth_wrapper depth_wrapper.cpp -lOrbbecSDK -lz -Wl,-rpath,$SDK_PATH/lib/arm64"
echo ""

g++ -std=c++17 \
    -I"$SDK_PATH/include" \
    -L"$SDK_PATH/lib/arm64" \
    -o depth_wrapper \
    depth_wrapper.cpp \
    -lOrbbecSDK -lz -Wl,-rpath,"$SDK_PATH/lib/arm64" \
    2>&1

echo ""
echo "5️⃣  VERIFYING NEW BINARY..."
echo "---"

if [ ! -f depth_wrapper ]; then
    echo "❌ Compilation failed - no binary produced"
    exit 1
fi

echo "✓ Compilation succeeded"
ls -lh depth_wrapper

echo ""
echo "6️⃣  TESTING NEW BINARY (3 second test)..."
echo "---"

timeout 3 ./depth_wrapper 2>&1 | head -30 || true

echo ""
echo "✅ DEBUG COMPLETE"
echo ""
echo "If you see frame messages, the new code is working!"
echo "Next: Run python3 depth_only.py --frames 50"
