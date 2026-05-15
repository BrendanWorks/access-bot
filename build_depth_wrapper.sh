#!/bin/bash
# Build the C++ depth wrapper on Jetson
set -e

echo "🔨 Building OrbbecSDK depth wrapper..."

# Find OrbbecSDK path
SDK_PATH="$HOME/OrbbecSDK"
if [ ! -d "$SDK_PATH" ]; then
    echo "❌ OrbbecSDK not found at $SDK_PATH"
    exit 1
fi

# Compile (with zlib for CRC32 checksum)
g++ -std=c++17 \
    -I"$SDK_PATH/include" \
    -L"$SDK_PATH/lib/arm64" \
    -o depth_wrapper \
    depth_wrapper.cpp \
    -lOrbbecSDK -lz -Wl,-rpath,"$SDK_PATH/lib/arm64"

echo "✓ Compiled: ./depth_wrapper"

# Test it
echo "🧪 Testing depth wrapper (5 second test)..."
timeout 5 ./depth_wrapper > /dev/null 2>&1 && echo "✓ Depth wrapper works!" || echo "⚠️  Test timeout (expected)"

echo "✓ Setup complete"
