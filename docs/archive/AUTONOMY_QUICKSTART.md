# AccessBot Autonomy Quick Start

Get the state machine running on Jetson Orin Nano in 5 minutes.

## Prerequisites

- Jetson Orin Nano (4GB) with JetPack 5.1.2+
- Python 3.8+
- Dependencies: `pip install -r requirements.txt`
- Environment variables:
  ```bash
  export ANTHROPIC_API_KEY="sk-ant-..."
  export DROPPED_OBJECT_ENDPOINT="https://..."
  ```

## Files Created

- **`bot/autonomy.py`** — State machine (8 states, sensor integration, depth-feedback motor control)
- **`bot/grasp_executor.py`** — Grasp logic (angle parsing, depth comparison)
- **`scripts/test_autonomy_mock.py`** — End-to-end mock test (full sequence, all states)
- **`scripts/test_autonomy_local.py`** — Logic tests only (grasp executor functions)
- **`AUTONOMY_README.md`** — Full documentation
- **`DEMO_QUICK_REFERENCE.md`** — Demo checklist and troubleshooting

## Step 1: Test in Mock Mode (Laptop)

Verify full state machine logic without hardware:

```bash
cd /Users/brendanworks/porch-patrol
python3 scripts/test_autonomy_mock.py
```

Expected output:
```
✓ SEQUENCE COMPLETED SUCCESSFULLY
  Robot returned to IDLE after full retrieval cycle

[SUMMARY] State Transitions:
  1. scan            → approach       
  2. approach        → align          
  3. align           → grasp          
  4. grasp           → retreat        
  5. retreat         → drop           
```

## Step 2: Run on Jetson Hardware

Set up environment and run:

```bash
# SSH to Jetson
ssh jetson@<ip>

# Set API keys
export ANTHROPIC_API_KEY="sk-ant-..."
export DROPPED_OBJECT_ENDPOINT="https://..."

# Create simple run script
cat > /tmp/run_autonomy.py << 'EOF'
#!/usr/bin/env python3
import sys
import time
sys.path.insert(0, '/home/jetson/porch-patrol')

from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera
from bot.autonomy import AutonomyStateMachine, AutonomyState

print("🤖 AccessBot Autonomy - Demo Run")
print("=" * 60)

# Initialize hardware
print("\n[INIT] Initializing robot...")
robot = RobotController(verbose=True)

print("[INIT] Initializing inference client...")
inference = DroppedObjectClient()

print("[INIT] Initializing depth camera...")
depth_cam = DepthCamera()

print("[INIT] Creating state machine...")
sm = AutonomyStateMachine(
    robot_controller=robot,
    inference_client=inference,
    depth_camera=depth_cam,
    verbose=True,
)

# Run sequence
print("\n[RUN] Starting autonomous sequence...")
print("=" * 60)
sm.start()

step = 0
while sm.state not in (AutonomyState.IDLE, AutonomyState.ERROR):
    step += 1
    if step > 100:
        print("⚠️  Max steps reached")
        break
    
    sm.step()
    time.sleep(0.1)

print("\n" + "=" * 60)
print(f"[DONE] Final state: {sm.state.value}")
print("=" * 60)

sm.cleanup()
EOF

python3 /tmp/run_autonomy.py
```

## Step 3: Tune Parameters

Edit `bot/autonomy.py` for your scenario:

```python
APPROACH_TARGET_MM = 150          # Distance to stop at object
APPROACH_STEP_CM = 10             # How far to drive before re-detection
ALIGN_ANGLE_TOLERANCE = 10.0      # ±degrees tolerance
GRASP_SUCCESS_THRESHOLD_MM = 50   # Depth increase = success
RETREAT_DISTANCE_CM = 20          # How far to back up
```

## Step 4: Demo Video (8/10 Success Rate)

When autonomy is working reliably:

1. Place AprilTag-labeled object on floor
2. Run sequence 10 times
3. Record video of 8+ successful grasps
4. Film for presentation

Expected behavior:
```
✓ SCAN:    Detect AprilTag in <200ms
✓ APPROACH: Drive forward, stop at 150mm
✓ ALIGN:    Fine-tune angle (demo skips, assumes aligned)
✓ GRASP:    Servo sequence, gripper closes
✓ RETREAT:  Back up 20cm
✓ DROP:     Open gripper, release object
```

## Troubleshooting

### State machine gets stuck in SCAN
- Check inference client credentials (ANTHROPIC_API_KEY, DROPPED_OBJECT_ENDPOINT)
- Verify camera is connected and capturing frames
- Run in verbose mode to see error messages

### Robot doesn't move in APPROACH
- Check RobotController initialization: `robot.get_state()` should show `has_motors=True`
- Verify motor power and GPIO pins
- Check depth camera is working: `depth_cam._backend` should not be None

### Grasp fails to close gripper
- Check ServoController initialization: should show `[servo] GPIO initialized`
- Verify servo signal on oscilloscope (1-2ms pulse)
- Check gripper PWM pin is correct

### Depth readings are noisy or invalid
- Ensure adequate lighting (avoid direct sunlight on camera)
- Check camera lens for dirt/fog
- Verify depth wrapper is running: `depth_cam._process.poll()` should return None

## Next Steps

1. **Run 10 trials** on actual hardware, achieve 8/10 success
2. **Film demo video** (April 27 target)
3. **Collect logs** for post-demo analysis
4. **Document any tuning** made for this specific scenario
5. **(Future) Add real odometry** once encoders arrive

## Contact

Questions or issues? Check `AUTONOMY_README.md` for detailed state behavior and debugging tips.
