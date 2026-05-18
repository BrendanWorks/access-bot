<img width="508" height="388" alt="AccessBotHero" src="https://github.com/user-attachments/assets/950b2748-8626-4959-ba81-58366697594a" />

# AccessBot

Sub-$600 autonomous bot deploying AI2's MolmoAct2 / Molmo2-ER for context-aware porch theft detection.

> **Goal:** A real-world embodied-reasoning deployment of MolmoAct2 on constrained hardware. The bot watches a porch, distinguishes delivery / pickup / theft, and alerts/deters accordingly.

## Status

✅ **Phase A (Static Guard) Complete** as of 2026-05-15. Full inference pipeline with live visual feedback:
- Two-stage Claude vision + Molmo2-ER classification
- **Live bounding box drawing** on video feed (real-time object annotation)
- OrbbecSDK depth camera integration with real measurements (mm precision)
- Web UI with live video + precision data + 3D coordinates
- Configuration & secrets management via `.env`
- Complete deployment documentation for Jetson Orin Nano

📋 **Next:** Phase B (Active Retrieval) with motor + gripper integration.

**Start Here:** 
- **For quick overview:** [CURRENT_STATUS_2026-05-15.md](CURRENT_STATUS_2026-05-15.md) — What's working NOW
- **For deployment:** [QUICKSTART.md](QUICKSTART.md) 
- **For technical deep-dive:** [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md)

## Architecture

```
┌─────────────────────┐       Wi-Fi / WebRTC       ┌──────────────────────┐
│  Bot                │  ─────────────────────────►│  Modal (A10G)        │
│  Jetson Orin Nano   │                            │                      │
│  • RGB camera (CSI) │                            │  Molmo2-ER           │
│  • Depth camera     │                            │  • vision-language   │
│    (Astra Pro USB)  │                            │  • reasoning         │
│  • motors           │                            │  • returns decision  │
│  • pan-tilt servos  │                            │                      │
│  • audio + LEDs     │  ◄─────────────────────────│                      │
│  • safety stop      │     HTTPS (commands)       │                      │
└─────────────────────┘                            └──────────────────────┘
    ⚡ Distance + 3D detection locally
```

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
