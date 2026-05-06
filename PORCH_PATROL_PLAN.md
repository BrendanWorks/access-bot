# Porch Patrol — MolmoAct2 Security Bot

A sub-$500 autonomous bot deploying AI2's MolmoAct2 to detect and deter porch theft via context-aware embodied reasoning.

## Why This Project

**Goal:** Portfolio piece to land a job at AI2.

**The pitch to AI2:** "I deployed MolmoAct2 on a $500 mobile platform to solve porch theft — a real, common problem requiring context-dependent social judgments (delivery vs. pickup vs. theft). Here's what worked, what failed, and what I think MolmoAct2 needs next."

**Why AI2 will care:**
- New domain — they've validated manipulation, not security/social reasoning
- Constrained hardware — they showcase $5k+ rigs; this proves it works on cheap kit
- Real deployment data — failure modes, latency, sim-to-real gap
- Visual trace steering applied to navigation, not just manipulation
- Demonstrates self-directed engineering with their open release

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

### AI2-Facing Deliverables
- Public GitHub repo with code, BOM, build instructions
- 3–5 min video demo with real test scenarios
- Technical blog post documenting findings (latency, failure modes, prompt engineering, generalization)
- Direct outreach to AI2 robotics team with the package

---

## Phases & Milestones (30-Day Compressed Plan)

**Constraint:** Apply to AI2 in 30 days. Scope cut to Phase A (Static Guard) only.

### Week 1 — Software Prep & Hardware Ordering (May 5–12)
- [ ] **Day 1: Order all hardware** (no delays — this is critical)
- [ ] Set up Modal account + verify GPU access (A10G)
- [ ] Get Molmo2-ER running on Modal — first inference call
- [ ] Build prompting framework for security scenarios (delivery/pickup/theft classification)
- [ ] Set up GitHub repo + project skeleton
- [ ] Write image classification test cases against staged photos

### Week 2 — Software Foundation (May 13–22)
- [ ] Bot software stack scaffolded (even before hardware arrives)
- [ ] Motor control library prepped + tested in simulation
- [ ] Video streaming pipeline (bot → Modal endpoint)
- [ ] Audio output module (text-to-speech for warnings)
- [ ] Push notification system (Pushover/ntfy.sh)
- [ ] Mock end-to-end pipeline using laptop webcam

### Week 3 — Memorial Day Build Sprint (May 23–26)
**Full-time push with retired ME/EE engineer**
- [ ] Day 1: Chassis assembly + Jetson mounting
- [ ] Day 1: Power system + emergency stop wired
- [ ] Day 2: Camera, audio, lights mounted + wired
- [ ] Day 2: First teleop drive
- [ ] Day 3: End-to-end integration — bot to Modal to alerts
- [ ] Day 3: First real porch test

### Week 4 — Test, Polish, Ship (May 27–Jun 4)
- [ ] Stage 8–10 test scenarios (delivery/pickup/theft variants)
- [ ] Capture clean demo footage
- [ ] Edit 3–5 min demo video
- [ ] Clean GitHub repo (README, BOM, build guide, code)
- [ ] Write technical blog post (deployment lessons, latency, failure modes)
- [ ] AI2 outreach: email + apply via standard channels

**Target ship date: June 4, 2026.**

---

## Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Inference too slow even on desktop GPU | Quantization (INT8/INT4), or use smaller Molmo variant |
| Outdoor lighting/weather breaks vision | Phase A indoor demo as fallback |
| Hardware integration delays | Use proven chassis (well-documented kits) |
| MolmoAct2 doesn't generalize to security context | Pivot to clearly-staged demos; document the gap honestly — AI2 will still value the data |
| Time overrun | Ship Phase A only; cut B/C if needed |
| Demo coverage too narrow | Stage diverse scenarios with friends/family acting |

---

## Constraints & Resources (Locked)

- ✅ **Compute:** Modal serverless GPU (A10G/A100)
- ✅ **Test environment:** Home porch
- ✅ **Time:** Evenings + weekends, plus full-time Memorial Day weekend (May 23–26)
- ✅ **Hardware help:** Retired ME/EE engineer mentor
- ✅ **Background:** Some robotics experience
- ✅ **Deadline:** Apply to AI2 by ~June 4, 2026 (30 days)

---

## Next Steps

Once questions above are answered:
1. Finalize BOM and order hardware
2. Set up dev environment in parallel
3. Begin Phase 1
