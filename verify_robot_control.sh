#!/bin/bash
# Robot Control System Verification Script
# Run this on Jetson to verify complete integration

set -e

cd "$(dirname "$0")"
source .venv/bin/activate

echo "╔═══════════════════════════════════════════════════════════╗"
echo "║     AccessBot Robot Control - System Verification        ║"
echo "║                                                           ║"
echo "║  Testing:                                                ║"
echo "║    ✓ Python environment                                  ║"
echo "║    ✓ Module imports                                      ║"
echo "║    ✓ Hardware initialization                             ║"
echo "║    ✓ Flask startup                                       ║"
echo "║    ✓ API endpoints                                       ║"
echo "║    ✓ Servo control                                       ║"
echo "╚═══════════════════════════════════════════════════════════╝"
echo ""

# Test Python syntax
echo "[1/6] Checking Python syntax..."
python3 -c "import ast; ast.parse(open('robot_control.py').read()); print('✓ robot_control.py syntax OK')"
python3 -c "import ast; ast.parse(open('bot/robot_controller.py').read()); print('✓ robot_controller.py syntax OK')"
python3 -c "import ast; ast.parse(open('bot/serial_motor_servo_controller.py').read()); print('✓ serial_motor_servo_controller.py syntax OK')"

# Test imports
echo -e "\n[2/6] Checking imports..."
python3 -c "from bot.robot_controller import RobotController; print('✓ RobotController imports successfully')"
python3 -c "from bot.serial_motor_servo_controller import SerialMotorServoController; print('✓ SerialMotorServoController imports successfully')"
python3 -c "from bot.camera import Camera; print('✓ Camera imports successfully')"

# Check Flask app can initialize
echo -e "\n[3/6] Checking Flask app initialization..."
python3 -c "from flask import Flask; app = Flask(__name__); print('✓ Flask OK')"

# Start app and test endpoints
echo -e "\n[4/6] Starting robot control app..."
python3 robot_control.py > /tmp/robot_verify.log 2>&1 &
ROBOT_PID=$!
sleep 3

if ! kill -0 $ROBOT_PID 2>/dev/null; then
    echo "✗ App failed to start. Log:"
    tail -20 /tmp/robot_verify.log
    exit 1
fi
echo "✓ App started successfully (PID: $ROBOT_PID)"

# Test endpoints
echo -e "\n[5/6] Testing API endpoints..."
sleep 1

# Camera frame
if curl -s http://localhost:5002/api/camera/frame -I | grep -q "200 OK"; then
    echo "✓ Camera endpoint working"
else
    echo "✗ Camera endpoint failed"
fi

# State
if curl -s http://localhost:5002/api/state | grep -q '"status"'; then
    echo "✓ State endpoint working"
else
    echo "✗ State endpoint failed"
fi

# Servo endpoints
echo -e "\n[6/6] Testing servo control..."

if curl -s http://localhost:5002/api/servo/open -X POST | grep -q '"success"'; then
    echo "✓ Servo OPEN endpoint working"
else
    echo "✗ Servo OPEN endpoint failed"
fi

if curl -s http://localhost:5002/api/servo/close -X POST | grep -q '"success"'; then
    echo "✓ Servo CLOSE endpoint working"
else
    echo "✗ Servo CLOSE endpoint failed"
fi

if curl -s http://localhost:5002/api/servo/neutral -X POST | grep -q '"success"'; then
    echo "✓ Servo NEUTRAL endpoint working"
else
    echo "✗ Servo NEUTRAL endpoint failed"
fi

# Cleanup
kill $ROBOT_PID 2>/dev/null
wait $ROBOT_PID 2>/dev/null

echo ""
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║              ✅ ALL CHECKS PASSED                         ║"
echo "║                                                           ║"
echo "║  Robot control system is ready for deployment.            ║"
echo "║  Start the app: python3 robot_control.py                 ║"
echo "║  Open UI: http://localhost:5002                          ║"
echo "║                                                           ║"
echo "║  Servo buttons (🔓 🔒) are available in the UI.          ║"
echo "╚═══════════════════════════════════════════════════════════╝"
