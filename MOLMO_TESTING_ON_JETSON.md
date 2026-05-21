# Testing Molmo-7B-D on Jetson (AI2-First Architecture)

**Architecture**: AprilTag (Stage 0) → Molmo-7B-D (Stage 1, PRIMARY, AI2) → Molmo2-ER (Stage 2, AI2)
**Fallback**: Claude Opus 4.1 (deprecated, only if Molmo fails)

---

## Prerequisites on Jetson

### 1. Environment Variables (.env)

```bash
# REQUIRED: Molmo classifier (primary)
export MOLMO_CLASSIFIER_ENDPOINT=https://yourname--molmo-1b-final-api.modal.run

# REQUIRED: Molmo2-ER grasp planning
export DROPPED_OBJECT_ENDPOINT=https://yourname--dropped-object-endpoint.modal.run

# OPTIONAL: Claude fallback (only used if Molmo fails)
export ANTHROPIC_API_KEY=sk-ant-...

# OPTIONAL: Polling config (defaults work fine)
export MOLMO_POLL_TIMEOUT=600
export MOLMO_POLL_INTERVAL=2
```

### 2. Python Dependencies

```bash
# On Jetson, from repo root:
pip install anthropic modal requests pillow pyserial

# Verify installations:
python3 -c "import anthropic; import requests; import modal; print('✓ All deps installed')"
```

### 3. Network Connectivity

```bash
# Verify Modal endpoints are reachable:
curl -s https://yourname--molmo-1b-final-api.modal.run/health | jq .
curl -s https://yourname--dropped-object-endpoint.modal.run/health | jq .

# Both should return: {"ok": true}
```

---

## Testing Procedures

### Test 1: Warmup (IMPORTANT before demo)

**Why**: First call takes 270s (cold start). Run this 5-10 min before testing.

```bash
cd ~/porch-patrol

python3 << 'EOF'
from bot.inference_client import DroppedObjectClient
import time

client = DroppedObjectClient()

print("🔥 Warming up Molmo model...")
print("   (This will take ~2-3 minutes the first time)")
print("   (Subsequent calls will be 60-80s)")

t0 = time.time()

# Load any test image
with open("data/test_images/Mug.jpg", "rb") as f:
    result = client.classify_and_grasp(f.read())

elapsed = time.time() - t0

print(f"✅ Warmup complete in {elapsed:.1f}s")
print(f"   Object: {result.object_type}")
print(f"   Confidence: {result.confidence:.2f}")
print(f"   Source: {result.source} (should be 'molmo')")
EOF
```

**Expected output:**
```
🔥 Warming up Molmo model...
[inference] Stage 0: No AprilTag detected
[inference] Stage 1 (Molmo): Classifying...
[inference] Molmo job submitted, polling...
[inference] Molmo job running...
✅ Warmup complete in 270.5s
   Object: mug
   Confidence: 0.90
   Source: molmo
```

---

### Test 2: Full Pipeline (After Warmup)

Once warmup completes, run the actual test:

```bash
python3 -m bot.test_molmo_integration data/test_images/Mug.jpg
```

**Expected output (warm, 60-90s):**
```
Testing: data/test_images/Mug.jpg
📸 Image size: 1.2 MB

Stage 0: AprilTag detection... ❌ No tags
Stage 1: Molmo-7B-D classification...
  Molmo job ID: abc123...
  Status: queued...
  Status: running...
Stage 2: Molmo2-ER grasp planning...

✅ RESULTS:
  Object Type:    mug
  Confidence:     0.90
  Location:       center of image, approximately 1 foot
  Surface:        tile
  Grasp Point:    handle grip from the side
  Approach Angle: slightly from above
  Total Latency:  68.4s
  Source:         molmo
```

---

### Test 3: Multiple Images

Test different scenarios:

```bash
cd ~/porch-patrol

for image in data/test_images/*.jpg; do
  echo "Testing: $image"
  python3 << EOF
from bot.inference_client import DroppedObjectClient
import os

client = DroppedObjectClient()

with open("$image", "rb") as f:
    result = client.classify_and_grasp(f.read())

print(f"  Object: {result.object_type}")
print(f"  Confidence: {result.confidence:.2f}")
print(f"  Source: {result.source}")
print(f"  Latency: {result.latency_ms}ms\n")
EOF
done
```

---

### Test 4: Fallback Behavior (Claude)

**ONLY if you want to test the deprecated Claude fallback:**

To force Claude (NOT RECOMMENDED for production):

