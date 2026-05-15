#!/bin/bash
# Deploy porch-patrol updates to Jetson and rebuild depth_wrapper
# Usage: bash deploy_to_jetson.sh <jetson_host>
# Example: bash deploy_to_jetson.sh 192.168.1.100
#          bash deploy_to_jetson.sh jetson@192.168.1.100

set -e

JETSON_HOST="${1:-jetson@192.168.1.100}"

echo "🚀 Deploying porch-patrol to Jetson at $JETSON_HOST..."
echo ""

# Verify we have the right files locally
if [ ! -f depth_wrapper.cpp ]; then
    echo "❌ ERROR: depth_wrapper.cpp not found in current directory"
    exit 1
fi

if [ ! -f bot/depth_camera_orbbecsdk.py ]; then
    echo "❌ ERROR: bot/depth_camera_orbbecsdk.py not found"
    exit 1
fi

# Try to connect first
echo "Testing SSH connection to $JETSON_HOST..."
if ! ssh -o ConnectTimeout=5 "$JETSON_HOST" "echo OK" > /dev/null 2>&1; then
    echo "❌ Cannot reach $JETSON_HOST"
    echo ""
    echo "Usage: bash deploy_to_jetson.sh <jetson_host>"
    echo "Examples:"
    echo "  bash deploy_to_jetson.sh 192.168.1.100"
    echo "  bash deploy_to_jetson.sh jetson@192.168.1.100"
    echo "  bash deploy_to_jetson.sh jetson@192.168.1.100:22"
    exit 1
fi

echo "✓ Connected to Jetson"
echo ""

# SCP the key files
echo "📦 Deploying source files..."
scp -r \
    depth_wrapper.cpp \
    bot/depth_camera_orbbecsdk.py \
    bot/config.py \
    build_depth_wrapper.sh \
    build_and_test_wrapper.sh \
    debug_depth_build.sh \
    "$JETSON_HOST:~/porch-patrol/" > /dev/null 2>&1

echo "✓ Files deployed"
echo ""

# Run debug script on Jetson
echo "🔧 Running debug build on Jetson..."
echo "---"
ssh "$JETSON_HOST" "cd ~/porch-patrol && bash debug_depth_build.sh"
echo "---"
echo ""

echo "✅ Deployment complete!"
echo ""
echo "Next: Test on Jetson with:"
echo "  ssh $JETSON_HOST 'cd ~/porch-patrol && python3 depth_only.py --frames 50 --timeout 30'"
