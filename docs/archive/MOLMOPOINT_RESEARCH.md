# MolmoPoint Integration Research

**Status**: Testing - empty responses from Modal endpoint

## What We Know

### Model Exists
- Model: `allenai/MolmoPoint-8B` (confirmed on HuggingFace)
- Downloads: 2,378
- License: Apache 2.0
- Pipeline: image-text-to-text

### Official Usage Pattern
From [allenai/MolmoPoint-8B](https://huggingface.co/allenai/MolmoPoint-8B):

```python
# 1. Load model
model = AutoModelForImageTextToText.from_pretrained(
    "allenai/MolmoPoint-8B",
    trust_remote_code=True,
    dtype="auto",
    device_map="auto",
)

processor = AutoProcessor.from_pretrained(
    "allenai/MolmoPoint-8B",
    trust_remote_code=True,
    padding_side="left",
)

# 2. Request pointing metadata
inputs = processor.apply_chat_template(
    messages,
    tokenize=True,
    add_generation_prompt=True,
    return_tensors="pt",
    return_dict=True,
    padding=True,
    return_pointing_metadata=True  # ← CRITICAL
)
metadata = inputs.pop("metadata")

# 3. Generate with logits processor
with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    output = model.generate(
        **inputs,
        logits_processor=model.build_logit_processor_from_inputs(inputs),  # ← CRITICAL
        max_new_tokens=200
    )

# 4. Extract coordinates
generated_tokens = output[:, inputs["input_ids"].size(1):]  # ← NOT output[0, ...]
generated_text = processor.post_process_image_text_to_text(
    generated_tokens,
    skip_special_tokens=False,  # ← CRITICAL: Keep special tokens
    clean_up_tokenization_spaces=False
)
points = model.extract_image_points(
    generated_text,
    metadata["token_pooling"],
    metadata["subpatch_mapping"],
    metadata["image_sizes"]
)
# Returns: [[object_id, image_num, x, y], ...]
```

### Current Implementation Status

**Modal code (inference.py):**
- ✅ Model loading: `allenai/MolmoPoint-8B`
- ✅ Metadata request: `return_pointing_metadata=True`
- ✅ Logits processor: `build_logit_processor_from_inputs()`
- ✅ Token extraction: `output[:, inputs["input_ids"].size(1):]` (fixed)
- ✅ Special tokens preserved: `skip_special_tokens=False`
- ✅ Point extraction: `extract_image_points()`

**Prompt:**
- ✅ Explicit pointing request: "TASK: Point to exactly where..."
- ✅ Spatial language: "point to", "bounding box"
- ❓ Maybe too verbose? Original example is shorter

## Current Issue

**Symptom**: Empty `raw_response` from Modal endpoint
- Test image: `data/test_images/RX_Bottle.jpg`
- Object type: "prescription bottle"
- Response: `points=[], raw_response="", confidence=0.0`
- Latency: 8-9 seconds (model is responding, just returning nothing)

**Tested Prompts** (all returned empty):
1. Verbose: "You are analyzing an image to help a robot grasp a dropped object..." (19 lines)
2. Medium: "TASK: Point to exactly where the robot should grasp..." (10 lines)
3. Simple: "Point to the [OBJECT_TYPE]." (1 line - matching HF official example)

**Root Cause**: Unknown - Silent Exception
- Model checkpoint exists on HuggingFace (confirmed: 2,378 downloads)
- Code matches official example from model card
- Latency 8-9s suggests modal inference is running (not hanging)
- But exception is being caught and hidden

**What's Happening**:
1. request comes in ✅
2. image is decoded ✅
3. prompt is prepared with correct [OBJECT_TYPE] replacement ✅
4. return_pointing_metadata=True is set ✅
5. model.generate() is called with logits_processor ✅
6. post_process_image_text_to_text() returns empty string ❌
7. extract_image_points() never gets called because text is empty

**Likely Cause**: Either:
1. Model not generating output (generate returns only prompt tokens)
2. Exception in model methods (silently caught in try/except)
3. Model file doesn't actually exist or is corrupted
4. transformers==4.57.1 compatibility issue with MolmoPoint

## Recommended Path Forward

**Status**: MolmoPoint is not generating output via Modal (root cause unclear, likely silent exception)

### OPTION A: Revert to Molmo2-ER Text-Based Grasp (Low Risk, Works Now)
Molmo2-ER is already integrated and working. It generates text descriptions of grasp points:

```python
# Current: Get full reasoning output
DROPPED_OBJECT_PROMPT = """
You are analyzing an image to help a mobile robot grasp a dropped object.

The object to retrieve: [OBJECT_TYPE]

STEP 1 - LOCATE THE OBJECT:
- Where is it on the floor/surface?
- What surface type?
- Estimated distance from camera?
- Any obstacles?

STEP 2 - ANALYZE THE OBJECT:
- Material?
- Most stable grip point?
- Fragile areas?
- Approach angle?

Respond in JSON:
{
  "object_type": "...",
  "location": "...",
  "grasp_point": "[x, y] or description",
  "confidence": 0.0-1.0
}
"""
```

**Pros**:
- ✅ Already working (tested with mug, bottle, etc.)
- ✅ Returns grasp strategy + reasoning
- ✅ Easy to parse JSON

**Cons**:
- ⚠️ Coordinates are text-based ("center", "handle"), not pixel coordinates
- ⚠️ Robot needs to interpret text descriptions
- ⚠️ Grasp point defaults to image center if not parsed correctly

### OPTION B: Debug MolmoPoint (High Effort, Potential Great Payoff)
Get MolmoPoint working for direct pixel coordinates:

**Steps**:
1. **Add exception output to Modal**: Print full traceback in response
   ```python
   except Exception as e:
       return {
           "error": str(e),
           "traceback": traceback.format_exc(),
           ...
       }
   ```

2. **Check transformers version**: 
   - Model card recommends: `transformers==4.57.1`
   - Modal image has: (need to verify in modal_app/inference.py)
   - Possible version mismatch?

3. **Test with different model**:
   - Try `allenai/MolmoPoint-GUI-8B` (UI-focused variant)
   - Or `allenai/MolmoPoint-Vid-4B` (video variant, if different implementation)

4. **Request Modal logs**:
   - Can we access container stderr/stdout?
   - Model might be printing errors we're not seeing

### OPTION C: Hybrid Approach (Recommended)
1. **Keep Molmo2-ER** for grasp strategy (text-based, working)
2. **Use bounding box estimation** from object location parsing
3. **Treat image center as fallback** if coordinates can't be extracted
4. **Mark as TODO** for future MolmoPoint integration once debugged

## Recommendation

Given that:
- We have ~24 hours before Jetson demo
- Molmo2-ER is working and tested
- MolmoPoint debugging is blocked without better error output or local testing

**Suggestion**: Use Option C (Hybrid) for demo readiness:
1. Keep Molmo2-ER text-based grasp working ✅
2. Robot interprets text descriptions (e.g., "handle grip from the side")
3. Use Molmo2-ER's location field to estimate bounding box
4. Future work: Debug MolmoPoint when we have GPU environment for testing

This unblocks the robot integration while leaving MolmoPoint on the backlog.

## Decision Point

**If we have local GPU:** Test the official example locally first, then port to Modal.

**If not:** 
1. Try simpler prompts (minimal risk)
2. Check Modal logs more carefully for hidden exceptions
3. Consider using Molmo2-ER for grasp planning instead (already working)
4. Fall back to text-based coordinates if pointing tokens don't generate

## References

- Model Card: https://huggingface.co/allenai/MolmoPoint-8B
- Official Example: https://huggingface.co/allenai/MolmoPoint-8B (README tab)
- Modal Docs: https://modal.com/docs
- Current Modal Code: `/Users/brendanworks/porch-patrol/modal_app/inference.py`
- Test Images: `/Users/brendanworks/porch-patrol/data/test_images/`

## What Would Solving This Enable

Once MolmoPoint works:
- ✅ Direct pixel coordinates for object grasp points
- ✅ Bounding boxes from multiple points
- ✅ No need for JSON parsing from text
- ✅ Grasp point on actual object, not image center
- ✅ Ready for robot integration

Without MolmoPoint:
- ⚠️ Fall back to Molmo2-ER (text-based grasp strategy)
- ⚠️ No direct coordinates, must parse text descriptions
- ⚠️ Grasp point might default to image center
- ⚠️ Robot needs additional logic to extract coordinates from text
