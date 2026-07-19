#!/bin/bash
# Diagnostic script: check video devices and port 5000, then restart app

set -e

REPO_DIR="$HOME/porch-patrol"
cd "$REPO_DIR" || { echo "❌ Failed to cd to $REPO_DIR"; exit 1; }

echo "🔍 AccessBot Diagnostics"
echo "=========================================="

# Check what's using port 5000
echo "🔗 Checking port 5000..."
if lsof -i :5000 2>/dev/null | grep -q LISTEN; then
    echo "⚠️  Port 5000 is in use:"
    lsof -i :5000 | head -5
    echo ""
    echo "🧹 Killing process using port 5000..."
    lsof -i :5000 | grep LISTEN | awk '{print $2}' | xargs kill -9 2>/dev/null || true
    sleep 1
    echo "✓ Port 5000 freed"
else
    echo "✓ Port 5000 is available"
fi

echo ""
echo "📹 Checking /dev/video* devices:"
ls -la /dev/video* 2>/dev/null || echo "⚠️  No /dev/video* devices found"

echo ""
echo "🧹 Killing any stale camera processes..."
pkill -9 python3 2>/dev/null || true
sleep 1
echo "✓ Stale processes killed"

echo ""
echo "=========================================="
echo "✅ Diagnostics complete!"
echo ""
echo "Next steps:"
echo "1. Run test_video_devices.py to check which devices work:"
echo "   python3 legacy/bot/test_video_devices.py"
echo ""
echo "2. Then restart the app:"
echo "   ./start_app.sh"
echo "=========================================="
