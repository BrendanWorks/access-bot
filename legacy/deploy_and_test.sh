#!/bin/bash
# Simple deployment script to copy files to Jetson and run diagnostic test

JETSON_IP="10.0.0.193"
JETSON_USER="jetson"
JETSON_PATH="/home/jetson/porch-patrol"

echo "========================================================================"
echo "Depth Reader Stall Diagnostic - Auto-Deployment Script"
echo "========================================================================"
echo ""

# Check if we have SSH connectivity
echo "[1/3] Checking SSH connectivity to Jetson..."
if ! ssh -o ConnectTimeout=5 "${JETSON_USER}@${JETSON_IP}" "exit" 2>/dev/null; then
    echo ""
    echo "❌ Cannot connect to Jetson via SSH."
    echo ""
    echo "Manual deployment steps:"
    echo "1. SSH to your Jetson: ssh jetson@10.0.0.193"
    echo "2. Copy this to /home/jetson/porch-patrol/concurrent_capture.py:"
    echo "   (save from /Users/brendanworks/porch-patrol/concurrent_capture.py)"
    echo "3. Copy this to /home/jetson/porch-patrol/test_depth_stall_diagnosis.py:"
    echo "   (save from /Users/brendanworks/porch-patrol/test_depth_stall_diagnosis.py)"
    echo "4. Run: cd /home/jetson/porch-patrol && python3 test_depth_stall_diagnosis.py ./depth_wrapper 300"
    echo ""
    exit 1
fi

echo "✓ SSH connectivity OK"
echo ""

# Copy files
echo "[2/3] Deploying files to Jetson..."
scp concurrent_capture.py "${JETSON_USER}@${JETSON_IP}:${JETSON_PATH}/" || {
    echo "❌ Failed to copy concurrent_capture.py"
    exit 1
}
echo "  ✓ concurrent_capture.py deployed"

scp test_depth_stall_diagnosis.py "${JETSON_USER}@${JETSON_IP}:${JETSON_PATH}/" || {
    echo "❌ Failed to copy test_depth_stall_diagnosis.py"
    exit 1
}
echo "  ✓ test_depth_stall_diagnosis.py deployed"
echo ""

# Run diagnostic test
echo "[3/3] Running diagnostic test on Jetson (5-minute duration)..."
echo "  (You can interrupt with Ctrl+C)"
echo ""

ssh -t "${JETSON_USER}@${JETSON_IP}" "
    cd ${JETSON_PATH}

    # Kill any existing Flask
    pkill -f 'python3 app.py' 2>/dev/null || true

    echo ''
    echo '========== STARTING DIAGNOSTIC TEST =========='
    echo ''

    # Run test
    python3 test_depth_stall_diagnosis.py ./depth_wrapper 300

    echo ''
    echo '========== TEST COMPLETE =========='
    echo ''
    echo 'Check /tmp/depth_diagnosis.log for details:'
    echo 'tail -50 /tmp/depth_diagnosis.log | grep \"TIMEOUT\|stage\"'
    echo ''
" || {
    echo ""
    echo "❌ Test failed - check connectivity and try again"
    exit 1
}

echo ""
echo "✓ Diagnostic test complete!"
echo "Logs saved at: /tmp/depth_diagnosis.log on Jetson"
echo ""
echo "To view the results:"
echo "ssh jetson@10.0.0.193 'tail -100 /tmp/depth_diagnosis.log | grep \"TIMEOUT\\|EOF\\|select()\"'"
echo ""
