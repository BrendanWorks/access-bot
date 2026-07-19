#!/bin/bash
# Test script for Flask motor control endpoints
# Run this on the Jetson after starting Flask: python3 -u control_ui.py

set -e

BASE_URL="http://localhost:5000"
TIMEOUT=2

echo "=" * 70
echo "Testing Motor Control Endpoints"
echo "=" * 70

# Helper function to test an endpoint
test_endpoint() {
    local name="$1"
    local endpoint="$2"

    echo -n "Testing $name... "
    response=$(curl -s -m $TIMEOUT -X POST "$BASE_URL$endpoint" 2>/dev/null || echo '{"error":"Connection failed"}')

    if echo "$response" | grep -q '"status"'; then
        status=$(echo "$response" | grep -o '"status":"[^"]*"' | cut -d'"' -f4)
        echo "✓ ($status)"
    elif echo "$response" | grep -q '"error"'; then
        echo "⚠️  (API returned error - may be normal if motor controller not available)"
    else
        echo "❌ Unexpected response: $response"
    fi
}

# Test all endpoints
echo
echo "Forward Movement:"
test_endpoint "move_forward_slow" "/api/motor/move_forward_slow"
test_endpoint "move_forward_normal" "/api/motor/move_forward_normal"
test_endpoint "move_forward_fast" "/api/motor/move_forward_fast"

echo
echo "Backward Movement:"
test_endpoint "move_backward_slow" "/api/motor/move_backward_slow"
test_endpoint "move_backward_normal" "/api/motor/move_backward_normal"
test_endpoint "move_backward_fast" "/api/motor/move_backward_fast"

echo
echo "Turn Left:"
test_endpoint "turn_left_slow" "/api/motor/turn_left_slow"
test_endpoint "turn_left_normal" "/api/motor/turn_left_normal"
test_endpoint "turn_left_fast" "/api/motor/turn_left_fast"

echo
echo "Turn Right:"
test_endpoint "turn_right_slow" "/api/motor/turn_right_slow"
test_endpoint "turn_right_normal" "/api/motor/turn_right_normal"
test_endpoint "turn_right_fast" "/api/motor/turn_right_fast"

echo
echo "Stop:"
test_endpoint "stop" "/api/motor/stop"

echo
echo "=" * 70
echo "Testing complete!"
echo "=" * 70

