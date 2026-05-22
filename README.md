<img width="508" height="388" alt="AccessBotHero" src="https://github.com/user-attachments/assets/950b2748-8626-4959-ba81-58366697594a" />

# AccessBot

Sub-$600 autonomous bot deploying AI2's MolmoAct2 / Molmo2-ER for context-aware porch theft detection.

> **Goal:** A real-world embodied-reasoning deployment of MolmoAct2 on constrained hardware. The bot helps people pick things up off the floor.

## Status

✅ **Phase A (Static Guard) Complete** as of 2026-05-21. AI2-first inference pipeline deployed and validated:
- **Primary classifier:** Molmo-7B-D-0924 (AI2, 60-270s latency)
- **Grasp planner:** Molmo2-ER (AI2, 10-11s latency)
- **Fallback:** Claude Opus 4.1 (DEPRECATED, only if Molmo fails)
- **Live bounding box drawing** on video feed (real-time object annotation)
- OrbbecSDK depth camera integration with real measurements (mm precision)
- Web UI with live video + precision data + 3D coordinates
- Async Modal job store with persistent polling ✅
- Fully instrumented latency monitoring ✅
- Complete deployment documentation for Jetson Orin Nano

📋 **Next:** Phase B (Active Retrieval) with motor + gripper integration (target: June 4 demo).

**Start Here:** 
- **For quick overview:** [CURRENT_STATUS_2026-05-15.md](CURRENT_STATUS_2026-05-15.md) — What's working NOW
- **For deployment:** [QUICKSTART.md](QUICKSTART.md) 
- **For technical deep-dive:** [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md)

## Architecture (AI2-First Inference)

```
┌─────────────────────┐    Image (base64)    ┌────────────────────────────┐
│  Bot                │  ─────────────────►  │  Modal (A100-40GB)         │
│  Jetson Orin Nano   │                      │                            │
│  • RGB camera (CSI) │  Stage 0: AprilTag   │  Stage 1: Molmo-7B-D       │
│  • Depth camera     │  (<100ms)            │  (60-270s, AI2)            │
│    (Astra Pro USB)  │  ↓ if no tags        │  ↓                         │
│  • motors           │                      │  Stage 2: Molmo2-ER        │
│  • pan-tilt servos  │                      │  (10-11s, AI2 grasp)       │
│  • audio + LEDs     │  ◄─────────────────  │                            │
│  • safety stop      │    Result + Grasp    │  Fallback: Claude Opus     │
└─────────────────────┘    (JSON)            │  (DEPRECATED, 2-3s)        │
    ⚡ Depth + 3D local      HTTPS/REST        └────────────────────────────┘
```

**Performance (Verified May 2026):**
- Cold start: **255s** (model load + inference)
- Warm start: **60-62s** (per image, subsequent calls)
- Confidence: **0.85** (target >0.70) ✅
- Pipeline latency: 70-280s total (cold to warm)

## Layout

```
porch-patrol/
├── modal_app/         # Cloud GPU inference (Molmo2-ER on Modal)
│   ├── inference.py   # Modal app entry point
│   ├── prompts.py     # Security-scenario prompting
│   └── classifier.py  # Reasoning → decision mapping
├── bot/               # Onboard code (runs on Jetson Orin Nano)
├── scripts/           # Local test/benchmark utilities
├── tests/
└── data/
    ├── test_images/   # Staged porch scenarios (delivery/pickup/theft)
    └── logs/
```

## Quick Start (Cloud Inference)

```bash
# 1. Install deps
pip install -r requirements.txt

# 2. Authenticate Modal
modal token new

# 3. Deploy the inference app
modal deploy modal_app/inference.py

# 4. Test with a staged image
python scripts/test_inference.py data/test_images/example.jpg
```

## Live Visual Feedback

✨ **New (May 15, 2026):** Real-time bounding box annotation on video feed

- **Bounding box:** Green rectangle drawn around detected objects
- **Server-side rendering:** Annotation added before streaming to web UI
- **Jetson-optimized:** Works around broken OpenCV drawing using direct numpy pixel manipulation
- **Live streaming:** MJPEG video with real-time object tracking

## Depth Camera Integration

✨ **New (May 2026):** Astra Pro depth sensor provides precise distance + 3D coordinates

- **Distance measurement:** Millimeter precision at object location
- **3D coordinates:** Camera-relative X, Y, Z for navigation
- **Multiple backends:** pyorbbecsdk (official) + openni-python (fallback)
- **Graceful degradation:** Runs RGB-only if depth unavailable
- **Non-blocking:** Depth captured async, doesn't slow inference

See [DEPTH_CAMERA_SETUP.md](DEPTH_CAMERA_SETUP.md) for full setup and [JETSON_QUICK_START.md](JETSON_QUICK_START.md) for deployment.

## Documentation

**Getting Started (May 2026):**
- [QUICKSTART.md](QUICKSTART.md) — **Read this first.** 3-step deployment, testing roadmap, FAQ
- [DEPLOYMENT.md](DEPLOYMENT.md) — Full Jetson setup guide (400+ lines, comprehensive)
- [VALIDATION.md](VALIDATION.md) — Testing procedures with checklists and troubleshooting

**Molmo Inference Pipeline (NEW - May 21, 2026):**
- [MOLMO_INTEGRATION.md](MOLMO_INTEGRATION.md) — **Molmo-7B-D-0924 classifier integration.** Architecture, API interface, performance characteristics, demo prep
- [MOLMO_TESTING_ON_JETSON.md](MOLMO_TESTING_ON_JETSON.md) — **Comprehensive test procedures.** Warmup, latency testing, fallback behavior, troubleshooting
  - Cold start: 255s (model loading + inference)
  - Warm start: 60-62s per image
  - Confidence: 0.85 ✅

**Technical Reference:**
- [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md) — What's been built, design decisions, performance expectations
- [DEPTH_CAMERA_SETUP.md](DEPTH_CAMERA_SETUP.md) — Astra Pro integration and OrbbecSDK details
- [DECISIONS.md](DECISIONS.md) — Historical decision log

**For Background / Older Phases:**
- [POC_VALIDATION.md](POC_VALIDATION.md) — Original POC (May 6)
- [PORCH_PATROL_PLAN.md](PORCH_PATROL_PLAN.md) — Full project plan
- [READY_FOR_HARDWARE.md](READY_FOR_HARDWARE.md) — Hardware build checklist (Phase 2+)

**External Resources:**
- [MolmoAct2 (AI2)](https://allenai.org/blog/molmoact2)
- [Molmo2-ER-4B on HuggingFace](https://huggingface.co/allenai/Molmo2-ER-4B)
- [Anthropic Claude API](https://docs.anthropic.com/)
