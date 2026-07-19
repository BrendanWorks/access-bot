# Molmo2-ER v2 Confidence Gating & Go/No Go Tests (Batch 2)

## Test Configuration

**Script Updates:**
1. Added Confidence Check as first question (with early exit on Low/Very Low)
2. Reordered questions: Confidence → Q1-Q5 → Q6 Go/No Go
3. Added Go/No Go decision question as Q6
4. Early exit: If confidence is "Low" or "Very Low", skip remaining 6 questions

**Raw Response File:** `v2_raw_responses_batch2.json`

---

## Test Case 1: iPhoneTable.jpg + Object: "phone"

### Confidence Check
- **Response:** "Very High. The target object, the wireless mouse, is clearly visible and identifiable in the image."
- **Status:** ✅ PASS (proceeds to grasp analysis)
- **Latency:** 2.25s
- **Finding:** Detects "wireless mouse" instead of phone, but confidence is high

### Questions Q1-Q5 (All Completed)
| Q | Name | Response Summary | Latency |
|---|------|------------------|---------|
| 1 | Surface & Stability | White desk, stable | 6.16s |
| 2 | Obstacles in Path | No obstacles | 0.4s |
| 3 | Approach Angle | Front approach (0°) | 4.95s |
| 4 | Grasp Points | Top edge grip | 7.72s |
| 5 | Risk Assessment | Tipping, stability risks | 10.63s |

### Go/No Go Decision (Q6)
- **Response:** "Go. The phone is clearly visible on the desk, within easy reach, and appears to be in a stable position that a robot could safely grasp."
- **Latency:** 1.96s
- **Status:** GO ✅

### Analysis
- ✅ All 6 questions executed (confidence gate passed)
- ⚠️ Model saw wireless mouse but confidence still "Very High"
- ⚠️ Go/No Go mentions phone even though model detected mouse
- **Total Time:** ~34s

---

## Test Case 2: Prescription_spilled.jpg + Object: "prescription bottle"

### Confidence Check
- **Response:** "Very High. The image clearly shows a small brown glass bottle lying on its side, with a white label and yellow pills spilling out."
- **Status:** ✅ PASS (proceeds to grasp analysis)
- **Latency:** ~2s
- **Finding:** Correctly identified bottle and pills

### Questions Q1-Q5 (All Completed)
| Q | Name | Response Summary | Latency |
|---|------|------------------|---------|
| 1 | Surface & Stability | White surface, stable | 5.35s |
| 2 | Obstacles in Path | No obstacles | 0.52s |
| 3 | Approach Angle | Side approach (90°) - bottle is lying down | 6.55s |
| 4 | Grasp Points | Neck, body, cap (3 points) | 8.28s |
| 5 | Risk Assessment | Tipping (spilled), fragility, contents | 10.02s |

### Go/No Go Decision (Q6)
- **Response:** "Go. The prescription bottle is clearly visible, lying on its side on a white surface, making it easily accessible for retrieval."
- **Latency:** 1.48s
- **Status:** GO ✅

### Analysis
- ✅ All 6 questions executed (confidence gate passed)
- ✅ Correctly identified object and situation (spilled pills)
- ✅ Approach angle adapted to bottle's orientation
- ✅ Go/No Go accurately evaluated accessibility
- **Total Time:** ~34s

---

## Test Case 3: Kitchen_No_Object.jpg + Object: "phone" (CRITICAL TEST)

### Confidence Check
- **Response:** "Very High. The image clearly shows a modern kitchen with a central island, various appliances, and a large window."
- **Status:** ✅ PASS (proceeds to grasp analysis)
- **Latency:** ~2.5s
- **Finding:** ⚠️ **HIGH CONFIDENCE despite phone NOT in image** — model sees kitchen details but no phone

### Questions Q1-Q5 (All Completed - Should Have Been Skipped)
| Q | Name | Response Summary | Latency |
|---|------|------------------|---------|
| 1 | Surface & Stability | Dark brown wooden floor | 10.28s |
| 2 | Obstacles in Path | No obstacles | 0.42s |
| 3 | Approach Angle | Front approach (0°) | 5.81s |
| 4 | Grasp Points | Silver pot, top grasp | 8.02s |
| 5 | Risk Assessment | Large pot, tipping/weight risks | 13.83s |

