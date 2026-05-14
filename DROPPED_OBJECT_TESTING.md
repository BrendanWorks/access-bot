# Dropped Object Detection Testing Guide

## Overview
The Modal endpoint now supports a new `dropped_object_endpoint` that analyzes floor/surface images to help a mobile robot retrieve dropped objects.

**Changes made:**
- Added `DROPPED_OBJECT_PROMPT` to `modal_app/prompts.py` with 5-step analysis (object ID → location → surface → grasp strategy → confidence)
- Added `parse_dropped_object_response()` parser and `DroppedObjectDetection` dataclass to `modal_app/classifier.py`
- Added `/dropped-object` HTTP endpoint to `modal_app/inference.py`
- Added test script `test_dropped_object.py` for local and deployed testing

## Expected JSON Response

```json
{
  "object_type": "keys|phone|prescription_bottle|pen|glasses|wallet|other",
  "object_description": "detailed visual description (color, size, material, orientation)",
  "location": "position relative to landmarks + estimated distance (2ft, 5ft, across room?)",
  "surface_type": "tile|carpet|hardwood|concrete|other",
  "obstacles": "description of blocking objects or clutter",
  "grasp_point": "where gripper should approach from (e.g., 'top pinch grip on bottle cap')",
  "confidence": 0.0-1.0,
  "reasoning": "why this confidence based on visibility, accessibility, graspability"
}
```

## Testing Checklist

### Quick Local Test
```bash
cd /Users/brendanworks/porch-patrol

# Test with porch security (original)
modal run modal_app/inference.py::main --image-path path/to/image.jpg

# Test with dropped object detection
modal run modal_app/inference.py::main --image-path path/to/image.jpg --mode dropped-object
```

### Stage Dropped Objects This Weekend

**Vary three dimensions:**

#### 1. **Distance from Camera**
- [ ] 2 feet (close, clear)
- [ ] 5 feet (medium distance)
- [ ] 8+ feet (far side of room)

#### 2. **Surface Type**
- [ ] Hardwood floor
- [ ] Carpet
- [ ] Tile
- [ ] Concrete (if you have it)

#### 3. **Lighting Conditions**
- [ ] Natural daylight
- [ ] Artificial indoor light
- [ ] Mixed/shadows
- [ ] Low light

#### 4. **Object Types** (Priority order)
Test each of these at different distances:
1. **Prescription bottle** (common, varied sizes)
2. **Keys** (small, reflective)
3. **Phone** (medium, rectangular)
4. **Pen** (thin, easily hidden)
5. **Glasses** (delicate, can be obscured)
6. **Wallet** (flat, can blend with floor)
7. **Other household items**

#### 5. **Obstacle Scenarios**
- [ ] Clear path to object (high confidence baseline)
- [ ] Partially hidden (under furniture, couch leg)
- [ ] Surrounded by clutter (shoes, papers)
- [ ] Blocked from one direction (table leg in the way)
- [ ] Mixed obstacles (clutter + partial hiding)

### Evaluation Criteria

For each test, record:

| Image | Object | Distance | Surface | Obstacles | Predicted Type | Predicted Distance | Grasp Point Quality | Confidence | Pass? |
|-------|--------|----------|---------|-----------|-----------------|-------------------|---------------------|-----------|-------|
| phone_2ft_carpet.jpg | phone | 2ft | carpet | none | phone | 2ft | ✓ top center | 0.95 | ✓ |
| keys_5ft_hardwood.jpg | keys | 5ft | hardwood | partial (table leg) | keys | 5-6ft | ✓ keychain pinch | 0.75 | ✓ |

**Key metrics:**
- **Object identification accuracy**: Does it correctly identify the object type?
- **Distance estimation**: Within ~1 foot?
- **Grasp point reasoning**: Does the suggested approach make physical sense?
- **Confidence calibration**: High confidence (>0.8) when clear & accessible? Lower when cluttered/hidden?

### Testing Commands

#### Local Testing (no deploy needed)
```bash
# Single image test
python test_dropped_object.py path/to/image.jpg --local

# Batch test
for img in samples/dropped_objects/*.jpg; do
  echo "Testing: $img"
  python test_dropped_object.py "$img" --local
done
```

#### Deployed Testing (after `modal deploy`)
```bash
# Set endpoint
export DROPPED_OBJECT_ENDPOINT=https://<account>--porch-patrol-inference.modal.run

# Test
python test_dropped_object.py path/to/image.jpg

# Or specify in command
python test_dropped_object.py path/to/image.jpg --endpoint https://...modal.run
```

## Known Limitations

From the porch-patrol handoff, Molmo2-ER-4B has these failure modes:

1. **Crouched/bird's-eye perspective** — if camera is very high or very low, detection may fail
2. **Specular highlights** on shiny objects (glass bottles, keys) can cause confusion
3. **Very small objects** at distance (pen on a 20ft floor) may be misidentified
4. **Dense clutter** scenarios can lead to hallucinated obstacles
5. **Surface texture confusion** — reflective tile can be confused with other surfaces

**Workaround:** Avoid testing in these edge cases initially. Focus on normal home heights (1–6 feet) and moderate clutter.

## What Success Looks Like

- Object identification: **>85% accuracy** on visible, clear objects
- Distance: **Within ~2 feet** of true distance (loose tolerance for far objects)
- Grasp points: **Physically sensible** — no floating grippers, approaches from reachable angles
- Confidence: **Well-calibrated** — high when object is clear, lower when partially hidden/cluttered
- Latency: **<5s per image** on A100-40GB (should be ~2–3s)

## Integration Notes

The endpoint is backward-compatible:
- Old `/porch_endpoint` is unchanged — still does threat assessment
- New `/dropped_object_endpoint` is separate — uses the dropped-object prompt
- Both endpoints use the same model and infrastructure

To switch between tasks in your bot, just:
```python
# Porch security
response = requests.post(
    f"{ENDPOINT}/porch_endpoint",
    json={"image_b64": image_b64}
)

# Dropped object detection
response = requests.post(
    f"{ENDPOINT}/dropped_object_endpoint",
    json={"image_b64": image_b64}
)
```

## Deployment

Deploy the updated Modal app:
```bash
modal deploy modal_app/inference.py
```

This adds the new endpoint without touching the existing porch security functionality.

## Feedback

Record your test results in a CSV or spreadsheet with columns:
- Image filename
- Object type (ground truth)
- Distance (actual)
- Predicted type
- Predicted distance
- Grasp quality (yes/no)
- Confidence score
- Notes (lighting, obstacles, etc.)

This data will help identify which scenarios need prompt refinement.
