# Molmo-7B-D Integration for AccessBot

**STATUS:** ✅ Fully deployed and validated (May 21, 2026)

AI2-first inference architecture using **Molmo-7B-D-0924** (classification) + **Molmo2-ER** (grasp planning) on Modal.
Claude Opus 4.1 is deprecated and only used as fallback if Molmo fails.

**Performance Summary:**
- **Cold start:** 255s (model loading + inference)
- **Warm start:** 60-62s per image
- **Confidence:** 0.85 (target >0.70) ✅
- **Endpoint:** https://brendanworks--molmo-7b-d-api-api.modal.run

## Quick Start

### 1. Deploy to Modal (if not already done)

```bash
# Ensure you're authenticated with Modal
modal token set --token-id XXX

# Deploy the Molmo classifier
modal deploy backend/molmo_1b_final.py

# Note the endpoint URL (displayed in output):
# https://yourname--molmo-1b-final-api.modal.run
```

### 2. Configure Environment Variables

Add to your `.env` file:

```bash
# REQUIRED: Molmo-7B-D classifier endpoint (PRIMARY)
MOLMO_CLASSIFIER_ENDPOINT=https://yourname--molmo-1b-final-api.modal.run

# REQUIRED: Molmo2-ER grasp planning endpoint
DROPPED_OBJECT_ENDPOINT=https://yourname--dropped-object-endpoint.modal.run

# OPTIONAL: Polling configuration (has sensible defaults)
MOLMO_POLL_TIMEOUT=600      # 10 minutes (for cold start)
MOLMO_POLL_INTERVAL=2       # 2 seconds between status checks

# DEPRECATED: Claude fallback (only used if Molmo fails)
# ANTHROPIC_API_KEY=sk-ant-... (optional, for fallback only)
```

### 3. Test the Integration

```bash
# Test full pipeline (Molmo-7B-D PRIMARY + Molmo2-ER grasp, ~70-280s)
python3 -m bot.test_molmo_integration data/test_images/Mug.jpg

# Test with verbose output
python3 -m bot.test_molmo_integration data/test_images/Mug.jpg --verbose

# Test Molmo classifier only (Stage 1, no grasp planning)
python3 -m bot.test_molmo_integration data/test_images/Mug.jpg --molmo-only
```

## Architecture

### Inference Strategy (AI2-First)

The `DroppedObjectClient` uses Molmo-7B-D (AI2) as primary, with Claude as deprecated fallback:

