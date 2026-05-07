# Porch Patrol — Open VLM Security Bot

A sub-$600 autonomous bot deploying AI2's MolmoAct2 / Molmo2-ER for context-aware porch theft detection.

## Why This Project

**Goal:** Validate an open-source embodied-reasoning model in a real-world security scenario, on constrained hardware.

**The thesis:** Porch theft detection requires *context-dependent social judgments* (delivery vs. pickup vs. theft) that are exactly the kind of task an embodied-reasoning VLM should be good at. Most published evaluations of these models focus on manipulation tasks; this project tests a different application class on real-world data.

**What's interesting here:**
- New domain — most VLA/VLM evaluations focus on manipulation. Security / social reasoning is undertested.
- Constrained hardware — frontier robotics demos use $5k+ rigs; this targets sub-$600 kit.
- Real deployment data — failure modes, latency, sim-to-real gap, all measured on real porch events.
- Visual trace steering applied to navigation rather than manipulation.
- A reproducible pipeline that anyone with a porch camera can replicate.

---

## Architecture

### Compute Strategy: Hybrid (Bot + Modal Cloud GPU)

- **Bot (Jetson Orin Nano 8GB):** motor control, safety stop, obstacle avoidance, video streaming
- **Modal (A10G or A100):** Molmo2-ER inference, reasoning loop, served as a Modal app
- **Comms:** Wi-Fi + WebRTC for video, WebSocket/HTTPS for control commands

