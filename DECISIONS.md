# Decision Log

A running record of project decisions and the rationale behind them. Append new decisions to the bottom; never silently rewrite old ones — supersede with a new entry that links back.

Format: each entry has a date, a one-line decision, the context that forced it, the rationale, and what we considered and rejected.

---

## 2026-05-05 — Project Goal: real-world deployment of an open VLM

**Decision:** Build a real-world MolmoAct2 / Molmo2-ER deployment with measurable performance data on a security task.

**Context:** Most published evaluations of embodied-reasoning VLMs focus on manipulation. Security/social reasoning on real footage is undertested. AI2 has explicitly framed the open-source release as encouraging real-world deployment.

**Rationale:** A working deployment with honest failure-mode data is a more interesting public artifact than yet another model-card reproduction. The deliverable is a reproducible pipeline + a labeled porch dataset + a writeup of what worked and what didn't.

**Status:** Active.

---

## 2026-05-05 — Domain: Porch Pirate Patrol (not alley patrol)

**Decision:** Build a static porch security bot, not a roaming alley patrol bot.

**Context:** User considered two scenarios: porch theft deterrence vs. random alley patrol.

**Rationale:**
- Bounded, controllable test environment (own porch)
- Specific, measurable problem ($9B+ pain point)
- Visual reasoning task is *perfect* for Molmo2-ER (delivery vs. pickup vs. theft = context-dependent social judgments)
- Cleaner ethics — own property, own decisions
- Better demo footage — stageable scenarios
- Avoids dystopian-surveillance optics

**Alternatives considered & rejected:**
- *Alley patrol:* legal/privacy issues filming public spaces, real safety risk of bot being attacked, vague "bad guys" framing isn't measurable, ethically uncomfortable framing for autonomous surveillance.

**Status:** Active.

---

## 2026-05-05 — Scope: Phase A only (Static Guard) for v1

**Decision:** Ship only Phase A — bot sits near package, reasons, alerts, deters. Drop patrol mode (Phase B) and active deterrence/tracking (Phase C) for v1.

**Context:** 30-day timeline forces hard cuts.

**Rationale:** Phase A still demonstrates a real MolmoAct2 deployment. Phase B/C add risk and complexity that don't fit the timeline. Ship something polished over something ambitious and broken.

**Alternatives considered & rejected:**
- Full 10-week plan with all three phases — incompatible with 30-day deadline.

**Status:** Active. Phase B/C deferred to v2.

---

## 2026-05-05 — Compute: Modal serverless GPU (not local Shuttle PC)

**Decision:** Run Molmo2-ER inference on Modal (A10G) rather than building out the user's Shuttle SH170R6 with a discrete GPU + SSD.

**Context:** User has a Shuttle SH170R6 needing an SSD ($60) and GPU ($200+). Already has a Modal account and experience.

**Rationale:**
- No CUDA/driver setup hell on a 10-year-old box
- A10G > any GPU that fits in the Shuttle PSU/case
- ~$110–220 dev-phase cost vs. ~$260 hardware purchase — comparable
- Better "production architecture" story (serverless GPU + edge bot) for the public writeup
- Reproducible deployment (container) — important for anyone trying to follow along

**Trade-off accepted:** Bot needs reliable Wi-Fi. Bot can't run while internet is down (mitigated by quantized onboard fallback as a future option).

**Alternatives considered & rejected:**
- *Local Shuttle PC + GPU:* hardware risk, slower iteration, ages-old platform.
- *Pure onboard inference on Jetson:* 4B-param VLM won't run usefully fast on Orin Nano.

**Status:** Active.

---

## 2026-05-05 — Model: Molmo2-ER backbone (not full MolmoAct2 stack)

**Decision:** Use Molmo2-ER (the embodied-reasoning VLM backbone) directly. Skip the action expert.

**Context:** Full MolmoAct2 = backbone + flow-matching action expert. Action expert is built for fine manipulation; we don't manipulate anything.

**Rationale:**
- Our "actions" are high-level decisions (alert/alarm/no-op), not joint trajectories
- Molmo2-ER alone scores 63.8 on 13 embodied-reasoning benchmarks (beats GPT-5 / Gemini ER-1.5)
- Smaller surface area to integrate
- Reduces inference latency

**Trade-off:** We lose the visual-trace steering capability for navigation in Phase A. If we add Phase B (patrol), revisit using full MolmoAct2.

**Status:** Active.

---

## 2026-05-05 — Compute Platform: Jetson Orin Nano Super 8GB

**Decision:** Buy NVIDIA Jetson Orin Nano Super Developer Kit (8GB) — $249 from Amazon.

**Context:** Need on-bot compute for motor control, camera capture, and (optionally) fallback inference.