#### Primary: Molmo-7B-D (AI2)
- **Speed**: 60-270 seconds (cold start ~270s, warm ~60s)
- **Best for**: Production, detailed reasoning, spatial understanding
- **Use**: `client.classify_and_grasp(image_bytes)` (default)
- **Model**: [allenai/Molmo-7B-D-0924](https://huggingface.co/allenai/Molmo-7B-D-0924) on HuggingFace

#### Fallback: Claude Opus 4.1 (DEPRECATED)
- **Speed**: 2-3 seconds per image
- **Use case**: Only if Molmo fails (set `use_claude_fallback=True`)
- **Use**: Automatic fallback, or `client.classify_and_grasp(image_bytes, use_molmo_classifier=False)`
- **Status**: Deprecated, will be removed in future versions

### Pipeline Stages (AI2-First)

```
Primary Pipeline (Molmo-7B-D, AI2):
┌──────────────────────────────────────┐
│ Stage 0: AprilTag Detection (<100ms) │
│ → Fast pose extraction (if tags found)
└──────────────┬───────────────────────┘
               │ (if no tags, continue)
┌──────────────▼───────────────────────┐
│ Stage 1: Molmo-7B-D (60-270s, AI2)   │
│ → Object identification + context    │
│ → Spatial reasoning + obstacles      │
└──────────────┬───────────────────────┘
               │
┌──────────────▼───────────────────────┐
│ Stage 2: Molmo2-ER Grasp (10-11s)    │
│ → Detailed grasp strategy (AI2)      │
└──────────────────────────────────────┘
   Total: ~70-280s (cold to warm)

Fallback (Claude, DEPRECATED):
Auto-activated if Molmo fails:
┌──────────────────────────────────┐
│ Stage 1: Claude Vision (2-3s)    │
│ → Basic object identification    │
└──────────────┬──────────────────┘
               │
┌──────────────▼──────────────────┐
│ Stage 2: Molmo2-ER Grasp (10s)  │
│ → Grasp strategy                │
└──────────────────────────────────┘
   Total: ~13-15s (fallback only)
```

## API Interface

### Submit Image for Classification (Molmo-7B-D Primary)

```python
from bot.inference_client import DroppedObjectClient

client = DroppedObjectClient()

# Primary (AI2, Molmo-7B-D - default, ~70-280s)
result = client.classify_and_grasp(image_bytes)

# Fallback Options (DEPRECATED)
# To disable Claude fallback if Molmo fails:
result = client.classify_and_grasp(image_bytes, use_claude_fallback=False)

# Force Claude only (NOT RECOMMENDED):
result = client.classify_and_grasp(image_bytes, use_molmo_classifier=False)

# Check which classifier was used:
print(f"Classifier: {result.source}")  # 'molmo', 'claude', or 'apriltag'
print(f"Object: {result.object_type}")
print(f"Confidence: {result.confidence:.2f}")
print(f"Reasoning: {result.reasoning}")
print(f"Latency: {result.latency_ms}ms")
```

### Molmo Job Polling (Internal)

The client automatically handles the Modal async polling pattern:

```
POST /api/classify
├─ Request: {"image_base64": "..."}
└─ Response: {"status": "queued", "job_id": "uuid-1234"}
   
GET /api/classify/uuid-1234 (poll)
├─ Response: {"status": "running", "started_at": 1234567890}
├─ Response: {"status": "running", "started_at": 1234567890}
└─ Response: {"status": "complete", "result": {...}}
```

## Performance Characteristics (Verified May 21, 2026)

### Timing Breakdown

**Cold Start (first call):**
- Model loading: ~47.5s
- Processor loading: ~1.6s
- Image decode: ~0.1s
- Inference: ~9.7s
- Polling overhead: ~194s (container startup + other)
- **Total: ~255s (4 minutes 15 seconds)**

**Warm Start (subsequent calls):**
- Model already loaded (0s)
- Processor already loaded (0s)
- Image decode: ~0.1s
- Inference: ~9.6-9.7s
- Polling overhead: ~50s
- **Total: ~60-62s (1 minute)**

**Example Test Results (May 21, 2026):**
| Test | Image | Latency | Server | Confidence | Notes |
|------|-------|---------|--------|------------|-------|
| WARMUP | Mug.jpg | 255.2s | 241.0s | 0.85 | Cold start (modal container boot) |
| TEST 1 | Mug.jpg | 62.4s | 59.5s | 0.85 | Warm start (model cached) |
| TEST 2 | Bottle.jpg | 60.0s | 57.8s | 0.85 | Warm stability verified |

### Memory Requirements

- **Modal A100-40GB**: Sufficient with `torch.bfloat16` quantization
- **VRAM breakdown**:
  - Model: ~25-28 GB
  - Inputs/outputs: ~2-3 GB
  - Reserve: ~8-10 GB
- **dtype handling:** All image tensors auto-cast to bfloat16 to match model

## Demo Preparation (June 4, AI2)

### Best Practice for Live Demo (Molmo-7B-D First)

1. **Warm the Molmo model before starting** (CRITICAL)
   - Run one classification 5-10 minutes before demo start
   - Avoids ~270s cold-start latency during live presentation
   - Use: `result = client.classify_and_grasp(image_bytes)`
   - After warmup, subsequent calls: ~60-80s

2. **During demo: Show Molmo results**
   - Primary pipeline is Molmo-7B-D (AI2)
   - Use: `result = client.classify_and_grasp(image_bytes)`  (default)
   - Latency: ~60-80s (if pre-warmed)
   - Emphasize detailed spatial reasoning from Molmo

3. **Fallback strategy (if Molmo fails)**
   - Claude will auto-activate if Molmo fails
   - Shows graceful degradation to fast fallback (~2-3s)
   - Communicates AI2 + Anthropic partnership

4. **Test connectivity**
   ```bash
   # Verify both endpoints are reachable
   curl https://yourname--molmo-1b-final-api.modal.run/health
   curl https://yourname--dropped-object-endpoint.modal.run/health
   # Both should return: {"ok": true}
   ```

## Troubleshooting

### "MOLMO_CLASSIFIER_ENDPOINT not configured"

**Cause**: Environment variable not set.

**Fix**:
```bash
# Check current value
echo $MOLMO_CLASSIFIER_ENDPOINT

# Set it
export MOLMO_CLASSIFIER_ENDPOINT=https://yourname--molmo-1b-final-api.modal.run

# Or add to .env file
echo "MOLMO_CLASSIFIER_ENDPOINT=https://..." >> .env
source .env
```

### Polling Timeout (>600s)

**Cause**: Model taking longer than expected to process.

**Fix**:
- Check Modal dashboard for GPU availability
- Increase `MOLMO_POLL_TIMEOUT` if needed
- Warm the model with a dummy request first

### "Job not found" in poll response

**Cause**: Job store lost (Modal container restart).

**Fix**:
- This is expected after Modal redeploy
- Resubmit the image; a new job will be created

### Connection refused to endpoint

**Cause**: Endpoint URL is wrong or Modal app isn't running.

**Fix**:
```bash
# Verify endpoint is live
curl -s https://yourname--molmo-1b-final-api.modal.run/health | jq .

# Redeploy if needed
modal deploy backend/molmo_1b_final.py
```

## Code Changes Summary

### New Methods in `DroppedObjectClient`

- `classify_and_grasp(..., use_molmo_classifier=bool)` - Choose classifier
- `_stage1_classify_molmo(image_b64)` - Molmo classification with polling
- `_poll_for_molmo_job(job_id)` - Async job polling logic

### Configuration

Added to `bot/config.py`:
- `molmo_classifier_endpoint_url` - Endpoint URL
- `molmo_poll_timeout_sec` - Poll timeout
- `molmo_poll_interval_sec` - Poll interval

### Environment Variables

- `MOLMO_CLASSIFIER_ENDPOINT` - Required to use Molmo
- `MOLMO_POLL_TIMEOUT` - Optional (default: 600s)
- `MOLMO_POLL_INTERVAL` - Optional (default: 2s)

## Next Steps

1. **Test on Jetson**: Run inference pipeline on actual hardware
   ```bash
   python3 -m bot.test_molmo_integration data/test_images/Mug.jpg
   ```

2. **Warmup before demo**: Pre-run one classification 5-10 min before June 4
   - Reduces perceived latency from 270s (cold) to 60-80s (warm)
   - Commands to warmup:
     ```python
     client = DroppedObjectClient()
     result = client.classify_and_grasp(b"warm-up-image")
     ```

3. **Deprecate Claude fully** (post-demo):
   - Remove Claude API key requirement
   - Remove `use_claude_fallback` parameter
   - Keep fallback only as hidden safety net

4. **Production monitoring** (ongoing):
   - Track Molmo vs Claude usage (expect >99% Molmo)
   - Monitor latency metrics (target: 60-90s warm)
   - Alert if Claude fallback triggered (indicates issues)

## References

- Modal docs: https://modal.com/docs
- Molmo model: https://huggingface.co/allenai/Molmo-7B-D-0924
- AccessBot inference pipeline: `/Users/brendanworks/porch-patrol/bot/inference_client.py`
