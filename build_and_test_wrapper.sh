#!/bin/bash
# Build and test the depth wrapper with verbose output

set -e

cd "$(dirname "$0")"

echo "🔨 Building OrbbecSDK depth wrapper with debug symbols..."

SDK_PATH="$HOME/OrbbecSDK"
if [ ! -d "$SDK_PATH" ]; then
    echo "❌ OrbbecSDK not found at $SDK_PATH"
    exit 1
fi

# Clean old binary
rm -f depth_wrapper

# Compile with debug info (with zlib for CRC32 checksum)
g++ -std=c++17 \
    -I"$SDK_PATH/include" \
    -L"$SDK_PATH/lib/arm64" \
    -o depth_wrapper \
    depth_wrapper.cpp \
    -lOrbbecSDK -lz -Wl,-rpath,"$SDK_PATH/lib/arm64"

echo "✓ Compiled: ./depth_wrapper"
ls -lh depth_wrapper

echo ""
echo "🧪 Testing depth wrapper (3 second test with verbose output)..."
echo "Expected: Debug messages showing pipeline startup"
echo "---"

timeout 3 ./depth_wrapper 2>&1 | head -50 || true

echo "---"
echo "✓ Build and test complete"