**Why this works:** Modal handles the heavy compute (4B-param VLM doesn't run usefully on Jetson alone), eliminates local hardware setup, and uses tooling already familiar from prior work. Latency budget: ~400–600ms round-trip → ~2 Hz reasoning, sufficient for porch-scale decisions.

**Cost estimate:**
- A10G at ~$1.10/hr
- Active dev/test: ~100–200 hours over 10 weeks = **$110–220**
- Use `keep_warm=1` during test sessions, spin down idle
- Comparable to buying a used GPU, no hardware risk

**Fallback:** Quantized onboard inference (INT4 on Jetson) for offline demo mode — slower but autonomous, useful as a "no Wi-Fi" demo and shows full deployment range.

### Software Stack

| Layer | Tool |
|-------|------|
| Robot OS | ROS2 Humble (or custom Python if simpler) |
| Vision model | `allenai/Molmo2-ER` via HuggingFace |
| Inference platform | Modal (serverless A10G/A100) |
| Inference server | Modal app with FastAPI endpoint |
| Bot ↔ Modal comms | HTTPS + WebRTC video streaming |
| Motor control | Adafruit MotorKit / ROS2 nav |
| Notifications | Pushover or ntfy.sh |

---

## Hardware BOM (Locked)

| Item | Cost |
|------|------|
| Jetson Orin Nano 8GB Dev Kit | $249 |
| Arducam IMX219 Wide-Angle (160°) CSI camera | $35 |
| 256GB MicroSD (Samsung Pro Endurance) | $25 |
| Yahboom 4WD aluminum chassis (with motors) | $90 |
| L298N motor driver | $10 |
| Pan-tilt kit with MG90S metal-gear servos | $30 |
| PCA9685 16-channel servo driver | $10 |
| Mini USB speaker (Logitech S150 or similar) | $20 |
| WS2812B LED strip (1m) | $15 |
| 3S LiPo 5000mAh battery | $35 |
| Pololu D24V60F5 5V/6A regulator | $20 |
| LiPo balance charger | $20 |
| Powered USB hub (4-port) | $15 |
| M3 standoffs/screws kit | $15 |
| Jumper wires + JST connectors | $10 |
| Emergency stop button (lever switch) | $8 |
| **Total** | **~$607** |

---

## Demo Scenarios (Phased)

### Phase A — Static Guard (MVP)
Bot stationary near package. Detects approach, classifies intent, activates lights + audio if threat detected, sends push alert.

### Phase B — Patrol Mode
Bot follows a defined route via visual trace steering. Reasons about each scene as it patrols. Returns to package between loops.

### Phase C — Active Deterrence
Tracks suspicious individuals. Audio warnings ("Hello, owner has been notified."). Logs evidence (video clip + reasoning chain).

---

## Success Metrics

### Functional
- ≥75% accuracy distinguishing delivery / pickup / theft scenarios
- End-to-end reasoning latency under 3 seconds
- 30+ minute autonomous runtime per battery

### Hardware
- Total BOM under $550
- Operates in real outdoor conditions (porch/driveway)

### Public Deliverables
- Public GitHub repo with code, BOM, build instructions
- 3–5 min video demo with real test scenarios
- Technical writeup documenting findings (latency, failure modes, prompt engineering, generalization)

---

## Phases & Milestones (Nest-First, Decision-Gated Plan)

**Approach:** Validate the AI on real Nest footage before committing to hardware. Robot build is contingent on Phase 0 decision gate. Final demo target remains a hybrid Nest + robot system ("Path B").

### Phase 0 — Nest Validation (May 6–13) — ~7 days

**Hypothesis:** Molmo2-ER-4B can classify real porch events (delivery / pickup / suspicious / theft) at ≥70% balanced accuracy on a labeled test set drawn from the user's actual Nest camera.

- [ ] Set up Modal account + deploy `inference.py`
- [ ] Capture ~30 Nest event clips covering all classes (deliveries, pickups, passersby, ideally one staged "theft")
- [ ] Extract 1–2 frames per event into `data/test_images/`
- [ ] Label each frame with ground-truth class
- [ ] Run `scripts/batch_classify.py`; record per-class accuracy + confusion matrix
- [ ] Iterate `modal_app/prompts.py` based on failure modes
- [ ] **Decision gate evaluation (target: May 13)**

**Decision gate outcomes (pre-registered):**

| Result | Action |
|--------|--------|
| ≥70% balanced accuracy | ✅ Proceed to Phase 1 — order hardware |
| 50–70% | 🔄 One more week of prompt iteration; gate re-evaluated May 20 |
| <50% | ❌ Pivot to Nest-only deployment as v1 |

### Phase 1 — Hardware Order + Software Prep (May 13–22) — ~10 days

*Contingent on Phase 0 gate passing.*

- [ ] Order all hardware (Jetson FIRST — see [BOM](#hardware-bom-locked))
- [ ] Polish Modal app + prompts based on real Nest data findings
- [ ] Verify bot software stack against finalized prompts
- [ ] Mock end-to-end pipeline using laptop webcam (covers `bot/main.py`)
- [ ] Pre-build prep: print/order any custom mounts, prep wiring harnesses

### Phase 2 — Memorial Day Build Sprint (May 23–26) — 3 full days

**Full-time push with retired ME/EE engineer**

- [ ] Day 1: Chassis + Jetson mount, power system, e-stop
- [ ] Day 2: Camera, audio, lights, pan-tilt mount + wired
- [ ] Day 3: End-to-end test — bot → Modal → alerts → reaction

### Phase 3 — Hybrid Demo & Polish (May 27–Jun 4) — ~9 days

- [ ] Run hybrid system on porch (Nest streams events → Modal reasons → bot reacts physically)
- [ ] Capture clean demo footage with real and staged scenarios
- [ ] Edit 3–5 min demo video
- [ ] Clean GitHub repo
- [ ] Technical writeup including Phase 0 validation data + decision-gate methodology
- [ ] Publish

**Target ship date: June 4, 2026.**

### Fallback (if Phase 0 gate fails)

- v1 ships as Nest-only AI deployment (no robot build)
- Honest writeup of accuracy ceiling, failure modes, and limits of the underlying model on this task
- Still a useful contribution: a labeled real-world porch dataset + benchmark a published model against it

---

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Inference too slow even on desktop GPU | Quantization (INT8/INT4), or use smaller Molmo variant |
| Outdoor lighting/weather breaks vision | Phase A indoor demo as fallback |
| Hardware integration delays | Use proven chassis (well-documented kits) |
| Model doesn't generalize to security context | Pivot to clearly-staged demos; document the gap honestly — the failure-mode data is itself a useful contribution |
| Time overrun | Ship Phase A only; cut B/C if needed |
| Demo coverage too narrow | Stage diverse scenarios with friends/family acting |

---

## Constraints & Resources (Locked)

- ✅ **Compute:** Modal serverless GPU (A10G/A100)
- ✅ **Test environment:** Home porch
- ✅ **Time:** Evenings + weekends, plus full-time Memorial Day weekend (May 23–26)
- ✅ **Hardware help:** Retired ME/EE engineer mentor
- ✅ **Background:** Some robotics experience
- ✅ **Deadline:** Ship publicly by ~June 4, 2026 (30 days)

---

## Next Steps

1. Set up Modal + deploy `inference.py`
2. Begin Nest event capture (Phase 0)
3. Hardware order remains paused until decision gate (target May 13)