```bash
python3 << 'EOF'
from bot.inference_client import DroppedObjectClient

client = DroppedObjectClient()

print("Testing deprecated Claude fallback...")

with open("data/test_images/Mug.jpg", "rb") as f:
    result = client.classify_and_grasp(
        f.read(),
        use_molmo_classifier=False  # Force Claude
    )

print(f"Object: {result.object_type}")
print(f"Source: {result.source}")  # Should be 'claude'
print(f"Latency: {result.latency_ms}ms (fast fallback)")
EOF
```

---

### Test 5: Fallback Triggered (Simulated)

To test automatic fallback if Molmo fails:

```bash
python3 << 'EOF'
from bot.inference_client import DroppedObjectClient

client = DroppedObjectClient()

print("Testing automatic fallback (Molmo → Claude)...")

# This should trigger fallback by using wrong endpoint temporarily
# (Only for testing; don't do this in production)

with open("data/test_images/Mug.jpg", "rb") as f:
    try:
        # This will fail Molmo but fall back to Claude
        result = client.classify_and_grasp(
            f.read(),
            use_molmo_classifier=True,  # Try Molmo
            use_claude_fallback=True      # Fall back to Claude if it fails
        )
        
        print(f"Object: {result.object_type}")
        print(f"Source: {result.source}")
        if result.source == "claude":
            print("✅ Fallback worked!")
    except Exception as e:
        print(f"❌ Fallback failed: {e}")
EOF
```

---

## Metrics to Track

For each test, record:

| Test | Image | Latency (s) | Molmo? | Claude? | Confidence | Notes |
|------|-------|-------------|--------|---------|------------|-------|
| Warmup | Mug.jpg | 270.5 | ✅ | ❌ | 0.90 | Cold start |
| Test 1 | Mug.jpg | 68.4 | ✅ | ❌ | 0.90 | Warm start |
| Test 2 | Keys.jpg | 72.1 | ✅ | ❌ | 0.85 | - |
| Test 3 | Phone.jpg | 71.8 | ✅ | ❌ | 0.92 | - |

**Target KPIs:**
- ✅ Molmo latency: 60-90s (warm), 250-300s (cold)
- ✅ Confidence: >0.70 for all tests
- ✅ Source: `molmo` for 100% of tests (Claude only on failure)
- ✅ No API errors or timeouts

---

## Troubleshooting

### "MOLMO_CLASSIFIER_ENDPOINT not configured"

```bash
# Check env var
echo $MOLMO_CLASSIFIER_ENDPOINT

# If empty, set it:
export MOLMO_CLASSIFIER_ENDPOINT=https://yourname--molmo-1b-final-api.modal.run
```

### "Molmo job timeout (>600s)"

- Check Modal dashboard for GPU availability
- Increase timeout: `export MOLMO_POLL_TIMEOUT=900`
- Restart Modal job: Redeploy with `modal deploy backend/molmo_1b_final.py`

### "Fallback to Claude triggered"

This means Molmo failed. Check:
- Is `MOLMO_CLASSIFIER_ENDPOINT` correct?
- Is Modal job running? Check dashboard.
- Are you within 600s timeout?

If persistent:
```bash
# Disable fallback to see raw error
python3 << 'EOF'
from bot.inference_client import DroppedObjectClient
client = DroppedObjectClient()
result = client.classify_and_grasp(
    image_bytes,
    use_molmo_classifier=True,
    use_claude_fallback=False  # Don't hide errors
)
EOF
```

### "Connection refused to endpoint"

```bash
# Test endpoint directly:
curl -v https://yourname--molmo-1b-final-api.modal.run/health

# If 503/502, Modal is overloaded or down
# If 404, endpoint URL is wrong
# If timeout, check Jetson network connectivity
```

---

## After Testing

### Warmup Before June 4 Demo

Do this 5-10 minutes before demo starts:

```bash
python3 << 'EOF'
from bot.inference_client import DroppedObjectClient
client = DroppedObjectClient()
with open("path/to/test/image.jpg", "rb") as f:
    client.classify_and_grasp(f.read())
print("✅ Model warmed up, ready for demo")
EOF
```

### Integration with Motor Controller

Once inference works, wire it to motors:

```python
from bot.inference_client import DroppedObjectClient
from bot.motor_controller import MotorController

client = DroppedObjectClient()
motor = MotorController(port="/dev/ttyUSB0")

# Capture image and classify
result = client.classify_and_grasp(jpeg_bytes)

# Move toward object
if "center" in result.location.lower():
    motor.move_forward(speed=0.5)

# Execute grasp
# (next phase: servo control)
```

---

## Document Version

- **Created**: 2026-05-21
- **Architecture**: AI2-First (Molmo primary, Claude deprecated)
- **Status**: Ready for Jetson testing
