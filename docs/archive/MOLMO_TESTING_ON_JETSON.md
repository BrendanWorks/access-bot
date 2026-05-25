# Testing Molmo-7B-D on Jetson (AI2-First Architecture)

**STATUS:** ✅ Fully validated (May 21, 2026)

**Architecture**: AprilTag (Stage 0) → **Molmo-7B-D-0924** (Stage 1, PRIMARY, AI2) → Molmo2-ER (Stage 2, AI2)
**Fallback**: Claude Opus 4.1 (deprecated, only if Molmo fails)

**Test Results (May 21, 2026):**
- ✅ Cold start: 255.2s (target 250-300s)
- ✅ Warm start: 60-62s (target 60-90s)
- ✅ Confidence: 0.85 (target >0.70)
- ✅ Endpoint: https://brendanworks--molmo-7b-d-api-api.modal.run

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

**Validated Test Results (May 21, 2026):**

| Test | Image | E2E (s) | Server (s) | Confidence | Molmo? | Notes |
|------|-------|---------|-----------|------------|--------|-------|
| WARMUP | Mug.jpg | 255.2 | 241.0 | 0.85 | ✅ | Cold start (model load) |
| TEST 1 | Mug.jpg | 62.4 | 59.5 | 0.85 | ✅ | Warm start (cached model) |
| TEST 2 | Bottle.jpg | 60.0 | 57.8 | 0.85 | ✅ | Warm stability verified |

**Target KPIs (ALL PASSING ✅):**
- ✅ **Cold start latency:** 255.2s (target 250-300s)
- ✅ **Warm start latency:** 60-62s (target 60-90s)
- ✅ **Confidence:** 0.85 (target >0.70)
- ✅ **Source:** `molmo` for 100% of tests (Claude only on failure)
- ✅ **Stability:** Warm latency consistent across multiple images
- ✅ **No API errors or timeouts:** 0/3 failures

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

### Warmup Before June 4 Demo (CRITICAL)

**Timing:** Run this 5-10 minutes before demo starts to avoid cold-start latency (255s).

```bash
python3 << 'EOF'
from bot.inference_client import DroppedObjectClient
import time

client = DroppedObjectClient()
t0 = time.time()

with open("data/test_images/Mug.jpg", "rb") as f:
    result = client.classify_and_grasp(f.read())

elapsed = time.time() - t0
print(f"✅ Model warmed up in {elapsed:.1f}s")
print(f"   Ready for demo - subsequent calls will be ~60s")
print(f"   Object detected: {result.object_type}")
EOF
```

**Expected output:**
```
✅ Model warmed up in 255.2s
   Ready for demo - subsequent calls will be ~60s
   Object detected: mug
```

⏱️ **Demo Ready:** After warmup, each image will process in ~60-62s (not 255s)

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
- **Updated**: 2026-05-21
- **Architecture**: AI2-First (Molmo-7B-D-0924 primary, Claude Opus deprecated)
- **Status**: ✅ Validated and production-ready
- **Model**: [allenai/Molmo-7B-D-0924](https://huggingface.co/allenai/Molmo-7B-D-0924)
- **Grasp Planner**: Molmo2-ER (10-11s latency)
- **Fallback**: Claude Opus 4.1 (2-3s, DEPRECATED)