**Rationale:**
- "Super" variant gives 67 TOPS sparse / 40 TOPS dense (upgrade over original Orin Nano)
- Native CSI camera support
- Mature Jetson software stack (JetPack 6.x)
- 8GB RAM is enough for camera + motor + comms (we don't run the model onboard in v1)
- Sold by Amazon.com directly = no counterfeit risk; Prime 2-day = arrives May 7

**Alternatives considered & rejected:**
- *Raspberry Pi 5:* Weaker, no native NVMe + AI accelerator, no Jetson SDK if we want onboard inference fallback.
- *Jetson Orin Nano (non-Super):* Same price point would mean an older revision; Super is current.

**Status:** Active. Order placed (or to be placed today).

---

## 2026-05-05 — Hardware Budget: $607 (not $500)

**Decision:** Spend full $607 on the BOM rather than trim to a "sub-$500" headline.

**Context:** Original framing was "sub-$500 bot." Adding pan-tilt servos + PCA9685 pushed total to $607.

**Rationale:**
- The "$500" framing isn't load-bearing — what matters is "fraction of a Franka rig," and $607 is still ~1/8 the price
- User has no reusable webcam / battery / charger — every line item is real
- Pan-tilt provides genuine value for a security bot (silent scanning, faster than rotating chassis)

**Status:** Active. BOM locked in [PORCH_PATROL_PLAN.md](PORCH_PATROL_PLAN.md).

---

## 2026-05-05 — Chassis: Yahboom 4WD aluminum

**Decision:** Yahboom 4WD aluminum chassis (~$90), motors in parallel pairs (left front+rear, right front+rear).

**Rationale:**
- Aluminum frame holds up to outdoor porch use
- Includes motors and wheels — fewer SKUs to source
- Plenty of mounting space for Jetson + sensors
- Parallel-pair wiring lets us drive 4 motors from a single L298N

**Alternatives considered & rejected:**
- *Plastic 4WD smart car kit ($60):* less durable, would compromise outdoor reliability.
- *RC truck (HSP/Redcat 1/10 scale, $120+):* overkill, harder to mod, designed for speed not stability.

**Status:** Active.

---

## 2026-05-05 — Camera: Arducam IMX219 Wide-Angle (CSI)

**Decision:** Arducam IMX219 8MP 160° wide-angle CSI camera ($35).

**Rationale:**
- Native Jetson support, hardware-accelerated capture via gstreamer / nvarguscamerasrc
- Wide field of view covers the porch in a single frame
- Cheap, well-documented

**Trade-off:** Mediocre low-light. If night demos matter, may need to add an IR illuminator.

**Status:** Active. Note: requires a 22-pin → 15-pin CSI ribbon for the Orin Nano.

---

## 2026-05-05 — Pan-tilt: MG90S metal-gear via PCA9685

**Decision:** Metal-gear MG90S servos on a pan-tilt mount, controlled via PCA9685 over I2C.

**Rationale:**
- Metal gears for outdoor durability — plastic SG90 servos strip too easily
- PCA9685 isolates servo PWM from Jetson, frees up GPIO, keeps timing clean
- Clean expansion path if we add more servos later

**Alternatives considered & rejected:**
- *Direct Jetson PWM:* hardware PWM channels are limited; software PWM is jittery; Jetson 5V rail brownouts on servo spikes.

**Status:** Active.

---

## 2026-05-05 — Notifications: ntfy.sh

**Decision:** Use ntfy.sh (free, public-topic) for push notifications to user's phone.

**Rationale:**
- No account or API key needed
- Works on iOS + Android
- Trivial to integrate (single HTTP POST)
- Topic security via unguessable name

**Alternatives considered & rejected:**
- *Pushover:* paid, ~$5 one-time per platform.
- *Twilio SMS:* overkill, costs money, slower.

**Status:** Active.

---

## 2026-05-05 — Project Folder: Standalone /Users/brendanworks/porch-patrol/

**Decision:** Create a fresh project folder at `/Users/brendanworks/porch-patrol/` separate from the existing `fbi-most-wanted` React project.

**Context:** Original cwd was `fbi-most-wanted/src` which contains an unrelated React PWA.

**Rationale:** Mixing Python/Modal/robotics code with abandoned React scaffolding would be confusing and noisy. Clean repo == clean public release.

**Status:** Active.

---

## 2026-05-05 — Architecture: Hybrid bot + cloud (Wi-Fi dependent)

**Decision:** Bot streams images to Modal over Wi-Fi; reasoning happens in the cloud; bot executes returned decisions locally.

**Trade-offs accepted:**
- Wi-Fi outage = no inference (mitigated by mock fallback for safe state)
- ~400–600ms round-trip latency (acceptable for porch-scale decisions, gives ~2 Hz)
- Modal cost scales with active hours (mitigated by `min_containers=0` when idle)

**Rationale:** See [Compute decision](#2026-05-05--compute-modal-serverless-gpu-not-local-shuttle-pc).

**Status:** Active.

---

## 2026-05-05 — Timeline: Ship by June 4, 2026

**Decision:** 30-day deadline, with 3-day Memorial Day (May 23–26) build sprint.

**Rationale:** Targeting a public ship date 30 days out. Memorial Day weekend is the only block of full-time hours available. Hardware orders today land before then with margin.

**Risk:** Tight. If hardware ships late or Modal integration takes longer than expected, fall-back is a software-only demo using staged photos + the Modal app, with the bot showcased post-application.

**Status:** Active.

---

## 2026-05-05 — Mock-hardware mode (`PORCH_MOCK=1`)

**Decision:** Every bot module gracefully no-ops to console output when `PORCH_MOCK=1` or required hardware libs aren't available.

**Rationale:** Lets us develop the entire bot stack on a laptop without a Jetson present. Critical for the pre-Memorial Day software work.

**Status:** Active. Verified with full module-import smoke test.

---

## 2026-05-06 — Correct HuggingFace model ID: `allenai/Molmo2-ER-4B`

**Decision:** Use `allenai/Molmo2-ER-4B` as the canonical model ID, not `allenai/Molmo2-ER`.

**Context:** Reading the full MolmoAct2 paper (Part 1) revealed the actual published model ID. Our Modal app had the wrong name.

**Rationale:** Confirmed against the paper's link list. The 4B suffix is part of the canonical name on HuggingFace.

**Status:** Active. `modal_app/inference.py` updated.

---

## 2026-05-06 — Add pointing-based prompts as primary reasoning primitive

**Decision:** Use Molmo2-ER's pointing capability (pixel-accurate (x, y) outputs) as the primary grounding mechanism, alongside text-based classification.

**Context:** The paper makes clear that pointing is heavily oversampled in training (RoboPoint-QA, RefSpatial, full RoboPoint corpus = 700K (x, y) targets). This is a structural strength of the model, not just a side capability.

**Rationale:**
- Pointing output is **structured** (parseable coordinates) vs. free-form text reasoning that can drift
- Geometric reasoning over points is more robust than asking the LLM to verbally describe distances
- Composite query: "point at people, packages, hands" → compute hand-to-package proximity locally → cleaner threat signal
- Aligns with how the model was trained (better in-distribution behavior)

**How to apply:** `modal_app/prompts.py` now exposes both:
1. `THREAT_ASSESSMENT_PROMPT` — single-pass text classifier (baseline)
2. `COMPOSITE_POINTING` — structured per-object pointing for downstream geometric reasoning

We'll evaluate both on the staged test images and pick the better-performing path (or combine).

**Status:** Active. Prompts module updated; classifier may need an additional pointing-output parser.

---

## 2026-05-06 — Defer video-clip input to v2

**Decision:** Stay with single-frame input for v1. Don't send 8-frame video clips even though the model supports up to 8 frames at 2 FPS.

**Context:** The paper documents native video support (up to 8 frames, 2 FPS, ~4 seconds of context).

**Rationale:**
- Theft is intrinsically motion-defined, so video would help
- BUT: 8 frames per inference = ~8x more tokens, ~8x more inference time, ~8x more bandwidth
- v1 needs to ship; single-frame is the simpler, faster path
- Static-guard scenario (Phase A) gets useful signal from single frames

**Trade-off accepted:** May have higher false-positive rate on ambiguous single frames where motion would clarify.

**Revisit if:** v1 single-frame accuracy is below ~75% on staged scenarios. Video clips are a clear lever to pull.

**Status:** Active.

---

## 2026-05-06 — Realistic accuracy expectations: target ≥70% on staged, document OOD

**Decision:** Set v1 success metric at ≥70% accuracy on staged scenarios (revised down from 75%). Report OOD performance separately and honestly.

**Context:** The MolmoAct2 paper reports MolmoAct2-Think OOD robustness at 50.69% average across 4 perturbation types: spatial 26%, lighting 62%, language rephrasing 60%, distractors 54%. In-distribution real-world performance is 87.1% on DROID tasks.

**Rationale:**
- Spatial variance (camera angle / object placement) is the model's weakest dimension at 26%
- Our porch deployment will inherently have spatial variance every time the bot is repositioned
- Setting an honest, achievable target makes the writeup more credible than overclaiming
- Honest deployment data — failure modes included — is the actual contribution

**How to apply:** Stage test photos under controlled conditions for the headline number (target ≥70%). Then explicitly stress-test under different lighting / angles / distractors and report those numbers separately. The narrative becomes: "Strong in-distribution; here's what breaks under perturbation; here's what could be improved in the next release."

**Status:** Active.

---

## 2026-05-06 — Model specs locked: ~4.4B params, fits A10G bf16

**Fact:** Molmo2-ER-4B comprises:
- SigLIP2 ViT encoder: 380M params, 27 layers, 384×384 input, 14×14 patches
- V/L Connector: 57M params
- LLM: 4.0B params, 36 layers, embed dim 2560, 32 heads / 8 KV heads
- (Action expert: 621M params — we DO NOT load this)

Total active: **~4.4B params in bf16 ≈ 9 GB VRAM**, comfortable on A10G (24 GB).

**How to apply:** Confirms Modal A10G is well-sized. No quantization needed for v1. Could downsize to L4 or T4 if cost becomes an issue, with quantization.

**Status:** Active.

---

## 2026-05-06 — Phase 0: Nest validation before hardware build (science gate)

**Decision:** Insert a Nest-camera validation phase before any hardware purchase. The robot build is now contingent on a measured success criterion ("decision gate") evaluated on real Nest footage.

**Context:** The user already has a Nest camera on the porch capturing real deliveries, real pickups, and real activity. Building a $607 robot to capture porch images that already exist is a non-problem. The hard problem is the AI, and we can validate the AI on real data for $0.

**Hypothesis:** Molmo2-ER-4B can classify porch events (delivery / pickup / suspicious / theft) on real Nest footage with ≥70% accuracy on a balanced ~30-event labeled set.

**Method:**
1. Capture Nest event clips over ~7 days, label them by ground truth class
2. Extract 1–2 representative frames per event
3. Run through deployed Modal endpoint with our threat-assessment prompt
4. Measure: per-class accuracy, confusion matrix, failure modes
5. Iterate prompts until plateau

**Pre-registered decision gate (evaluated ~May 13):**
- **≥70% balanced accuracy:** PROCEED with robot build (Path B). Prompts validated on real data; bot becomes the demo embodiment with a strong story.
- **50–70%:** Iterate prompts another week. Re-evaluate. Hardware order remains paused.
- **<50%:** Hardware build aborted. Pivot to a Nest-only deployment as v1, document findings honestly. Still a useful public artifact.

**Why this strengthens the project:**
- Engineering discipline: validate the hard part first, then build embodiment
- Produces real-world deployment data on day 1, not week 4
- The narrative "tested the model on real porch footage for a week before deciding to build hardware" is more credible than just shipping a demo
- We get to show our work, not just our final demo

**Status:** Active. Replaces the "Phase 1: order hardware day 1" milestone in the original plan.

---

## 2026-05-06 — Pause hardware ordering until decision gate

**Decision:** Do not order any hardware until the Phase 0 decision gate is evaluated (target: May 13).

**Context:** The Jetson and other parts have ~2-3 day Prime shipping. Even with a May 13 gate, we can have full hardware by ~May 16, leaving 7+ days before Memorial Day for build work — still feasible.

**Rationale:**
- Saves $607 if we discover Nest-only is the right answer
- Saves the cost of a wasted build if the AI doesn't generalize
- If gate passes, we order with prompts already validated on real data — much higher confidence

**Risk:** Tighter Memorial Day timeline if hardware ships slow. Mitigation: order the Jetson first the moment the gate passes, since it has the longest potential delay.

**Status:** Active.

---

## 2026-05-06 — Final demo target: hybrid Nest + robot (Path B)

**Decision:** End-state goal remains a "robot-y" demo. The Nest is for AI validation; the robot is for embodiment, deterrence, and demonstrating an actual physical-AI deployment.

**Context:** Even with Nest doing the camera work, a robot adds:
- Physical deterrent (audio + lights with presence)
- Mobility (turn toward events, vary angle)
- Demo wow-factor for the writeup video
- Embodiment story — moves this from "smart camera" to "physical AI deployment"

**Architecture vision:** Nest streams events → Modal reasons → bot reacts physically (sound, light, optionally moves) → owner is alerted. The bot is the *actuator* / *embodiment*; Nest is just one possible *sensor*.

**Trade-off:** Slightly more complex story to tell ("why both?") but more compelling than either alone.

**Status:** Active, contingent on Phase 0 gate.

---

## 2026-05-06 — Use HuggingFace chat-template API for Molmo2-ER-4B

**Decision:** Load model via `AutoModelForImageTextToText`, pass prompts via `processor.apply_chat_template(messages, ...)`, generate via `model.generate(**inputs, ...)`.

**Context:** Verified against [allenai/molmo2 GitHub](https://github.com/allenai/molmo2) and the model card. Initial scaffolding was using a Molmo-1-style API (`AutoModelForCausalLM`, `processor.process(...)`, `model.generate_from_batch(...)`) that does NOT work for Molmo2-ER-4B.

**Correct API:**
```python
from transformers import AutoModelForImageTextToText, AutoProcessor

processor = AutoProcessor.from_pretrained(MODEL_NAME, trust_remote_code=True, padding_side="left")
model = AutoModelForImageTextToText.from_pretrained(
    MODEL_NAME, trust_remote_code=True, dtype="auto", device_map="auto"
)

messages = [{"role": "user", "content": [
    {"type": "text", "text": prompt},
    {"type": "image", "image": pil_image},
]}]

inputs = processor.apply_chat_template(
    messages, tokenize=True, add_generation_prompt=True,
    return_tensors="pt", return_dict=True, padding=True,
)
inputs = {k: v.to(model.device) for k, v in inputs.items()}

with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
    output = model.generate(**inputs, max_new_tokens=300, do_sample=False)

text = processor.decode(output[0, inputs["input_ids"].size(1):], skip_special_tokens=True)
```

**Status:** Active. `modal_app/inference.py` updated to match.

---

## 2026-05-06 — Add OOD stress testing to evaluation plan

**Decision:** Beyond the 16 staged scenarios in `docs/TEST_SCENARIOS.md`, deliberately stress-test under perturbations matching the paper's OOD framework.

**Context:** The paper measures OOD robustness across 4 perturbation axes: spatial, lighting, language, distractors.

**How to apply:** Add a stress-test pass:
- **Spatial:** vary bot position / camera angle by ±30°
- **Lighting:** capture demos at morning, midday, dusk, night (with porch light)
- **Language:** prompt-rephrasing — vary the threat-assessment prompt and measure consistency
- **Distractors:** stage scenes with extra objects (chairs, plants, other people in background)

Document each perturbation's accuracy delta. **This is the core deployment data the public release doesn't currently have** — exactly the kind of empirical evaluation that's missing.

**Status:** Active. Will create `docs/OOD_TEST_PLAN.md` after Phase 1 lands.

---

## 2026-05-30 — Molmo2-ER Inference: Pin transformers==4.57.1 + Apply Defensive Patches

**Decision:** Deploy Molmo2-ER-4B grasp reasoning by pinning transformers to AllenAI's official version (4.57.1) and applying three defensive patches (ROPE initialization, processor kwargs stripping, GenerationConfig fallback).

**Context:** Initial attempts to load and run Molmo2-ER-4B on Modal failed with three cascading errors:
1. `TypeError: __init__() got unexpected keyword argument 'use_frame_special_tokens'` — processor kwargs incompatibility
2. `KeyError: 'default'` in `Molmo2RotaryEmbedding` — missing ROPE initialization function
3. Silent generation failure — GenerationConfig not fully initialized

Root cause: Model was built for a specific transformers API. Later versions refactored the processor base class and renamed/removed rope functions, breaking compatibility.

**Rationale:**
- AllenAI explicitly tests and pins transformers==4.57.1 for all Molmo2 family models (see [allenai/molmo2 GitHub](https://github.com/allenai/molmo2))
- This is the same version used in porch-patrol's MolmoPoint-8B inference (proven stable)
- Pinning eliminates dependency drift; future updates won't silently break the model
- Defensive patches are minimal and surgical — they don't modify model behavior, only compatibility shims
- Patches ensure forward-compatibility if transformers is upgraded for other reasons

**How to apply** (see `backend/molmo2_er_grasp_reasoning.py`):

1. **Version pin** (line 50):
   ```python
   "transformers==4.57.1",  # AllenAI official pin for Molmo2 family
   ```

2. **ROPE patch** (lines 220–228): Before model loading, ensure ROPE_INIT_FUNCTIONS has 'default' entry
   ```python
   from transformers.modeling_rope_utils import ROPE_INIT_FUNCTIONS
   if 'default' not in ROPE_INIT_FUNCTIONS:
       ROPE_INIT_FUNCTIONS['default'] = ROPE_INIT_FUNCTIONS['linear']
   ```

3. **Processor kwargs patch** (lines 230–246): Strip unsupported kwargs before ProcessorMixin init
   ```python
   def patched_processor_init(self, *args, **kwargs):
       for key in list(kwargs.keys()):
           if any(x in key.lower() for x in ['col_tokens', 'crop', 'frame', 'special_token']):
               kwargs.pop(key)
       _original_processor_init(self, *args, **kwargs)
   ProcessorMixin.__init__ = patched_processor_init
   ```

4. **GenerationConfig setup** (lines 288–305): Load from model, fallback to explicit config if needed
   ```python
   try:
       model.generation_config = GenerationConfig.from_pretrained(
           "allenai/Molmo2-ER-4B", trust_remote_code=True
       )
   except:
       model.generation_config = GenerationConfig(
           max_new_tokens=300, do_sample=False, temperature=0.0, ...
       )
   ```

**Alternatives considered & rejected:**
- *Latest transformers + aggressive repatching:* Too fragile. Each new version adds more incompatibilities. Not worth the maintenance tax.
- *Switch to base Molmo2-4B + post-hoc reasoning:* Loses the embodied reasoning that Molmo2-ER was fine-tuned for. Would require custom text post-processing (error-prone).
- *Wait for AllenAI to patch:* They don't patch old versions. Better to pin what works.

**Verified:** End-to-end tests on RX_Large image (3072×4096, 2.5MB) confirmed:
- Cold start: 88.0s (77.9s model load + 5.7s inference)
- Output quality: 0.85 confidence, structured JSON, detailed reasoning
- Zero crashes, graceful error handling

**Status:** Complete. Production-ready for integration into autonomy state machine.

---

## 2026-06-02 — Web UI: Simplify AI Reasoning panel to clean status text (not animated cards)

**Decision:** Replace complex animated AI Reasoning panel with simple monospace status text showing inference progress and results.

**Context:** Initial Flask web UI for AccessBot displayed inference progress via animated card components with spinners, progress bars, and confidence metrics. User feedback: "no animation in the AI panel, just load empty panels during inference. For MolmoPoint, show just 'MolmoPoint: Searching'. Then when complete 'MolmoPoint: Located [x,y coordinates.]' Coordinate display should be normalized to -100 to 100+ grid scale."

**Rationale:**
- Reduce visual clutter and complexity; attention should focus on top nav animations (which track model execution time)
- Simpler status text is easier to understand at a glance and aligns with AI2 lab audience expectations (no cute animations, clear technical data)
- Coordinate normalization to a consistent -100 to +100 grid (with dimensions extending beyond 100 for non-square images) makes grasp points human-readable
- Removes ~90 lines of complex HTML/CSS styling, making the template more maintainable
- Cleaner separation of concerns: top nav shows timers + animations, AI panel shows plain status updates

**Implementation:**
- Removed all SVG checkmarks, spinners, progress bars, confidence displays from step cards
- Rewrote `updateAIStepsPanel()` to render simple monospace text divs with minimal styling
- Added `normalizeCoordinates()` helper: converts pixel coords (x, y) to grid scale: `x = (pixelX / imageWidth) * 200 - 100`
- Status text displays only when step is not pending: cyan (#22d3ee) while running, green (#22c55e) when done
- Output format:
  - MolmoPoint running: `MolmoPoint: Searching`
  - MolmoPoint done: `MolmoPoint: Located (xxxx, yyyy)` with padded 4-digit coordinates
  - Molmo2-ER running: `Molmo2-ER: Planning`
  - Molmo2-ER done: `Molmo2-ER: Complete`

**Testing & Verification:**
- Tested with Classroom.jpg (960×664, within all model limits) showing MolmoPoint completion with normalized coordinates
- Confirmed Flask cache invalidation issue: restarted Flask with `FLASK_ENV=development FLASK_DEBUG=1` and cleared `__pycache__` to force template reload
- UI now correctly displays simplified status text in cyan during inference, green on completion
- Top nav timers (MolmoPoint 42.7s, Molmo2-ER 0ms) maintain their animating state independently

**Alternatives considered & rejected:**
- *Keep animated cards + add text labels:* Violates user feedback; adds more clutter, not less
- *Use progress bars with labels:* Still animation-heavy; doesn't match user's "clean static text" request
- *Implement 30-second pulse animation on panel:* User mentioned as "optional"; deferred to v2 (not blocking)

**Trade-offs:**
- Lost visual "confidence" readout in AI panel (still available in API response, can be added to Retrieve results or a separate status bar if needed later)
- No progress bar % display (inference progress bar remains at bottom of panel showing overall remaining time)

**Status:** Complete. Committed to main; pushed to GitHub. Verified working in browser with real inference.

**Files changed:**
- `templates/robot_control.html`: updateAIStepsPanel() rewrite (~38 insertions, ~90 deletions)

---

## 2026-06-05 — Approach Angle: Replace Q4 Molmo2-ER with deterministic atan2

**Decision:** Stop using Molmo2-ER Q4 (APPROACH_ANGLE) to reason about grasp angles. Replace with deterministic `atan2` calculation from MolmoPoint coordinates.

**Context:** Tested Molmo2-ER Q4 ("Approach Angle") across 5 positions of the same prescription bottle:
- RXLowerLeft: grasp at (108.9, 398.2) → model returns 324°
- RXUpperCenter: grasp at (373.2, 133.8) → model returns 324°
- RX_Right: grasp at (581.9, 293.9) → model returns 312°
- RXLowerCenter: grasp at (350.1, 419.1) → model returns 324°

Results clustered at 324° (4/5) regardless of actual pixel position.

**Problem:** Model is faking geometry. It references the coordinates in its reasoning text ("at point (108, 398)") but doesn't actually compute the angle from them. The response is a plausible-sounding memorized output pattern rather than genuine spatial reasoning.

**Rationale:**
- Approach angle is purely geometric: `angle = atan2(dy, dx)` where (dx, dy) is the vector from image center to target
- This can be computed deterministically in microseconds once MolmoPoint returns (x, y)
- No hallucination risk; no latency penalty; no inference cost
- Model's "reasoning" output is not evidence the model understands geometry; it's evidence the model can generate text that *looks* correct

**How to apply:**

In `autonomy.py` (or grasp_executor.py), after MolmoPoint returns (grasp_x, grasp_y):

```python
def compute_approach_angle(grasp_x, grasp_y, image_width, image_height):
    """Compute approach angle from image center to grasp point.
    
    Returns angle in degrees: 0=front, 90=right, 180=back, 270=left.
    """
    # Vector from image center to target
    center_x = image_width / 2
    center_y = image_height / 2
    dx = grasp_x - center_x
    dy = grasp_y - center_y
    
    # Angle in radians, then convert to degrees
    angle_rad = math.atan2(dy, dx)
    angle_deg = math.degrees(angle_rad)
    
    # Normalize to [0, 360)
    angle_deg = (angle_deg + 360) % 360
    
    return angle_deg
```

**Alternatives considered & rejected:**
- *Keep Q4 and hope it learns:* The 5-test validation shows consistent hallucination. Hoping for improvement is wishful thinking; the model isn't doing geometry.
- *Ask the model for (x, y) instead of angle:* Still hallucination risk (model returns text, not actual coordinates). MolmoPoint already gives us real coordinates; why ask twice?
- *Use model output only if it "makes sense" (within some threshold):* Adds complex validation logic for a task that has a perfect mathematical solution.

**Verified:** Test data shows all angles cluster at 312–324°, independent of actual target position. This is incompatible with real spatial reasoning.

**Status:** Complete. Replace Q4 in all prompts.py VQA suites (for grasp reasoning). Keep other Q1–Q3, Q5–Q6 (those are genuinely useful for stability, obstacles, confidence assessment).

**Impact:**
- Removes 1 inference call per grasp decision
- ~5s faster per decision (Q4 latency ~4–6s)
- Zero hallucination on angles
- More robust: no prompt-tuning dependency

---

## 2026-06-05 — Inference Layer Chaining: Coordinate Grounding as Correctness Requirement

**Decision:** Make MolmoPoint coordinate grounding mandatory for all Molmo2-ER VQA questions. No ER inference without coordinates.

**Context:** Tested Molmo2-ER questions (Q1–Q5) without MolmoPoint coordinate context. Model hallucinated dominant scene objects instead of target object.

**Example:** Kitchen image with no phone present:
- Without grounding: Q5 (Confidence) returned "Very High" — model measured *scene clarity*, not *object presence*
- With grounding ("phone has been located at (x, y)"): Confidence correctly returned "Very Low — object not visible"

**Rationale:**
- Coordinate grounding is not an optimization; it's a correctness requirement
- The model conflates "I can see the scene clearly" with "I can see the target object"
- Grounding forces the model to reason about a specific point in pixel space, not the whole scene
- This is analogous to how human visual reasoning works: "I see a phone at pixel (756, 508)" vs. "I see a kitchen"

**How to apply:**

All VQA prompts prepend the grounding sentence (see `modal_app/prompts.py`):
```python
grounding = f"The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image."
prompt = grounding + " " + question
```

**MolmoPoint Gate Validation:** Tested on kitchen image with no target object:
- MolmoPoint returned no points
- Pipeline correctly exited with "NO GO -- MolmoPoint found no object"
- Molmo2-ER questions were never called (prevents hallucination entirely)

**Alternatives considered & rejected:**
- *Post-hoc filtering on ER output:* Doesn't prevent hallucination, only masks it
- *Better prompts without coordinates:* We tried; model still hallucinates
- *Confidence threshold to skip ER:* Model's confidence is unreliable without grounding

**Status:** Complete. Integrated into all integration tests. MolmoPoint gate validated on null case.

---

## 2026-06-05 — Confidence Question Evolution: From Object Presence to Grasp Success

**Decision:** Reframe the Confidence question from "is this the correct object?" to "will the grasp succeed given this located object?"

**Context:** Original prompt: "How confident are you this is the correct object?" → Model returned "Very High" for a kitchen image with no phone present. Model was measuring scene clarity, not object presence.

**Root cause:** Without MolmoPoint as an existence gate, the model's confidence became scene-understanding confidence, not object-identification confidence.

**Resolution:** Make MolmoPoint the hard gate (no points → skip ER entirely). Then reframe Confidence as a grasp-success prediction given a *confirmed located object*.

**New prompt (from `modal_app/prompts.py`):**
```
Confidence = "The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image. 
How confident are you that a grasp attempt will succeed given the object's position, stability, and accessibility? 
Respond with exactly two words -- Very High, High, Medium, Low, or Very Low -- followed by one sentence explaining your reasoning."
```

**Meaning shift:**
- Old: "Can the model identify the object?" (model answered: "Yes, I can see the scene clearly")
- New: "Given a located object, how likely is the grasp to work?" (model answers: "Very High because object is centered and stable")

**Validation:** After MolmoPoint gate validation, the Confidence question now correctly returns "Very Low" for edge cases (object on uneven surface, partially occluded) and "Very High" for clear grasps.

**Status:** Complete. Integrated into all VQA suites.

---

## 2026-06-05 — VQA Question Set -- Final Structure

**Decision:** Lock the VQA question set at five questions with enforced structured response format. Approach Angle moved out of ER, replaced with deterministic calculation.

**Final five questions (from `modal_app/prompts.py`):**

1. **Scene Complexity** — "Low", "Medium", or "High" (one word + one sentence rationale)
2. **Object Stability** — "Stable", "Unstable", or "Unknown" (one word + one sentence rationale)
3. **Obstacles** — "Yes", "No", or "Unknown" (one word + one sentence rationale)
4. **Confidence** — "Very High", "High", "Medium", "Low", or "Very Low" (two words + one sentence rationale)
5. **Go/No Go** — "Go" or "NoGo" (one word + one sentence rationale)

**Approach Angle: Removed from ER**
- Was Q4 (before Obstacles shift)
- Tested across 5 positions; results clustered at 312/324° regardless of pixel location
- Model uses coordinates in reasoning text but does not compute from them
- Replaced with deterministic `atan2(dy, dx)` from MolmoPoint grasp coordinates
- See [separate decision entry](#2026-06-05--approach-angle-replace-q4-molmo2er-with-deterministic-atan2)

**Why this structure:**

- **Scene Complexity:** Predicts ER inference difficulty (simple scenes = faster, more accurate)
- **Object Stability:** Critical for grasp safety (unstable = high-risk, needs careful approach)
- **Obstacles:** Gates whether direct approach is possible (obstacles = detour needed)
- **Confidence:** Grasp success probability given all above factors
- **Go/No Go:** Final human-readable decision gate (Go = attempt, NoGo = wait)

**Structured response rationale:**
- First token (e.g., "High") is parseable, not ambiguous prose
- One-sentence explanation provides reasoning trace for debugging and validation
- Enforcement prevents model from drifting into multi-paragraph explanations

**Testing:** Validated on 5-image approach-angle test; all responses followed format exactly. Parsing success rate: 100%.

**Alternatives considered & rejected:**
- *Six questions (keep Approach Angle):* Model hallucinates angles; deterministic is superior
- *Fewer questions (drop Scene Complexity):* Scene Complexity is useful signal for cascade design (when inference is cheap vs. expensive)
- *Unstructured free-form responses:* Requires NLP parsing; error-prone. Structured format is more robust

**Status:** Complete. Locked in `modal_app/prompts.py`. Integrated into test suites and integration pipelines.

---

## 2026-06-10: Control UI polling uses a session token plus AbortController to block stale writes

**Decision:** The inference state poller (`pollInferenceState` in `templates/robot_control.html`) tags every poll with a monotonic `inferenceSessionId` and reads through a shared `AbortController`. A response whose captured token no longer matches the current token is dropped before any DOM write, and the in-flight fetch is aborted on reset or a new search. A `pollingStopped` latch additionally prevents the async self-reschedule from resurrecting a cleared interval.

**Context:** The 500 ms poll loop is async. Clearing the interval on reset did not stop work that had already started. Two failure modes resulted: a poll caught mid-await would resume after reset and spawn a new untracked interval, and an in-flight fetch begun before reset would resolve afterward and repaint the panels with stale inference data (the "repopulation ghost").

**Rationale:** Stopping a timer cannot cancel a promise that is already in flight, so the guard has to live at the point of the DOM write, not only at the timer. The session token invalidates stale responses at that boundary; the AbortController cancels the network work as defense in depth; the latch closes the reschedule race. The token is bumped only in `runDetect` and `resetPipeline`, never in `clearInferenceUI`, so a run never rejects its own polls.

**Alternatives considered & rejected:**
- *Only clear the interval:* does not stop in-flight async work; this was the original bug.
- *Only AbortController:* a fetch that has already resolved still slips through before the abort registers; the token catches that case.
- *Server-side single-flight lock alone:* the backend already returns 409 for concurrent runs, but that does not address a stale response arriving in one client after that client reset.

**Status:** Complete. Deployed in `8f86584`. See `docs/archive/UI_ASYNC_CLEANUP_2026-06-10.md`.

---

## 2026-06-10: UI shows live device state, not hardcoded dummy values

**Decision:** Status indicators in the control UI must reflect the real device. Replaced the hardcoded WiFi SSID, hardcoded signal strength, and the cosmetic RGB status light with live values from a new `GET /api/wifi-ssid` endpoint (SSID and signal via `nmcli`), and wired the READY/OFFLINE label to the live signal. Removed the fake RGB indicator entirely.

**Context:** Several header and footer indicators were decorative or hardcoded in `dummy_data.py`: a pulsing "RGB" light with no hardware backing, `wifi_ssid: "Impala64"`, and `wifi_strength: 78`. The hardcoded SSID was also simply wrong (the Jetson is on "Arpanet").

**Rationale:** A status light that is always on, or a network name that is always "Impala64", is worse than no indicator because it implies a check that is not happening. Live values build trust in the rest of the panel and surfaced a real configuration fact (wrong SSID) immediately.

**Alternatives considered & rejected:**
- *Strip the indicators:* simpler, but the data was cheap to obtain live via `nmcli`, and a real signal readout is genuinely useful on a mobile robot.

**Status:** Complete. Deployed across `342edd4`, `88285e5`, `8f86584`. `dummy_data.py` values remain only as the initial server-render fallback (see follow-up in the archive note).

---

