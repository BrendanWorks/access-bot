# Porch Patrol — Working POC

**Status:** ✅ End-to-end pipeline validated. Modal-hosted Molmo2-ER-4B classifies real porch images via a browser UI.

**Date achieved:** 2026-05-06

---

## What works right now

```
┌─────────────────┐     drag-drop     ┌─────────────────┐    HTTPS    ┌──────────────────────┐
│   Browser UI    │ ──────────────────►│  FastAPI server │ ────────────►│  Modal A100-40GB     │
│ localhost:8000  │     upload         │  (local Mac)    │   /api      │  Molmo2-ER-4B (4B)   │
│                 │ ◄──────────────────│                 │ ◄────────────│  bf16 inference      │
└─────────────────┘   results table    └─────────────────┘   JSON       └──────────────────────┘
       │                                       │
       │                                       └─► data/test_images/   (raw frames)
       └──► click thumb → lightbox              └─► data/processed.json (cached results)
       └──► dropdown → save GT                  └─► data/labels.csv     (ground truth)
```

**Image sources:** Manual export from Nest Home app (screenshots / event clips) → drag-drop into the browser UI.

---

## Validated capabilities (Phase 0 baseline, n=4)

| Image | Predicted | Ground Truth | Match |
|-------|-----------|--------------|-------|
| Empty porch (daytime) | NORMAL | NORMAL | ✅ |
| Owner-staged delivery (carrying real box) | DELIVERY | DELIVERY | ✅ |
| Owner leaving (pretending to be delivery) | DELIVERY | PICKUP | ❌ |
| Black cat on porch | NORMAL | NORMAL | ✅ |

**Baseline accuracy: 3/4 = 75%** above the pre-registered 70% Phase 0 gate, but n=4 is far too small to claim anything. Half the images are owner-staged. Real evaluation requires ≥30 unstaged events.

**What this *does* prove:**
- The pipeline is wired up correctly end-to-end.
- The model can recognize empty porches and absence-of-people cases reliably.
- The model identified a real box correctly when I (the human labeler) didn't.
- Latency is workable (2–4s per image after warmup).

**What this does *not* prove yet:**
- Real-world accuracy on unstaged events.
- Robustness across lighting, time of day, weather.
- Ability to distinguish suspicious from normal behavior.

---

## Stack (pinned, working)

| Component | Version | Notes |
|-----------|---------|-------|
| Model | `allenai/Molmo2-ER-4B` | 4B-param VLM, embodied reasoning backbone |
| Model code commit | `bd965f07b674c6880c0cf2c781870299d544a620` | HF main as of 2026-05-06 |
| transformers | **4.57.1** | 4.57.0 yanked from PyPI; <4.57 missing `video_utils`; ≥5.0 has `image_use_col_tokens` mismatch |
| torch | **2.6.0** | <2.6 fails on `or_mask_function` masking utility |
| torchvision | 0.21.0 | matches torch 2.6.0 |
| accelerate | 1.4.0 | |
| GPU | A100-40GB | A10G OOMs (model loads in fp32 ≈ 16 GB + activations >5 GB) |
| Inference dtype | torch.bfloat16 (intent) | Memory profile suggests fp32; not yet verified at runtime |
| Container scaledown | 5 min idle | `min_containers=0` so cold when not in use |

**Local UI stack:** FastAPI + uvicorn + vanilla HTML/JS (no build step).

---

## Performance & cost (measured)

**Latency, single image (A100-40GB, bf16 path):**
- Cold start: ~60–90s (model load)
- Warm inference: ~2.1–4.0s per image
- 4-image warm batch: ~10.8s total

**Cost (Modal A100-40GB at ~$3.20/hr):**
- Single warm inference: ~$0.003
- 4-image warm batch: ~$0.01
- 30-image batch (one cold start, sequential): ~$0.40
- 30 images drip-fed over a day (each cold-starts): ~$2.00

**Total spend on this POC to date:** Under $5 (multiple cold starts during dependency debugging + ~10 successful inferences).

