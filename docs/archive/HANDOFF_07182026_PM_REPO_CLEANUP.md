# Handoff: repo cleanup and portfolio prep, July 18 2026 (PM session)

Companion to the morning's golden-runs session. That one made the robot work.
This one made the repository presentable and wrote down what it costs to keep
it that way.

**Nothing in this session touched robot behavior.** Every change was deletion
of dead weight, file moves, or documentation. The last commit verified live on
hardware is tagged `golden-runs-2026-07-18` (`9b3b355`).

**The Jetson has not pulled any of this.** See P0 in TECH_DEBT.md before
trusting the robot again.

---

## Read these first

If you are a new session picking this up, the durable state is in four files.
Prefer them over any handoff doc including this one.

| File | What it holds |
|---|---|
| `.claude/CLAUDE.md` | Auto-loads. Entry point, hardware truths, rules. |
| `MAP.md` | What is live, what is quarantined, Modal dependencies. |
| `TECH_DEBT.md` | Prioritized to-do list with verification steps. |
| `HARDWARE.md` | The actual deployed build. |

---

## What changed, in order

| Commit | What |
|---|---|
| `ac8b0fc` | Added `bot/depth_test.py`, a raw depth diagnostic. Never run on hardware yet. |
| `638bb51` | Phase 1. Deleted tracked junk (~20MB of test JPGs, logs, `yolov8n.pt`, `app.py.bak`). Handoffs to `docs/archive/`, guides to `docs/guides/`. Extended `.gitignore`. |
| `735a44b` | Phase 2. Quarantined the dead generation-1 stack into `legacy/`. 76 files. Added `MAP.md` and `legacy/README.md`. |
| `f0a9f9d` | Phase 2b. Retired `app.py`-era shell scripts and the gen-1 Makefile. Fixed stale entry points in kept scripts. |
| `530c50b` | Corrected `MAP.md` after verifying Modal deployments. |
| `8159e83` | Added `TECH_DEBT.md`. Rewrote `.claude/CLAUDE.md`. |
| `8da97ff` | Rewrote `README.md`. |
| `d193b0a` | Portfolio prep. Removed remaining noise, consolidated docs, quarantined `ui/`, pruned tracked photos, scrubbed the Modal account slug and Jetson credentials from all docs and legacy code. |
| `b142c8a` | Rewrote `HARDWARE.md` from the May shopping list to the deployed build. |
| `afa0f34` | Corrected the camera section. |

Tag `golden-runs-2026-07-18` was pushed as a rollback anchor.

---

## Findings worth keeping

These are the things that were not obvious and cost real time to establish.

**The repo contained two generations of the project.** Generation 1 was the
original "porch patrol" doorbell and package watcher (`bot/main.py`, audio,
lights, motors, safety, notifier). Generation 2 is AccessBot. Import tracing
confirmed nothing live touches gen 1, so it is now in `legacy/`. Three modules
looked legacy but are load bearing and stayed: `voice_commands` (imported by
`control_ui.py`), `arduino_unified` and `servo_controller` (imported by
`bot/robot_controller.py`).

**`porch-patrol-inference` is NOT legacy.** The name is misleading. That Modal
app hosts the live dropped-object endpoint the robot calls on every scan. It
also carries the old doorbell classifier endpoints in the same app. Do not stop
it.

**The robot depends on four deployed Modal apps.** Verified against
`modal app list` and the robot's `.env`:
`porch-patrol-inference`, `molmo-7b-d-api`, `molmo2-er-grasp-reasoning`, and
`molmo2-er-grasp-reasoning-v2`. Both Molmo2-ER versions are load bearing right
now because `control_ui.py` calls v1 and `bot/grasp_executor.py` calls v2.
Consolidating them is TECH_DEBT item 4 and needs the robot to verify.

**`.claude/CLAUDE.md` was actively harmful.** It was two months stale and
described a separate pan servo on its own GPIO pin. There is no pan servo. That
is the exact misconception behind the grasp-retry bug fixed this morning, which
means the file was teaching every new session the belief that caused the bug.
It has been rewritten. This is a good argument for keeping it current.

**`HARDWARE.md` was roughly 80 percent aspirational.** It documented a PCA9685
servo multiplexer, an MPU-6050 IMU, and two pan/tilt servos, none of which were
ever integrated. It also listed a separate IMX219 CSI camera. The build uses
the Astra Pro's built in RGB alongside its depth stream over one USB
connection. The rewritten file documents the real system and folds in the
hardware truths.

**There is no test coverage on live code.** The five tests in `tests/` all
cover the generation-1 doorbell classifier's response parser. Nothing covers
autonomy, depth scaling, retreat math, or grasp sequencing. This is why
refactoring `control_ui.py` is explicitly off the table until that changes.

---

## Security posture, and why the repo is still private

The plan is to make this repo public as a portfolio piece. It is not ready.

The July 18 scrub masked the Modal account slug and the Jetson SSH credentials
across all documentation and quarantined code. Three files still contain the
real account slug because they are live robot code and changing them requires
hardware verification: `control_ui.py`, `bot/grasp_executor.py`, and
`backend/molmo_7b_d_final.py`.

Two things make this more than cosmetic:

1. **The Modal endpoints have no authentication.** The URL is the credential.
   Anyone with it can invoke A100 class GPU apps on the account.
2. **Git history still contains everything.** Scrubbing current files does not
   help. Going public requires a history rewrite.

The full sequence is written up as the "Going public" checklist at the bottom
of `TECH_DEBT.md`. It must be done in one session, with Jetson access,
immediately before flipping visibility.

---

## Off-repo work from this session

**Creative brief for accessbot.org.** Brendan owns the domain and will hand the
brief to bolt.new to design a single page portfolio site, hero video led. The
brief is deliberately **not tracked in git** (the repo goes public, the
marketing material should not). It lives at
`accessbot-org-creative-brief.md` in the repo working directory and is listed
in `.git/info/exclude`.

Key decisions captured in it: the visual language is lifted from the robot's
own Flask control interface (`#1a1a1a` base, `#d4ff00` lime accent, `#4cde80`
status green, uppercase micro labels with letter spacing). The site never says
"hire me" and carries no résumé. Brendan is a product manager rather than an
engineer by title, and the brief instructs that this be demonstrated through
the work rather than stated. It includes an explicit "facts you may state" and
"do not claim" section so the designer cannot invent metrics or overstate
maturity.

---

## Where to start next session

1. **With the Jetson:** work P0 in `TECH_DEBT.md`. Pull, confirm
   `systemctl status porch-patrol` is inactive, smoke test
   `python3 -u control_ui.py`, then a full autonomy run. Only after that is
   deleting `legacy/` on the table.
2. **Without the Jetson:** refresh `DECISIONS.md` with the July milestones
   (camera-gated DROP, encoder-distance RETREAT, the one-servo discovery). It
   is strong portfolio material and it predates all of them.
3. **The actual top priority is physical.** Grip reliability is the only thing
   between this project and being ready to show. Software levers are exhausted.
   Try grippier jaw material or a lighter object. It is a two minute experiment.
