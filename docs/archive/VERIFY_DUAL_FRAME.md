# Dual-Frame Inference Client - Verification Guide

## Overview
Two new modules have been created to fetch and process concurrent RGB+depth frames from the Flask /api/capture endpoint:

1. **bot/test_dual_frame_fetch.py** — Lightweight test (no API keys required)
2. **bot/dual_frame_inference_client.py** — Full inference client integration

## Quick Test (No API Keys)

Run this on the Jetson to verify frame fetching works:

```bash
python3 bot/test_dual_frame_fetch.py http://localhost:5000 3
```

**What it does:**
- Fetches 3 frames from Flask /api/capture endpoint
- Decodes hex-encoded color and depth frames
- Validates frame shapes and consistency
- Prints timing and sync gap metrics

**Expected success output:**
```
✓ Flask app is reachable (status 200)
✓ RGB:   shape=(480, 640, 3), dtype=uint8
✓ Depth: shape=(120, 160), dtype=uint16
✓ Successfully captured 3/3 frames
✓ RGB shapes consistent: (480, 640, 3)
✓ Depth shapes consistent: (120, 160)
```

## Full Inference Test (With API Key)

Once frame fetching works, test the full inference pipeline:

```bash
export ANTHROPIC_API_KEY="your-api-key"
python3 -c "
from bot.dual_frame_inference_client import test_dual_frame_capture
test_dual_frame_capture('http://localhost:5000', num_captures=3)
"
```

**What it does:**
- Initializes DualFrameInferenceClient
- Fetches frames from Flask app
- Validates RGB and depth shapes
- Reports timing and sync metrics

## Code Structure

### DualFrameInferenceClient
```python
client = DualFrameInferenceClient('http://localhost:5000')
rgb_frame, depth_frame, metadata = client.fetch_frames()
# Returns: (numpy BGR array, numpy uint16 array, dict with timestamps)
```

### Frame Decoding
Both RGB and depth frames are hex-encoded in the JSON response and automatically decoded:
- RGB: uint8, shape (480, 640, 3), BGR color order
- Depth: uint16, shape (120, 160), millimeter scale

## Expected Dimensions
- **RGB:** 640×480 pixels (from Astra Pro camera)
- **Depth:** 160×120 pixels (from Astra Pro depth sensor)
- **Sync gap:** Typically < 50ms

## Files Modified
- `app.py` — Initializes ConcurrentCapture at startup
- `concurrent_capture.py` — 30+ FPS RGB+depth capture (existing)

## Files Created
- `bot/dual_frame_inference_client.py` — Main inference client class
- `bot/test_dual_frame_fetch.py` — Frame fetch validation test

## Troubleshooting

### Connection refused
Flask app not running. Start it with:
```bash
python3 app.py
```

### JSON decode error
Check that Flask is serving `/api/capture` (not `/capture`). Update the test URL if needed.

### Shape mismatch
Expected: RGB (480, 640, 3), Depth (120, 160)  
If different, check that app.py is using ConcurrentCapture correctly.

### Sync gap > 100ms
Normal variation. Values > 200ms indicate timing issues. Check system load on Jetson.

## Next Steps
- Phase 2: Integrate depth frames into Modal inference (currently stored locally only)
- Phase 2: Implement depth upsampling from 160×120 to 640×480 for spatial fusion
