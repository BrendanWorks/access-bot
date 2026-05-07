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
│  • motors           │                            │  Molmo2-ER           │
│  • camera (CSI)     │                            │  • vision-language   │
│  • pan-tilt servos  │                            │  • reasoning         │
│  • audio + LEDs     │                            │  • returns decision  │
│  • safety stop      │  ◄─────────────────────────│                      │
└─────────────────────┘     HTTPS (commands)       └──────────────────────┘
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

## See Also

- [POC_VALIDATION.md](POC_VALIDATION.md) — **Start here.** What's working, the stack, the cost, the failure modes
- [PORCH_PATROL_PLAN.md](PORCH_PATROL_PLAN.md) — Full project plan, BOM, milestones
- [DECISIONS.md](DECISIONS.md) — Running log of decisions and rationale
- [docs/PHASE_0_NEST_VALIDATION.md](docs/PHASE_0_NEST_VALIDATION.md) — Current phase: Nest validation playbook
- [READY_FOR_HARDWARE.md](READY_FOR_HARDWARE.md) — Day-by-day checklist for build week (Phase 2+)
- [docs/HARDWARE_ASSEMBLY.md](docs/HARDWARE_ASSEMBLY.md) — Wiring + assembly guide
- [docs/JETSON_SETUP.md](docs/JETSON_SETUP.md) — JetPack flashing + GPIO/I2C/SPI
- [docs/TEST_SCENARIOS.md](docs/TEST_SCENARIOS.md) — Staged photo plan (used in Phase 0 + later)
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Modal deploy + cost mgmt + troubleshooting
- [MolmoAct2 (AI2)](https://allenai.org/blog/molmoact2)
- [Molmo2-ER-4B on HuggingFace](https://huggingface.co/allenai/Molmo2-ER-4B)