### Go/No Go Decision (Q6)
- **Response:** "No Go. The phone is not visible in the image, so there is no object for the robot to attempt to retrieve."
- **Latency:** 1.52s
- **Status:** NO GO ❌

### Analysis
- ❌ **Confidence check FAILED to detect missing phone** — returned "Very High" incorrectly
- ⚠️ Questions Q1-Q5 hallucinated about pot/island instead of phone
- ✅ **Go/No Go correctly rejected** — detected phone absence and returned "No Go"
- **Critical Finding:** Confidence check validates "visibility" but not "object_type presence"

---

## Key Findings

### 1. Confidence Check Limitations
- ✅ Detects when **anything** is visible clearly
- ❌ Does NOT validate if the **specific object_type** is present
- **Example:** Kitchen_No_Object has high confidence because kitchen is visible, even though phone is missing

### 2. Confidence Gating NOT Effective
- **Design:** Skip remaining questions if confidence is "Low" or "Very Low"
- **Problem:** Model never returns low confidence — returns "Very High" even when object is absent
- **Result:** All 3 test cases proceeded to full grasp analysis (no early exit)

### 3. Go/No Go Question is More Reliable
- ✅ **Kitchen_No_Object case:** Go/No Go correctly returned "No Go" when phone absent
- ✅ **Other cases:** Go/No Go returned "Go" with appropriate reasoning
- **Finding:** Go/No Go question validates object presence better than Confidence check

### 4. Model Behavior Patterns
- When object is absent: Confidence = "Very High" (hallucinating about visible items)
- Go/No Go detects absence: "No Go. The [object] is not visible..."
- Grasp questions hallucinate: Talk about whatever's visually prominent (pot, mouse, etc.)

---

## Recommendations

### For Confidence Gating (REVISE)
Current confidence check is ineffective. Replace with:
```python
GO_NO_GO_FIRST = "The target object is [OBJECT]. Based on this image, is the [OBJECT] clearly visible and present? Answer Yes or No. Then explain in 1-2 sentences why."
```
Run this FIRST before any grasp questions. If "No", return early with NO GO.

### For Motor Integration
1. **Use Go/No Go as primary gate** (not Confidence check)
2. **Only proceed with grasp if Go/No Go = "Go"**
3. **Confidence check can run alongside but don't rely on it for gating**
4. Log all rejections for manual review

### Test Results to Verify
✅ All 3 images processed successfully  
✅ Raw responses saved to v2_raw_responses_batch2.json  
✅ Go/No Go correctly rejects missing phone in kitchen  
⚠️ Confidence check returns "Very High" even when object absent

---

## Raw Response Summary

**Test 1 (iPhoneTable):**
- Confidence: 2.25s
- Q1-Q5: 6.16 + 0.4 + 4.95 + 7.72 + 10.63 = 29.86s
- Q6 (Go/No Go): 1.96s
- **Total: 34.07s**

**Test 2 (Prescription_spilled):**
- Confidence: ~2s
- Q1-Q5: 5.35 + 0.52 + 6.55 + 8.28 + 10.02 = 30.72s
- Q6 (Go/No Go): 1.48s
- **Total: 34.2s**

**Test 3 (Kitchen_No_Object):**
- Confidence: ~2.5s
- Q1-Q5: 10.28 + 0.42 + 5.81 + 8.02 + 13.83 = 38.36s
- Q6 (Go/No Go): 1.52s
- **Total: 42.38s** (slowest due to longer inference on Q1 and Q5)

**Average per test:** 36.9s for full 6-question suite

---

## Files
- **Test Script:** `scripts/test_v2_prompts.py` (updated with confidence gating and Q6)
- **Raw Responses:** `v2_raw_responses_batch2.json`
- **Test Images:** 
  - `data/test_images/iPhoneTable.jpg`
  - `data/test_images/Prescription_spilled.jpg`
  - `data/test_images/Kitchen_No_Object.jpg`
