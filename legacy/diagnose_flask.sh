#!/bin/bash
# Diagnose Flask connectivity on Jetson

echo "=== FLASK DIAGNOSTICS ==="
echo ""

# Check if Flask is running
echo "1. Checking Flask process:"
ps aux | grep -E "app\.py|Flask" | grep -v grep
echo ""

# Check port 5000
echo "2. Checking port 5000:"
lsof -i :5000 2>/dev/null || netstat -tulpn 2>/dev/null | grep 5000 || echo "  Port 5000 not in use"
echo ""

# Check Flask config
echo "3. Flask configuration in app.py:"
grep -n "app.run\|host=\|port=" /home/ubuntu/porch-patrol/app.py | tail -5
echo ""

# Test localhost connection from Jetson
echo "4. Testing localhost:5000 from Jetson:"
curl -s -m 2 http://localhost:5000 > /dev/null && echo "  ✓ localhost:5000 is responding" || echo "  ✗ localhost:5000 not responding"
echo ""

# Show Jetson IP
echo "5. Jetson IP address:"
hostname -I
echo ""

# Show Flask process info
echo "6. Flask process info (if running):"
ps aux | grep "python3 app.py" | grep -v grep
echo ""

# If Flask is running, show its output
echo "7. Flask logs (if available):"
tail -20 /tmp/flask.log 2>/dev/null || echo "  (No /tmp/flask.log found)"
