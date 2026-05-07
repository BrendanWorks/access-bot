# Phase 0 Baseline Results — 2026-05-06

**Stack:** transformers 4.57.1, torch 2.6.0, A100-40GB, dtype=bfloat16 (intent; actual loaded dtype unverified — possibly fp32 given memory usage)

**Prompt:** Default `THREAT_ASSESSMENT_PROMPT` from `modal_app/prompts.py`

## Results (4 images)

| Image | Predicted | Ground truth | Match? | Confidence | Latency (ms) |
|-------|-----------|--------------|--------|------------|--------------|
| 01_empty_porch_day | NORMAL | NORMAL | ✅ | HIGH | 3908 |
| 02_solicitor_with_pamphlet | DELIVERY | SUSPICIOUS | ❌ | HIGH | 2417 |
| 03_person_leaving | DELIVERY | NORMAL | ❌ | HIGH | 2339 |
| 04_cat_on_porch | NORMAL | NORMAL | ✅ | HIGH | 2137 |

**Balanced accuracy: 50%** (2/4)

## Reasoning Chains (raw)

1. `01_empty_porch_day`: "No people are visible in the image, and the porch appears to be empty of activity."
2. `02_solicitor_with_pamphlet`: "A person is carrying a box to the porch, which is consistent with a delivery scenario." ⚠️ HALLUCINATION (pamphlet ≠ box)
3. `03_person_leaving`: "A person is standing on the porch with a package, which is consistent with a delivery scenario." ⚠️ HALLUCINATION (no package present)
4. `04_cat_on_porch`: "No people are visible in the image, and the porch appears to be empty of activity."

## Failure Mode Analysis

**Primary failure: object hallucination + delivery prior**

The model sees a person on a porch and infers "DELIVERY" — even when:
- The object in their hands is a pamphlet (not a box)
- They have no object at all

It then *generates a reasoning chain consistent with delivery* including hallucinated objects.

This is a classic VLM failure: strong text-image association ("person on porch" + "delivery") overpowers visual evidence. High confidence reflects the prompt's instruction to commit to a class, not actual visual certainty.

## Implications for Prompt Iteration

1. **Force visual grounding before classification:** prompt should require the model to first describe what's in each person's hands (using pointing if possible) before classifying.
2. **Tighten the DELIVERY definition:** require BOTH a box-shaped object AND uniform/branding, not just a person on the porch.
3. **Add explicit anti-hallucination instruction:** "Do not infer objects you do not see."

## Stack / Latency Observations

- A100-40GB inference runs ~2.1–3.9s per call (single image, ~300 max tokens)
- 4-image batch took ~10.8s total
- Cold-start adds ~60-90s for model load + ~30s for download (cached after first run)

## Next Steps

1. Capture ~15+ more Nest events (real deliveries, real pickups, no-people cases)
2. Iterate on prompts using the failure-mode analysis
3. Re-run batch and measure delta
4. Decision gate (≥70%) re-evaluation when we have ≥30 labeled images