---

## Known failure modes (as of POC baseline)

1. **Object hallucination tied to scene priors.** When a person is walking *away* from the porch with no package, the model still reasons "person standing on the porch with a package, consistent with delivery." It commits to the action class first and confabulates supporting details.

2. **Confidently wrong.** All four classifications were HIGH confidence, including the incorrect one. Confidence is not a reliable signal for the model being right.

3. **Owner-acting confounds.** Half our images were owner-staged. We can't yet separate real model competence from staged scenarios that fit familiar prompts.

4. **Open question — what does it do with real suspicious behavior?** Untested. We have zero real or convincing-staged theft events in the labeled set.

---

## What was built today (2026-05-06 build log)

Hard-won progress through several distinct phases:

### Phase 1 — Repo foundations
- Project moved out of an unrelated React folder into a clean `~/porch-patrol/` repo.
- Modal app skeleton for Molmo2-ER inference.
- Bot-side stack (motors, camera, servos, lights, audio, safety, main loop) — full mock-mode coverage so the laptop can run end-to-end.
- Hardware assembly + Jetson setup + deployment docs.
- Memorial Day build plan + decision log.

### Phase 2 — Read the actual paper, fix assumptions
- Pulled all four parts of the MolmoAct2 paper.
- Discovered: the model ID is `allenai/Molmo2-ER-4B` (not `Molmo2-ER`); pointing is a primary trained output; we should use `AutoModelForImageTextToText` + `apply_chat_template`, not the legacy Molmo-1 API.
- Updated `inference.py` with correct API.

### Phase 3 — Pivot to Nest-first (the user's call)
- Recognized that we already have a porch camera (Nest); building a $607 robot just to capture images that already exist is a non-problem.
- Defined a pre-registered Phase 0 decision gate: ≥70% balanced accuracy on real Nest data → proceed to robot build; else pivot to Nest-only or iterate.
- Hardware ordering paused.
- Final-state demo target preserved as hybrid Nest + robot.

### Phase 4 — Dependency hell
- Multi-deploy hunt for the right combination. Lessons:
  - `transformers<4.55` is missing `video_utils` (model code imports it).
  - `transformers==4.56.x` is missing `DynamicCache.is_initialized` despite being the version in the model's saved config.
  - `transformers==5.0.0` rejects `image_use_col_tokens` kwarg from the model's processor.
  - `transformers==4.57.0` was yanked from PyPI; `4.57.1` works.
  - `torch<2.6` fails on a mask-utility function the model needs.
  - A10G OOMs because the model loads in fp32 — bumped to A100-40GB.
- Final breakthrough came from **verifying versions locally before redeploying** — a 5-minute pip-install loop replaced 30 minutes of Modal redeploys.

### Phase 5 — POC validation
- First successful end-to-end inference on an empty porch image: classified NORMAL with HIGH confidence in 3.2s.
- Batch-classified 4 real Nest screenshots: 3/4 correct (75%).
- Critical correction: I (the assistant) had mislabeled image 2 as "pamphlet" when it was a real box; the model was right. Lesson: ground truth must come from someone with event context, not pixel-level guessing.

### Phase 6 — Browser UI
- FastAPI + vanilla HTML/JS local server at `localhost:8000`.
- Drag-and-drop upload, color-coded predictions, dropdown ground-truth labeling, ✅/❌ match indicators, click-thumb lightbox preview, per-row reprocess and delete, top-level "process unprocessed" and "re-process all" actions.
- Persists to the same `data/processed.json` and `data/labels.csv` files the watcher and CLI scripts use — single source of truth.
- Make targets: `make ui` (foreground) plus a `nohup` one-liner for backgrounded runs.

---

## How to use the POC

### Start the UI

```bash
cd ~/porch-patrol
source .venv/bin/activate
export PORCH_ENDPOINT_URL="https://brendanworks--porch-patrol-inference-porch-endpoint.modal.run"
nohup uvicorn ui.server:app --host 127.0.0.1 --port 8000 > /tmp/porch-ui.log 2>&1 &
```

