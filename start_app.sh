#!/bin/bash
# Robust application startup script with automatic cleanup

set -e

REPO_DIR="$HOME/porch-patrol"
LOG_DIR="/tmp"
APP_LOG="$LOG_DIR/porch_patrol_app.log"

echo "🚀 AccessBot Startup Script"
echo "=========================================="

# Change to repo directory
cd "$REPO_DIR" || { echo "❌ Failed to cd to $REPO_DIR"; exit 1; }

echo "📍 Working directory: $(pwd)"

# Activate virtual environment
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found"
    exit 1
fi

source venv/bin/activate
echo "✓ Virtual environment activated"

# Kill any stale processes (SDK doesn't do this automatically)
echo "🧹 Cleaning up stale processes..."
pkill -f "depth_wrapper" 2>/dev/null || true
pkill -f "bot.camera_process" 2>/dev/null || true
pkill -f "bot.depth_process" 2>/dev/null || true
sleep 1
echo "✓ Cleanup complete"

# Clear old log file
> "$APP_LOG" 2>&1

# Start the Flask app
echo "🎬 Starting Flask application..."
echo "📋 Logs: $APP_LOG"
echo "🌐 Web UI: http://$(hostname -I | awk '{print $1}'):5000"
echo "=========================================="

# Run Flask app with full output to log, and also tail to console
nohup python3 app.py > >(tee -a "$APP_LOG") 2>&1 &

# Give it time to start
sleep 3

# Check if it started
if pgrep -f "python3 app.py" > /dev/null; then
    echo "✓ Application started successfully (PID: $(pgrep -f 'python3 app.py'))"
    echo "✓ Tailing logs... (Ctrl+C to exit tail, app continues running)"
    tail -f "$APP_LOG"
else
    echo "❌ Failed to start application"
    cat "$APP_LOG"
    exit 1
fi
