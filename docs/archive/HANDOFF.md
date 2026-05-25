# Pipeline Handoff — Reusing This Stack for a New Scenario

This document is a guide for forking the porch-patrol pipeline to a different image-classification scenario (warehouse security, wildlife camera, manufacturing defect, construction safety, etc.) without rebuilding the plumbing.

---

## What you actually have here

A working **single-image classification pipeline** that lets a non-technical user:

1. **Drop images into a browser UI** (drag-and-drop or paste)
2. **Send each image to a cloud-hosted VLM** (AI2's Molmo2-ER-4B on Modal A100)
3. **Get a structured classification** (category + confidence + reasoning)
4. **Label ground truth** in the same UI
5. **See running accuracy** as more images are processed
6. **Iterate the prompt and re-process** the whole labeled set with one click

Total spend to get here: under $5. The UI is local-only on a Mac (`localhost:8000`).

---

## What's reusable vs. scenario-specific

```
porch-patrol/
├── modal_app/
│   ├── inference.py        ✅ REUSABLE  (only the APP_NAME constant changes)
│   ├── prompts.py          ⚠️  SCENARIO-SPECIFIC — rewrite for new task
│   └── classifier.py       ⚠️  PARTIAL — replace categories + action mapping
├── ui/
│   ├── server.py           ✅ REUSABLE  (update VALID_LABELS to match classifier)
│   └── index.html          ✅ REUSABLE  (update LABELS array + colors)
├── scripts/
│   ├── watch_and_classify.py  ✅ REUSABLE
│   ├── batch_classify.py      ✅ REUSABLE
│   └── test_inference.py      ✅ REUSABLE
├── data/
│   ├── test_images/        🔄 EMPTY — your scenario's images go here
│   └── labels.csv          🔄 EMPTY — header stays, rows replaced
├── docs/                   ⚠️  SCENARIO-SPECIFIC — rewrite or delete
├── bot/                    ⚠️  PROJECT-SPECIFIC — keep only if you need a robot too
└── Makefile                ✅ REUSABLE
```

The Modal infra, FastAPI server, drag-drop UI, watcher, CSV labels, accuracy tracking, and JSON-with-regex-fallback parser all transfer cleanly. What you rewrite is **the prompt and the category list.**

---

## Forking checklist (~30 minutes for a new scenario)

### 1. Define the scenario in one paragraph

Write down:

- **What is being observed?** (image source — security cam, microscope, drone, etc.)
- **What are you trying to detect/classify?** (categories)
- **What action follows each classification?** (alert, log, ignore, escalate)
- **Who's the human in the loop?** (you reviewing, an operator on shift, etc.)

If you can't write this in a paragraph, the scenario isn't ready.

### 2. Pick categories (3–6 is the sweet spot)

Avoid more than 6 — accuracy collapses fast. Avoid fewer than 3 — binary classification doesn't show the model's reasoning.

For each category, write a one-sentence definition that's distinguishable from the others. **If two categories overlap visually, your model will struggle on that boundary.** (We learned this with DELIVERY vs SUSPICIOUS — overlap is real.)

### 3. Adapt the code

**`modal_app/classifier.py`:**
- Replace the `Classification` enum values with your categories.
- Replace the `Action` enum values with what should happen in your domain.
- Update `_actions_for(...)` mapping.
- Keep the JSON-first / regex-fallback parser as-is.

**`modal_app/prompts.py`:**
- Rewrite `THREAT_ASSESSMENT_PROMPT` (and rename the variable to fit your domain). See "Prompt patterns that worked / didn't" below.

**`ui/server.py`:**
- Update `VALID_LABELS` to match your `Classification` enum.
- If you don't have THEFT_EXTERNAL-style provenance variants, simplify the matching logic in `assemble_state()`.

**`ui/index.html`:**
- Update the `LABELS` array.
- If you want category-specific row colors, update the `.pred-XXX` CSS rules and the `pred-${img.predicted}` className.
- Update the page `<title>` and `<h1>`.

**`modal_app/inference.py`:**
- Change `APP_NAME` to something domain-appropriate (e.g., `warehouse-watch-inference`).
- Leave everything else alone.

**Project-level:**
- Update README.md and POC_VALIDATION.md (or delete and rewrite).
- Delete `bot/`, `docs/HARDWARE_ASSEMBLY.md`, `docs/JETSON_SETUP.md`, etc. unless you actually need a robot.
- Rename the repo (`gh repo rename new-name`).

### 4. Set up the new Modal app

```bash
# In the venv
modal deploy -m modal_app.inference
```

Modal scopes apps by name, so changing `APP_NAME` in `inference.py` gives you a fresh deployment without affecting porch-patrol. Same Modal account, separate apps.

### 5. Stage 5–10 test images

Just enough to validate the pipeline end-to-end and start iterating prompts. Don't aim for the full evaluation set yet — get 5 images, run them, sanity-check that the predictions are at least directionally sensible, then scale.

### 6. Iterate prompts

See "Prompt patterns" below.

---

## Pinned dependencies (do not change without reason)

These versions are HARD-WON:

| Package | Version | Why |
|---------|---------|-----|
| transformers | **4.57.1** | 4.57.0 yanked from PyPI; <4.57 is missing `video_utils`; ≥5.0 rejects `image_use_col_tokens` from Molmo's processor |
| torch | **2.6.0** | <2.6 fails on `or_mask_function` in transformers' masking utility |
| torchvision | 0.21.0 | matches torch 2.6.0 |
| accelerate | 1.4.0 | works with the above |
| Modal GPU | **A100-40GB** | A10G OOMs because the model loads in fp32 (~16GB) before bf16 autocast can help |

The model card says `transformers_version: 4.56.2` but the actual code on HF main expects newer APIs than 4.56 has. **Don't trust the config.json** — verify via local `from_pretrained` before deploying to Modal.

**Fast iteration trick:** when chasing a version compatibility issue, install locally and try `AutoProcessor.from_pretrained(MODEL, trust_remote_code=True)` in a 5-second loop — way faster than redeploying Modal each time.

---

## Cost / latency (Molmo2-ER-4B on A100-40GB)

| Operation | Latency | Cost (~$3.20/hr) |
|-----------|---------|------------------|
| Cold start (model load) | 60–90s | ~$0.06 |
| Warm inference, single image | 2–4s | ~$0.003 |
| 10-image warm batch | ~25s | ~$0.02 |
| 30-image warm batch | ~75s | ~$0.07 |
| Idle scaledown window | 5 min default | ~$0.27 if billed full window |

**Cost rules of thumb:**
- Drip-feeding single images all day: ~$2/30 images (each cold-starts).
- Batching: ~$0.40/30 images. **5x cheaper.**
- Don't set `min_containers=1` unless you're in an active hour-long iteration session. It eats $3.20/hr while idle.

---

## Prompt patterns that worked / didn't (Molmo2-ER specifically)

**What this model does well:**
- Empty-scene detection (no people in frame).
- Standard photographic angles with clearly-visible humans.
- Pointing tasks — outputting (x, y) coordinates is the model's strongest trained skill.

**What this model does badly:**
- Crouched / bent-over / partial human figures at unusual camera angles.
- Surveillance-camera bird's-eye angles in general (likely OOD vs. its training data).
- Distinguishing a person carrying something vs. interacting with porch furniture.

**Prompt failure modes we observed:**

1. **Object hallucination from category priors.** A simple "categorize as DELIVERY/PICKUP/THEFT" prompt makes the model commit to a category and then *generate supporting details that aren't in the image* (e.g., "person carrying a package" when they have empty hands).

2. **Strong "don't fabricate" instructions cause denial of visible content.** Telling the model "do not invent details" pushed it to deny clearly visible people in scenes where it was uncertain about pose.

3. **Rigid CoT structures pre-load vocabulary that biases toward false positives.** "Step 1: describe the uniform" makes the model invent a uniform.

4. **"If condition X, classify as Y with HIGH confidence" early-outs are over-applied.** The model takes the easy path and bails before actually looking.

**What worked best (least bad):**

A simple prompt that:
- Lists categories with concise definitions.
- Sets explicit decision rules ("require visible uniform for DELIVERY") without rigid step-by-step structure.
- Asks for JSON output (parses reliably).
- Defaults to the "alert / suspicious" category on ambiguity rather than the "all clear" category.

**Open question:** does multi-frame input or higher-resolution input help with the crouched/bird's-eye limitation? Untested.

---

## How a new project's first hour should look

1. Copy this repo to a sibling directory: `cp -r ~/porch-patrol ~/your-project-name`
2. `cd ~/your-project-name && rm -rf .git && git init`
3. Edit `modal_app/inference.py` — change `APP_NAME`.
4. Edit `modal_app/prompts.py` — write your prompt.
5. Edit `modal_app/classifier.py` — replace categories.
6. Edit `ui/server.py` and `ui/index.html` — match new categories.
7. Delete `bot/`, hardware docs, porch-specific markdown.
8. Rewrite README.md.
9. `pip install -r requirements.txt && modal deploy -m modal_app.inference`
10. Drop 5 images in `data/test_images/`, run `make ui`, classify, verify.

If you're at "I have predictions" within an hour, the pipeline is doing its job.

---

## What to keep regardless of scenario

These exist because they kept us from making mistakes; keep them in any fork:

- **Mock-hardware mode** (`PORCH_MOCK=1` env var) — lets every module run on a laptop without the actual hardware. Useful when prototyping the UI or testing parsing.
- **JSON-with-regex-fallback parser** — robust to model drift and prompt-format changes. Don't replace with strict JSON-only parsing.
- **CSV labels file** — easy to hand-edit, version-control, share. Don't move it into a database.
- **Decision log (`DECISIONS.md`)** — pre-register hypotheses and gate criteria *before* seeing data. This is what keeps you honest when results are surprising.
- **Cost discipline** — keep `min_containers=0` by default. Process in batches. Don't leave the GPU warm.

---

## What to throw out

- The robot/hardware code (`bot/`, `docs/HARDWARE_ASSEMBLY.md`, `docs/JETSON_SETUP.md`, BOM tables) — porch-patrol-specific. Most scenarios don't need a physical embodiment.
- Porch-specific framing in README/POC docs.
- The `is_staged` and `THEFT_EXTERNAL` fields in `labels.csv` — these are evaluation-discipline conveniences for porch-patrol; only keep if your scenario has analogous provenance distinctions.

---

## Lessons that transfer to *any* VLM deployment

1. **Verify the model's exact required transformers version locally before deploying to a cloud GPU.** The model card lies.
2. **Pin everything.** `>=` constraints on `transformers` will silently break when a new release ships.
3. **VLMs hallucinate confidently.** HIGH confidence is not a signal of correctness. Build a labeled set with ground truth from someone who knows the *actual* events, not someone reading pixels.
4. **Strong instructions push the model to opposite failure modes.** Tell it not to hallucinate → it denies visible content. Tell it to be thorough → it invents details. Find a middle ground.
5. **Batching dominates cost.** 5–10x cheaper to process N images at once than to drip-feed.
6. **Pre-register your evaluation criteria.** What accuracy threshold makes you proceed? What threshold makes you pivot? Decide before you see results.
7. **OOD failures are real and often fundamental.** No prompt change recovers a model from a perception limit. When you've tried 3 prompts and the failure mode is the same, it's a model limit, not a prompt limit.

---

## File map (for the new project's reference)

The key files in dependency order:

```
modal_app/
  inference.py    Defines the Modal app, GPU type, model loading, /api endpoint
  prompts.py      The prompt strings sent to the model (your scenario language)
  classifier.py   Parses model output → Decision (category + confidence + actions)

ui/
  server.py       FastAPI: state assembly, label CRUD, image upload, classify-on-demand
  index.html      Single-page UI: drag-drop, table, dropdowns, lightbox

scripts/
  watch_and_classify.py   Headless watcher (alternative to UI)
  batch_classify.py       One-shot batch via PORCH_ENDPOINT_URL
  test_inference.py       Single-image smoke test

data/
  test_images/    Your input frames
  labels.csv      Ground truth (filename, ground_truth, is_staged, notes)
  processed.json  Cached inference results (gitignored)
```

Everything else is a doc that should be rewritten or deleted for a new scenario.

---

## When to stop forking and write something new

This pipeline is for **single-image classification with a small fixed category set, evaluated against a small labeled dataset**. It's not the right starting point for:

- Object detection (bounding boxes) — Molmo's pointing capability is closer, but you'd be reshaping the output format heavily.
- Video / temporal classification — possible (Molmo2 supports up to 8 frames at 2 FPS) but the UI and watcher assume single-image.
- High-volume real-time inference — the cold-start + Modal-billing model isn't a fit; consider a self-hosted GPU.
- Ground-truth from non-experts (mechanical-turk-style labeling) — UI assumes a single trusted labeler.

If your scenario hits any of those, fork the *patterns* but plan a different architecture.
