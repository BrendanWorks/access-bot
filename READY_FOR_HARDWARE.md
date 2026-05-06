# When the hardware arrives — Run This

A condensed checklist so you can move fast on Memorial Day.

## Pre-arrival (this week)

- [ ] Order all hardware (Jetson FIRST)
- [ ] `pip install -r requirements.txt` on laptop
- [ ] `modal token new` — auth Modal
- [ ] `modal deploy modal_app/inference.py` — get the endpoint URL
- [ ] Stage 10–15 test photos per [TEST_SCENARIOS.md](docs/TEST_SCENARIOS.md)
- [ ] `python scripts/batch_classify.py` — iterate on prompts until ≥75% accuracy
- [ ] Subscribe to ntfy on phone (any topic name, write it down)

## Day Hardware Arrives

- [ ] Unbox + inventory against BOM
- [ ] Charge LiPo to ~11.4V (don't fully charge for storage)
- [ ] Boot Jetson on monitor, complete first-run wizard, get on Wi-Fi
- [ ] `git clone <repo> ~/porch-patrol`
- [ ] `bash scripts/setup_jetson.sh`
- [ ] `sudo reboot`

## Memorial Day — Day 1 (Saturday May 23)

- [ ] Mechanical assembly per [HARDWARE_ASSEMBLY.md](docs/HARDWARE_ASSEMBLY.md)
- [ ] Power system wired, e-stop tested
- [ ] Jetson powers from regulator (multimeter check)
- [ ] First boot of Jetson on bot battery

## Memorial Day — Day 2 (Sunday May 24)

- [ ] Wire L298N control pins
- [ ] Wire PCA9685 + servos
- [ ] Mount + wire camera
- [ ] Wire WS2812B strip
- [ ] Speaker + USB hub working
- [ ] Run all 5 subsystem smoke tests:
  - `make bot-test-camera`
  - `make bot-test-servos`
  - `make bot-test-lights`
  - `make bot-test-audio`
  - `make bot-test-motors` (chassis on blocks)

## Memorial Day — Day 3 (Monday May 25)

- [ ] `export PORCH_ENDPOINT_URL=...`
- [ ] `export NTFY_TOPIC=...`
- [ ] `make bot-test-e2e` — end-to-end works
- [ ] `make bot-run` — main loop runs
- [ ] **First real porch test** — stage one each of: empty / delivery / pickup / theft
- [ ] Pull logs, identify issues, iterate

## Post-Memorial Day (May 26 → June 4)

- [ ] Iterate on prompts based on real-porch failure modes
- [ ] Stage 10+ scenarios for demo footage
- [ ] Record 3–5 min demo video
- [ ] Polish GitHub README, push public
- [ ] Write technical blog post
- [ ] Apply to AI2 + send package via direct outreach

---

## What's Already Done (Pre-hardware)

- ✅ Modal app scaffolded and ready to deploy
- ✅ Bot software stack written (motors, camera, servos, lights, audio, safety)
- ✅ Main loop with watchdog, e-stop, structured logging
- ✅ Test scripts for every subsystem
- ✅ Setup script for Jetson
- ✅ Systemd service for autostart
- ✅ Hardware assembly guide
- ✅ Test scenario plan
- ✅ Deployment + troubleshooting docs
- ✅ Makefile for common tasks
- ✅ Push notifications via ntfy
- ✅ Mock-hardware mode for laptop dev (`PORCH_MOCK=1`)

You should be able to start integrating the moment hardware lands.
