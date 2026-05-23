#!/bin/bash
# Rebuild depth-only wrapper on Jetson
# This version removes the problematic RGB stream configuration

set -e

echo "🔧 Rebuilding depth-only depth_wrapper..."
echo ""

# Auto-detect OrbbecSDK location
SDK_PATH=""

if [ -d "$HOME/OrbbecSDK/lib/arm64" ]; then
    SDK_PATH="$HOME/OrbbecSDK"
    echo "✓ Found SDK at $HOME/OrbbecSDK"
elif [ -d "$HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib/arm64" ]; then
    SDK_PATH="$HOME/Downloads/OrbbecSDK_v1.10.35/SDK"
    echo "✓ Found SDK at $HOME/Downloads/OrbbecSDK_v1.10.35/SDK"
else
    echo "❌ OrbbecSDK not found"
    echo "   Tried:"
    echo "     - $HOME/OrbbecSDK/lib/arm64"
    echo "     - $HOME/Downloads/OrbbecSDK_v1.10.35/SDK/lib/arm64"
    exit 1
fi

echo ""
echo "🗑️  Cleaning old binary..."
rm -f depth_wrapper depth_wrapper.o

echo ""
echo "🔨 Compiling depth-only wrapper..."
g++ \
    -std=c++17 \
    -Wall -Wextra \
    -I"$SDK_PATH/include" \
    -L"$SDK_PATH/lib/arm64" \
    -o depth_wrapper \
    depth_wrapper.cpp \
    -lOrbbecSDK -lz \
    -Wl,-rpath,"$SDK_PATH/lib/arm64"

echo "✅ Compilation complete!"
echo ""

# Verify
if [ ! -f depth_wrapper ]; then
    echo "❌ Binary not created"
    exit 1
fi

ls -lh depth_wrapper
echo ""

# Test
echo "🧪 Testing binary (3 second timeout)..."
export LD_LIBRARY_PATH="$SDK_PATH/lib/arm64:$LD_LIBRARY_PATH"
timeout 3 ./depth_wrapper 2>&1 | head -20 || true

echo ""
echo "✅ Done! Expected output:"
echo "   [wrapper] Frame 0: Depth 160x120 (38400 bytes)"
echo "   [wrapper] Frame 1: Depth 160x120 (38400 bytes)"
echo ""
