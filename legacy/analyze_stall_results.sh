#!/bin/bash
# Quick analysis script to interpret diagnostic test results

JETSON_IP="<jetson-ip>"
JETSON_USER="jetson"

echo "=========================================="
echo "Depth Stall Diagnostic Results Analysis"
echo "=========================================="
echo ""

# Get the test summary
echo "Fetching test results from Jetson..."
sshpass -p "<jetson-password>" ssh -o StrictHostKeyChecking=no ${JETSON_USER}@${JETSON_IP} << 'EOF'
echo "=== TEST SUMMARY ==="
grep "TEST COMPLETE\|Frames read:\|FPS:\|Errors:\|Subprocess" /tmp/depth_only_diagnosis.log | tail -10
echo ""

echo "=== STALL DETECTION ==="
# Count successful vs failed reads
SUCCESS=$(grep -c "Frame complete" /tmp/depth_only_diagnosis.log)
TIMEOUT=$(grep -c "TIMEOUT\|EOF" /tmp/depth_only_diagnosis.log)

echo "Total successful frames: $SUCCESS"
echo "Total timeouts/errors: $TIMEOUT"
echo ""

if [ $TIMEOUT -eq 0 ]; then
    echo "✓ NO STALL DETECTED - Test ran to completion without errors"
else
    echo "✗ STALL DETECTED - See details below:"
    echo ""
    echo "=== FIRST FAILURE ==="
    grep -m1 "TIMEOUT\|EOF" /tmp/depth_only_diagnosis.log
    echo ""
    echo "=== FAILURE STAGE ==="
    grep "TIMEOUT\|EOF" /tmp/depth_only_diagnosis.log | head -3
    echo ""
    echo "=== ERROR SUMMARY ==="
    grep "TIMEOUT\|EOF" /tmp/depth_only_diagnosis.log | grep -o "stage: [A-Z_]*" | sort | uniq -c
fi

echo ""
echo "=== FULL LOGS ==="
echo "View complete logs with: tail -200 /tmp/depth_only_diagnosis.log | grep 'TIMEOUT\|EOF\|ERROR'"
EOF

echo ""
echo "=========================================="
echo "Analysis complete"
echo "=========================================="
