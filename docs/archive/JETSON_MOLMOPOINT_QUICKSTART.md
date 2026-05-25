# MolmoPoint on Jetson - Quick Start

**Endpoint**: `https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run`  
**Latency**: 1.7-2.0 seconds per object

## Test It

```bash
ssh jetson@10.0.0.193
cd ~/porch-patrol

python3 << 'EOF'
from bot.retrieval import retrieve_object
import cv2
import numpy as np

# Load image (camera or file)
frame = cv2.imread("data/test_images/RX_Bottle.jpg")

# Get grasp point for object
result = retrieve_object("prescription bottle", frame)

print(f"Grasp at: {result.grasp_point}")
print(f"Confidence: {result.confidence}")
print(f"Distance: {result.distance_cm} cm")
print(f"Angle: {result.approach_angle_deg}°")
EOF
```

## Expected Output

```
Grasp at: (485, 606)
Confidence: 0.85
Distance: 35 cm
Angle: 12.5°
```

## Use in Robot Code

```python
from bot.retrieval import retrieve_object
from bot.motor_controller import MotorController

# Capture frame
frame = camera.capture_rgb()

# Find grasp point
result = retrieve_object("mug", frame)

# Navigate to object
motors.move_to(result.grasp_point)

# Execute grasp
servo.grip(result.bounding_box)
```

## Troubleshooting

### "No points extracted"
- Check endpoint URL is correct
- Verify object_type is spelled correctly
- Ensure image is clear and has good lighting

### "Connection refused"
- Verify Modal endpoint is deployed: `https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run`
- Check Jetson has internet access
- Check firewall allows outbound HTTPS

### "Grasp point out of bounds"
- Check image dimensions in response
- Verify _validate_point() in retrieval.py catches this
- This should not happen - report if you see it

## Objects Tested

✅ prescription bottle (960x1280)  
✅ mug (5712x4284)  

Try these or any similar object:
- remote control
- coffee mug
- water bottle
- book
- phone

## Performance

| Task | Time |
|------|------|
| Modal inference | ~1.7-2.0s |
| Network roundtrip | ~0.3s |
| Depth sampling | <0.1s |
| **Total** | **~2-2.5s** |

First call is ~5-6s (model warmup), subsequent calls are 2-3s.

## Next Phase

Once verified:
1. Wire grasp_point to motor controller
2. Test navigation to object
3. Test gripper activation
4. Measure end-to-end timing with motors

---

**Status**: Ready for integration  
**Date**: May 24, 2026
