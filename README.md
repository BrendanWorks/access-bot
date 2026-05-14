# Porch Patrol

Sub-$600 autonomous bot deploying AI2's MolmoAct2 / Molmo2-ER for context-aware porch theft detection.

> **Goal:** A real-world embodied-reasoning deployment of MolmoAct2 on constrained hardware. The bot watches a porch, distinguishes delivery / pickup / theft, and alerts/deters accordingly.

## Status

✅ **Working POC** as of 2026-05-06. Modal-hosted Molmo2-ER-4B is classifying real porch images via a browser UI. See [POC_VALIDATION.md](POC_VALIDATION.md) for everything — what works, the stack, the cost, the failure modes, and what's next.

🔬 **Phase 0 — Nest validation** is in progress (May 6–13, 2026). Hardware build (Phase 1+) is gated on a measured ≥70% balanced-accuracy threshold on real Nest data.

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

## Depth Camera Integration

✨ **New (May 2026):** Astra Pro depth sensor provides precise distance + 3D coordinates

- **Distance measurement:** Millimeter precision at object location
- **3D coordinates:** Camera-relative X, Y, Z for navigation
- **Multiple backends:** pyorbbecsdk (official) + openni-python (fallback)
- **Graceful degradation:** Runs RGB-only if depth unavailable
- **Non-blocking:** Depth captured async, doesn't slow inference

See [DEPTH_CAMERA_SETUP.md](DEPTH_CAMERA_SETUP.md) for full setup and [JETSON_QUICK_START.md](JETSON_QUICK_START.md) for deployment.

## See Also

- [POC_VALIDATION.md](POC_VALIDATION.md) — **Start here.** What's working, the stack, the cost, the failure modes
- [PORCH_PATROL_PLAN.md](PORCH_PATROL_PLAN.md) — Full project plan, BOM, milestones
- [DECISIONS.md](DECISIONS.md) — Running log of decisions and rationale
- [JETSON_QUICK_START.md](JETSON_QUICK_START.md) — **New.** Copy-paste deployment with depth camera (~20 min)
- [DEPTH_CAMERA_SETUP.md](DEPTH_CAMERA_SETUP.md) — **New.** Complete depth integration guide
- [DEPTH_INTEGRATION_SUMMARY.md](DEPTH_INTEGRATION_SUMMARY.md) — **New.** Implementation summary
- [docs/PHASE_0_NEST_VALIDATION.md](docs/PHASE_0_NEST_VALIDATION.md) — Current phase: Nest validation playbook
- [READY_FOR_HARDWARE.md](READY_FOR_HARDWARE.md) — Day-by-day checklist for build week (Phase 2+)
- [docs/HARDWARE_ASSEMBLY.md](docs/HARDWARE_ASSEMBLY.md) — Wiring + assembly guide
- [docs/JETSON_SETUP.md](docs/JETSON_SETUP.md) — JetPack flashing + GPIO/I2C/SPI
- [docs/TEST_SCENARIOS.md](docs/TEST_SCENARIOS.md) — Staged photo plan (used in Phase 0 + later)
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Modal deploy + cost mgmt + troubleshooting
- [MolmoAct2 (AI2)](https://allenai.org/blog/molmoact2)
- [Molmo2-ER-4B on HuggingFace](https://huggingface.co/allenai/Molmo2-ER-4B)
