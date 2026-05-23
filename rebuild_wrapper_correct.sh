#!/bin/bash
# Rebuild depth_wrapper with CORRECT SDK path detection
# This script auto-detects the OrbbecSDK location and compiles with full debugging

set -e

echo "🔧 Rebuilding depth_wrapper with correct paths..."
echo ""

# Auto-detect OrbbecSDK location
SDK_PATH=""

# Try common locations
if [ -d "$HOME/OrbbecSDK" ]; then
    SDK_PATH="$HOME/OrbbecSDK"
    echo "✓ Found SDK at $HOME/OrbbecSDK"
elif [ -d "$HOME/Downloads/OrbbecSDK_v1.10.35/SDK" ]; then
    SDK_PATH="$HOME/Downloads/OrbbecSDK_v1.10.35/SDK"
    echo "✓ Found SDK at $HOME/Downloads/OrbbecSDK_v1.10.35/SDK"
elif [ -d "/home/jetson/OrbbecSDK" ]; then
    SDK_PATH="/home/jetson/OrbbecSDK"
    echo "✓ Found SDK at /home/jetson/OrbbecSDK"
elif [ -d "/home/jetson/Downloads/OrbbecSDK_v1.10.35/SDK" ]; then
    SDK_PATH="/home/jetson/Downloads/OrbbecSDK_v1.10.35/SDK"
    echo "✓ Found SDK at /home/jetson/Downloads/OrbbecSDK_v1.10.35/SDK"
else
    echo "❌ OrbbecSDK not found in standard locations"
    echo ""
    echo "Searched:"
    echo "  1. \$HOME/OrbbecSDK"
    echo "  2. \$HOME/Downloads/OrbbecSDK_v1.10.35/SDK"
    echo "  3. /home/jetson/OrbbecSDK"
    echo "  4. /home/jetson/Downloads/OrbbecSDK_v1.10.35/SDK"
    echo ""
    echo "Usage: bash rebuild_wrapper_correct.sh /path/to/SDK"
    exit 1
fi

# Allow override via command line
if [ -n "$1" ]; then
    SDK_PATH="$1"
    echo "💡 Using override path: $SDK_PATH"
fi

if [ ! -d "$SDK_PATH" ]; then
    echo "❌ SDK path does not exist: $SDK_PATH"
    exit 1
fi

if [ ! -f "$SDK_PATH/include/libobsensor/hpp/Pipeline.hpp" ]; then
    echo "⚠️  Warning: Pipeline.hpp not found at $SDK_PATH/include/libobsensor/hpp/"
    echo "   Available headers:"
    find "$SDK_PATH/include" -name "Pipeline.hpp" 2>/dev/null || echo "   (none found)"
fi

echo ""
echo "📋 SDK Path Details:"
echo "  Include: $SDK_PATH/include"
echo "  Lib: $SDK_PATH/lib"
ls -la "$SDK_PATH/lib" 2>/dev/null | grep -i orbbec || echo "  (no OrbbecSDK libraries found)"
echo ""

echo "🗑️  Cleaning old binary..."
rm -f depth_wrapper depth_wrapper.o 2>/dev/null || true

echo ""
echo "🔨 Compiling with -std=c++17..."
echo ""

# Full verbose compilation with all warnings
COMPILE_CMD="g++ \
    -std=c++17 \
    -Wall -Wextra \
    -I\"$SDK_PATH/include\" \
    -L\"$SDK_PATH/lib\" \
    -o depth_wrapper \
    depth_wrapper.cpp \
    -lOrbbecSDK -lz \
    -Wl,-rpath,\"$SDK_PATH/lib\""

echo "Command: $COMPILE_CMD"
echo ""

eval "$COMPILE_CMD"

echo ""
echo "✅ Compilation complete!"
echo ""

# Verify binary exists
if [ ! -f depth_wrapper ]; then
    echo "❌ Binary not created - compilation may have failed"
    exit 1
fi

echo "📊 Binary info:"
ls -lh depth_wrapper
file depth_wrapper
echo ""

echo "🔍 Checking if binary contains new code markers..."
if strings depth_wrapper 2>/dev/null | grep -i "deadbeef\|robust\|STREAM_TYPE" > /dev/null 2>&1; then
    echo "✅ Binary contains NEW dual-stream code"
else
    echo "⚠️  Binary might be old or markers not found"
fi

echo ""
echo "🧪 Testing binary (3 second timeout)..."
export LD_LIBRARY_PATH="$SDK_PATH/lib:$LD_LIBRARY_PATH"
timeout 3 ./depth_wrapper 2>&1 | head -20 || true

echo ""
echo "✅ Rebuild complete!"
echo ""
echo "Expected output: '[wrapper] Frame N: Depth WxH (bytes) + RGB WxH (bytes)'"
echo ""
echo "If you see dual-stream format, the fix worked!"
echo "Next: Run python3 depth_only.py --frames 50"