Open: **http://localhost:8000**

### Stop the UI

```bash
pkill -f "uvicorn ui.server"
```

### Daily workflow

1. When a Nest event happens → screenshot or export the key frame.
2. Drag it onto the drop zone in the UI (or save into `data/test_images/`).
3. Click **Process unprocessed** when you have a few queued (batching is ~5x cheaper than drip-feeding).
4. Pick the correct **Ground Truth** from the dropdown for each row.
5. Watch the accuracy stat update.

### Cost discipline

- Modal scales to zero after 5 min idle — no cost when not testing.
- Process in batches (e.g., 5+ images at a time) to amortize the cold start.
- Don't leave `min_containers=1` enabled — eats ~$3.20/hr while warm.

---

## Project framing

This work is fundamentally about **validating an open-source embodied-reasoning model on a real-world deployment**, not just running its demos. The discipline:

1. Define a measurable hypothesis (≥70% accuracy on real porch events).
2. Validate the cheap-and-easy components first (cloud inference, real images from existing camera) before committing capital to the expensive ones (custom hardware).
3. Document the failure modes honestly — what the model gets right, where it breaks, and what specific characteristics of porch security its training distribution doesn't fully cover.

Engineering discipline over sunk-cost commitment. Real deployment data over toy demos.

---

## Next steps

### Immediate (this week, ~7 days)
- [ ] Capture ≥30 real Nest events spanning: real deliveries, real homeowner activity, real passersby, real visitors, no-person events
- [ ] Label them in the UI as they're captured
- [ ] Run all through inference, look at failure modes

### Prompt iteration (next, ~3 days)
- [ ] Address the "object hallucination + DELIVERY prior" pattern observed in baseline
- [ ] Try the pointing-based prompt (`COMPOSITE_POINTING` in `prompts.py`) for cases the text prompt misses
- [ ] Test re-prompting requires fewer assumptions about objects

### Decision gate (target ~May 13)
- [ ] Compute final balanced accuracy on a labeled set of real (non-staged) events
- [ ] **≥70%:** proceed to robot build (Phase 1) — order hardware
- [ ] **50–70%:** one more week of prompt work
- [ ] **<50%:** pivot to Nest-only deployment as v1

### Either way: ship publicly by ~June 4
- Public GitHub repo with code, data, results
- Technical writeup including Phase 0 methodology + findings

---

## File map

| Path | What it is |
|------|------------|
| `modal_app/inference.py` | Modal app — the actual Molmo2-ER endpoint |
| `modal_app/prompts.py` | Threat-assessment + pointing-based prompts |
| `modal_app/classifier.py` | Parse model output → action mapping |
| `ui/server.py` | FastAPI server for the local browser UI |
| `ui/index.html` | Single-page UI |
| `scripts/watch_and_classify.py` | Headless batch/watch script (alternative to UI) |
| `scripts/batch_classify.py` | Simple one-shot batch via `PORCH_ENDPOINT_URL` |
| `bot/*.py` | Robot-side code (Phase 2+, gated on decision) |
| `data/test_images/` | Source images |
| `data/labels.csv` | Ground truth labels |
| `data/processed.json` | Cached inference results |
| `DECISIONS.md` | Running decision log |
| `PORCH_PATROL_PLAN.md` | Full project plan |
| `docs/PHASE_0_NEST_VALIDATION.md` | Phase 0 methodology + decision gate |
| `docs/NEST_AUTO_COLLECTION.md` | How to get Nest events into the pipeline |
| `docs/HARDWARE_ASSEMBLY.md` | Robot build (Phase 2+) |
| `docs/JETSON_SETUP.md` | Jetson Orin Nano setup |
| `docs/DEPLOYMENT.md` | Modal deploy + troubleshooting |

---

**This is a working proof-of-concept.** The expensive parts (model deploy, UI, data pipeline) are done. The remaining work is data capture and prompt iteration — the cheap, fast loop.
