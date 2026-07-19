# Phase 0 — Nest Validation

**Goal:** Determine empirically whether Molmo2-ER-4B is good enough at classifying real porch events to justify the $607 robot build.

**Timeline:** 7 days (May 6–13).

**Decision criterion:** ≥70% balanced accuracy on a labeled set of ≥30 real Nest events → proceed to robot build.

---

## Why This Phase Exists

Building a $607 robot to capture porch images that already exist (via Nest) is not a good use of time or money. The hard problem is the AI. Validate it first on free, real-world data.

---

## Methodology

### 1. Capture (Days 1–5)

Pull event clips from your Nest covering as many of these as you can:

| Class | Target count | Source |
|-------|-------------|--------|
| Delivery (real) | 5+ | Wait for actual deliveries |
| Pickup (real) | 5+ | You retrieving packages |
| Passerby | 5+ | Random pedestrians |
| Empty porch | 5+ | Static control frames |
| Suspicious (staged) | 3+ | Ask a friend to linger near package |
| Theft (staged) | 3+ | Friend grabs a fake package |

**Goal: ≥30 events total**, balanced across classes where possible.

**Tip:** The Nest Home app lets you export clips. Even screenshots from the live feed are fine for this phase. Quality matters less than coverage.

### 2. Extract frames (Day 5)

For each event, pick 1–2 representative frames showing the action clearly. Save to `data/test_images/` with a clear naming convention:

```
data/test_images/
  001_delivery_amazon_morning.jpg
  002_delivery_ups_dusk.jpg
  003_pickup_self_evening.jpg
  ...
```

### 3. Label (Day 5)

Create `data/labels.csv`:

```csv
filename,ground_truth,confidence,notes
001_delivery_amazon_morning.jpg,DELIVERY,HIGH,uniformed driver, marked truck visible
002_delivery_ups_dusk.jpg,DELIVERY,HIGH,low light
003_pickup_self_evening.jpg,PICKUP,HIGH,homeowner with package walking toward door
```

`ground_truth` ∈ {NORMAL, DELIVERY, PICKUP, SUSPICIOUS, THEFT}.

### 4. Run inference (Day 6)

```bash
export PORCH_ENDPOINT_URL=https://...modal.run
python scripts/batch_classify.py > data/results.md
```

### 5. Analyze (Day 6–7)

Build a confusion matrix:

|              | Pred NORMAL | Pred DELIV | Pred PICKUP | Pred SUSP | Pred THEFT |
|--------------|-------------|------------|-------------|-----------|------------|
| GT NORMAL    | x           |            |             |           |            |
| GT DELIVERY  |             | x          |             |           |            |
| GT PICKUP    |             |            | x           |           |            |
| GT SUSPICIOUS|             |            |             | x         |            |
| GT THEFT     |             |            |             |           | x          |

**Compute:**
- Per-class accuracy
- Balanced accuracy (mean of per-class accuracies — corrects for imbalance)
- Failure modes: which classes get confused, what kinds of images break the model

### 6. Iterate prompts (Day 7)

Based on the failure modes, adjust `modal_app/prompts.py`. Common levers:
- Tighten category definitions
- Add/remove examples
- Try the pointing-based prompt (`COMPOSITE_POINTING`) for harder cases
- Adjust output format to be more parseable

Re-run inference. Diff results.

---

## Decision Gate (May 13)

Compute the final balanced accuracy on the labeled set after prompt iteration.

| Outcome | Decision | Rationale |
|---------|----------|-----------|
| **≥70%** | ✅ **GO**: order hardware | AI is reliable enough to back a hardware demo |
| **50–70%** | 🔄 **HOLD**: 1 more week of prompt work | Likely fixable; not yet ready |
| **<50%** | ❌ **PIVOT**: ship Nest-only v1 | Model isn't suited; honest writeup is the deliverable |

This gate is **pre-registered** — meaning the decision criterion was set BEFORE the data was seen, which makes the resulting decision more credible (good science, good engineering).

---

## What This Phase Produces (Either Way)

Even if the gate fails, Phase 0 produces:
1. **Real-world deployment data** that doesn't yet exist publicly for this model
2. **A labeled porch event dataset** (~30 examples) that's potentially shareable
3. **Failure mode documentation** — what categories of porch events break the model
4. **Validated or invalidated prompts** for future work

All of these are useful artifacts whether or not we go on to build the robot.

---

## What's Already Set Up for You

- ✅ `modal_app/inference.py` — deployable today (corrected API, awaiting your `modal deploy`)
- ✅ `modal_app/prompts.py` — initial prompts, ready to iterate
- ✅ `scripts/batch_classify.py` — markdown table of results across all images in `data/test_images/`
- ✅ `data/test_images/` — empty directory ready for your Nest extracts
- ✅ `data/logs/` — ready for run logs

---

## Tonight's Tasks (~30 min)

1. `cd /Users/brendanworks/porch-patrol`
2. `python3 -m venv .venv && source .venv/bin/activate`
3. `pip install -r requirements.txt`
4. `modal token new`
5. `modal deploy modal_app/inference.py` — save the URL it prints
6. Open the Nest app, grab 3-5 event clips from the last week, screenshot or export key frames
7. Drop frames into `data/test_images/`
8. `export PORCH_ENDPOINT_URL=<url>`
9. `python scripts/batch_classify.py`

Even with just 3-5 events, you'll get a feel for whether the model is in the ballpark. If yes → keep capturing. If no → debug now, before scaling up.
