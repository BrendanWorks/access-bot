<img width="515" height="267" alt="AccessBot logo" src="https://github.com/user-attachments/assets/556e64b2-476d-4d53-a587-476686854513" />

# AccessBot

A robot that finds dropped objects and picks them up. It costs less than $1,000 to build. It uses AI2's Molmo models. It works.

**Status (July 2026):** full autonomous retrieve-and-return verified on hardware. The robot searches for a named object, drives to it, grasps it, carries it back to where it started, and sets it down, recording POV video with live state overlays along the way.

## The Problem

I work in paratransit. Someone drops a pen. A phone. Their keys. Because they can't physically bend down, that simple task becomes impossible without help.

This robot solves that. It finds your stuff and picks it up. Even if it's never seen your stuff before.

## How It Works

**MolmoPoint** (AI2) looks at the camera image and does two things at once: identifies what the object is and finds its pixel location in the frame. That's the detection.

**Molmo2-ER** (AI2) takes that same image and that pixel location and plans how to grasp the object. It answers a hard question: given this object at this location and this context, how do I actually grab it? Most vision models describe scenes. Few plan physical actions. Molmo2-ER does both.

The robot executes that plan. It measures distance to the object with a depth camera, drives that distance on wheel-encoder dead reckoning, closes the claw, and drives back the same measured distance to return the object.

That's the whole thing. No complicated state estimation. No inverse kinematics. Just: detect, reason, execute.

## What Makes This Real

This isn't a simulation or a benchmark. It runs on a Jetson Orin Nano with 8GB of VRAM. The depth camera is a consumer Orbbec Astra Pro. The gripper is a single hobby servo driving a $26 claw kit. The chassis is a $38 robot platform.

Everything is off-the-shelf. Everything is sourced from standard hobby robotics suppliers. Nothing is custom-manufactured.

The inference runs through Modal because the Jetson can't fit Molmo's weights locally. That's an honest tradeoff: if you're running larger models, you accept cloud inference. The code handles it cleanly with async job submission, persistent polling, and graceful fallbacks if inference times out.

Cheap hardware also means the software has to distrust it, and that shaped the design more than anything else:

- The wheel encoder freezes while the robot is still rolling, so it can't confirm a stop. The drop step is gated on the **camera** seeing the world hold still instead.
- The motor driver sometimes ignores the first stop command, so stops are resent until the encoder stops advancing.
- Pan and claw share one servo, so aiming is done with the wheels, never the servo, while an object is held.

## The Architecture

<img width="1363" height="624" alt="System architecture" src="https://github.com/user-attachments/assets/e952cfa2-83b7-418e-a620-d86405bdebd2" />

The camera captures RGB and depth frames. MolmoPoint identifies the object and returns pixel coordinates in RGB space. Those coordinates map into depth space, and the depth value at that pixel, captured at scan time, becomes the approach distance. Molmo2-ER runs in parallel and outputs grasp reasoning. The autonomy state machine then chains:

**SCAN** (detect and store the grasp-point depth) → **PAN_CENTER** (if the object is off-center, rotate the chassis until it's centered where depth coverage is reliable) → **APPROACH** (drive the measured distance on encoder feedback, stopping just short so the claw centers on the object) → **ALIGN** → **GRASP** (claw closes and stays closed) → **RETREAT** (drive back the same encoder distance to the start point) → **DROP** (camera-gated: release only once the robot is verifiably still).

At each step, if something is invalid (no detection, no depth, encoder stall), the sequence retries or falls back safely. The robot never moves without confidence.

## Getting Started

Start with [MAP.md](MAP.md), which explains the repo layout, including which code is live and which is quarantined in `legacy/`. [TECH_DEBT.md](TECH_DEBT.md) tracks known issues and what to do about them. Hardware and setup guides live in [docs/guides/](docs/guides/), and [AUTONOMY_README.md](AUTONOMY_README.md) covers the state machine logic.

Test inference locally (no robot needed):

```bash
pip install -r requirements.txt
modal token new
python scripts/test_inference.py path/to/test-image.jpg
```

Run the full system on the Jetson:

```bash
cd ~/access-bot
python3 -u control_ui.py     # -u: unbuffered logs
# Open a browser to http://<jetson-ip>:5002
```

## Known Issues

- **Grip reliability** is the current frontier. The claw occasionally relaxes during the return trip on long carries, suspected to be servo holding-torque fade. The fix under investigation is physical (grippier jaw material, stronger servo), not software.
- The depth-camera subprocess occasionally stalls during long inference calls; a watchdog restarts it automatically and the state machine rides through the gap.

## Why This Matters

The technology for this exists today. Molmo models are available. Jetson hardware is $100. Depth cameras are cheap. Grippers are $26.

The barrier isn't capability. It's someone building it, documenting it, and making it work end-to-end on real hardware with real constraints. That's the work.

Most AI projects live in notebooks. This one moves things. That requires systems thinking: camera integration, motor control, real-time feedback loops, fault tolerance, and a UI that shows what's happening.

People with disabilities shouldn't be dependent on a startup's roadmap or a company's pricing. Someone in a makerspace should be able to build an AccessBot. Someone in a hospital should be able to modify it for their patients.

## License

MIT. Build your own. Modify it. Share it.
