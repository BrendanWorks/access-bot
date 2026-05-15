#!/bin/bash

set -e

echo "🛑 Stopping Flask app and all camera processes..."

# Kill Flask app
pkill -f "python3 app.py" 2>/dev/null || true
sleep 1

# Kill any stray depth_wrapper processes (C++ binary)
pkill -f "depth_wrapper" 2>/dev/null || true
sleep 1

# Kill any stray camera processes
pkill -f "camera_process" 2>/dev/null || true
pkill -f "depth_process" 2>/dev/null || true
sleep 1

# Give USB devices time to release
sleep 2

echo "✓ All processes killed"
echo ""
echo "🚀 Starting Flask app..."

# Start Flask in background
cd ~/porch-patrol
python3 app.py &

echo "✓ Flask app started (PID: $!)"
echo "🌐 AccessBot available at http://192.168.0.174:5000"
echo ""
echo "Monitor logs with: tail -f ~/.porch-patrol.log"
