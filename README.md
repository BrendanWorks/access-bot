<img width="515" height="267" alt="AccessBot logo" src="https://github.com/user-attachments/assets/556e64b2-476d-4d53-a587-476686854513" />

# AccessBot

AccessBot is a small wheeled robot that finds a named object on the floor, drives to it, picks it up with a single-servo claw, and brings it back to where it started. It is built for people who cannot bend down to pick up something they dropped. It uses two Ai2 models, MolmoPoint and Molmo2-ER, and off-the-shelf hobby hardware.

All model inference runs in the cloud on Modal. The Jetson on the robot handles cameras, motor control and the web UI, and calls Modal over HTTPS. No model runs on the robot.

## Current status

What works on hardware:

- Pointing at a named object in the RGB frame with MolmoPoint (open vocabulary: you type what to look for).
- Reading the depth at that point during SCAN and storing it as the drive distance.
- Driving straight ahead that distance on wheel-encoder dead reckoning, closing the claw, reversing the same distance, and opening the claw once the camera shows the robot has stopped. The demonstrated case is an object roughly straight ahead of the robot.
- Manual drive, claw control, emergency stop, live RGB and depth view, and POV video recording with state overlays, all from the Flask web UI.

Experimental:

- PAN_CENTER: if there is no valid depth at the detected pixel (common near the frame edges), the robot turns in short, fixed-duration, open-loop pulses and re-runs MolmoPoint until the object is near the image center. There is no gyro or IMU, and the pulse length is an untuned starting value. If it cannot center the object in 8 pulses, it proceeds to APPROACH anyway.
- The Molmo2-ER decision gate. It runs and its result is logged and shown in the UI, but it does not stop the robot. A NO_GO result is overridden in `bot/autonomy.py` so the approach and grasp can be tested. Molmo2-ER also reports obstacles and returns NO_GO (path_blocked) on clear floors (10 of 10 trials on December 2 2026).
- Voice commands (`bot/voice_commands.py`).
- Headless autonomy (`run_autonomy.py`). TODO: confirm whether this has been run on the current build.

Not built:

- Grasp verification. The code compares depth before and after the grasp, but at grasp range the object fills the frame and the check reports failure even on good grasps. Its result is logged and ignored. There is no tactile or current sensing.
- Heading control or alignment. ALIGN logs the approach angle and passes through. Nothing corrects heading during the drive.
- Navigating to a home position. The robot returns by reversing the distance it drove. The DELIVER state is a stub.
- Obstacle detection during motion. Depth is read once, at SCAN.

## Pipeline

1. **Camera.** An Orbbec Astra Pro provides RGB (requested at 1280x720 through OpenCV) and depth. Depth is read by `depth_wrapper`, a small C++ program built on OrbbecSDK that streams frames to Python over a pipe (`concurrent_capture.py`). A watchdog restarts it if it stalls.
2. **MolmoPoint** (`allenai/MolmoPoint-8B`). The Jetson sends the RGB frame and the object name. The Modal app prompts `Point to the <object>.` and returns pixel coordinates, and the first point is used as the grasp point. MolmoPoint does not classify the scene; it locates the object you named. SCAN retries up to 3 times if nothing is found.
3. **Depth lookup.** The RGB pixel is mapped to the depth frame by scaling x and y proportionally. There is no RGB-to-depth registration (hardware alignment was attempted and the camera firmware rejected it), so near the frame edges the depth sample can be off target or missing.
4. **Molmo2-ER** (`allenai/Molmo2-ER`). Five questions are sent one after another, each with the object name and the MolmoPoint coordinates in the prompt: scene complexity, object stability, obstacles, confidence, and go or no-go. The first word of each answer is parsed. Molmo2-ER checks the scene; it plays no part in navigation.
5. **Decision gate.** Rules in `bot/grasp_executor.py`: obstacles "yes" gives NO_GO, an unstable object gives CAUTION, low confidence gives NO_GO, a model "NoGo" gives NO_GO, and anything else gives GO. As noted above, the result does not currently gate motion.
6. **Motion.** State machine in `bot/autonomy.py`: SCAN, PAN_CENTER (if needed), APPROACH, ALIGN, GRASP, RETREAT, DROP. APPROACH drives the stored depth distance plus a fixed offset (`APPROACH_STANDOFF_MM`) using the rear-left wheel encoder. The encoder can freeze while the robot is still rolling, and the motor driver sometimes ignores the first stop command, so stops are re-sent and DROP waits until consecutive camera frames show no motion.
7. **Grasp.** The claw servo is commanded to a fixed angle (`GRASP_CLAW_ANGLE` in `bot/robot_controller.py`) and held closed through RETREAT.

The code also computes an `approach_angle` as `atan2` of the grasp point's pixel offset from the image center. It is a direction in the image plane, not a physical gripper or chassis angle, and nothing uses it to steer. It is logged and shown in the UI.

Navigation does not use Molmo2-ER. It uses MolmoPoint's point (PAN_CENTER turns toward it when depth is missing), the depth camera's distance at that point, and the wheel encoder.

Non-Ai2 code still in the repo: `bot/inference_client.py` holds an older pipeline with a Claude (Anthropic API) fallback classifier, an AprilTag detector, and a Molmo-7B-D classifier (`backend/molmo_7b_d_final.py`). The live entry points create this client but never call it, so none of these run. The module still imports the `anthropic` package when it loads.

## Hardware

| Part | What is used |
|---|---|
| Compute | NVIDIA Jetson Orin Nano 8GB, JetPack 6.x |
| Camera | Orbbec Astra Pro (RGB and depth over one USB connection), plugged directly into the Jetson |
| Microcontroller | Arduino Mega 2560, USB serial at 9600 baud |
| Chassis | XiaoR Geek 4WD with 4 TT motors. TODO: confirm motor driver board model |
| Odometry | One encoder, on the rear-left wheel |
| Gripper | Swaytail metal claw driven by one hobby servo on Arduino pin 2 |
| Power | Two separate packs. Logic: Volume Power 4S 14.8V 6500mAh LiPo, latching E-stop in its main line, LM2596 buck converter to a shared 5V rail. Drive: the 4 motors run on their own battery pack, charged with a 2670-2U USB charger |

Things the code's naming does not tell you:

- There is one servo, and it opens and closes the claw. Code and docs that mention a pan servo mean this same servo, so writing a "pan" angle opens the claw. Turning is done with the wheels.
- The Jetson, the Astra Pro and the servo share the LM2596 5V rail. The drive motors do not; they have their own pack. A servo straining at a high close angle can brown out the rail and lose its grip. The grasp angle is set low (30) for this reason. A separate servo regulator is the intended fix.
- The Astra Pro's depth field of view is narrower than its RGB field of view, so an object near the edge of the RGB frame may have no depth reading.
- The depth camera's minimum range is about 300mm. Once the object is in the claw it is inside that range, so RETREAT and DROP do not use depth.

Parts cost: $647.43, excluding tax and shipping. Breakdown in [HARDWARE.md](HARDWARE.md#cost).

## Setup and run

### 1. Deploy the inference apps to Modal

From a computer with the Modal CLI:

```bash
pip install -r requirements.txt
```

```bash
modal token new
```

```bash
modal deploy modal_app/inference.py
```

```bash
modal deploy modal_app/molmo2_er.py
```

`modal_app/inference.py` deploys the app `porch-patrol-inference` (MolmoPoint, on an A100-40GB). `modal_app/molmo2_er.py` deploys `molmo2-er-grasp-reasoning-v2` (Molmo2-ER, on an A100). Both scale to zero when idle, so the first call after a quiet period waits for a cold start.

Both apps require Modal proxy auth (`requires_proxy_auth=True`), so a request without a valid proxy token is rejected before it reaches a GPU. Create a proxy token for the robot:

```bash
modal workspace proxy-tokens create
```

The robot reads the endpoint URLs and the token from `.env` in the repo root. Copy `.env.example` to `.env` on the Jetson and fill in `DROPPED_OBJECT_ENDPOINT`, `MOLMO2ER_ENDPOINT`, `MODAL_PROXY_KEY` and `MODAL_PROXY_SECRET`. `bot/endpoints.py` loads it.

### 2. Flash the Arduino firmware

Open `bot/m2_motor_controller/m2_motor_servo_controller/m2_motor_servo_controller.ino` in the Arduino IDE and upload it to the Mega 2560. It drives the four motors, reads the encoder and controls the claw servo over one serial link. Command reference: [FIRMWARE.md](FIRMWARE.md).

### 3. Prepare the Jetson

Clone this repo on the Jetson, then from the repo root:

```bash
bash scripts/setup_jetson.sh
```

OpenCV comes from JetPack; do not pip install it. TODO: the live app also needs Flask, pyserial and numpy, plus `anthropic` because of the import noted above, and `bot/requirements.txt` does not list them. Confirm the exact install steps on the current Jetson.

Install OrbbecSDK to `~/OrbbecSDK` (TODO: SDK version), then build the depth reader from the repo root:

```bash
g++ -std=c++17 \
    -I"$HOME/OrbbecSDK/include" \
    -L"$HOME/OrbbecSDK/lib/arm64" \
    -o depth_wrapper \
    depth_wrapper.cpp \
    -lOrbbecSDK -lz -Wl,-rpath,"$HOME/OrbbecSDK/lib/arm64"
```

`build_depth_wrapper.sh` runs the same command. `-lz` is required because the wrapper checksums each frame with zlib's CRC32, and the rpath lets the binary find `libOrbbecSDK` at runtime. `control_ui.py` expects the binary at `./depth_wrapper`.

### 4. Run

On the Jetson, from the repo root:

```bash
python3 -u control_ui.py
```

`-u` keeps log output unbuffered. The UI is served on port 5002 on all network interfaces with no authentication, so anyone on the same network can drive the robot. Run it on a network you trust.

### Tests

```bash
make test
```

This runs `tests/`, which currently covers only a parser from an earlier version of the project. There are no tests for the autonomy or grasp code.

## Known limitations

- Grip reliability. The claw has released objects partway through RETREAT. The cause is believed to be the shared 5V rail browning out under servo stall current, not the grip angle.
- Dead reckoning only. Distance comes from one wheel encoder, heading is not measured, and the approach offset (`APPROACH_STANDOFF_MM`) is a calibration guess that has not been checked with a ruler.
- Depth is read once at SCAN, from an unregistered depth frame, and the robot drives blind after that.
- The Molmo2-ER gate is advisory only, and it has a known false positive on clear floors.
- MolmoPoint sometimes returns no point on a clear scene. SCAN retries 3 times; the manual search in the UI does not retry.
- The depth subprocess occasionally stalls. A watchdog restarts it.
- `/api/autonomy/start` runs the whole sequence inside the HTTP request, so the UI gets no response until the run ends. A lock rejects a second start while one is running.
- Inference latency: TODO.
- Success rate: TODO.

## Roadmap

- A separate regulator for the servo, then re-test grip.
- Gate motion on the Molmo2-ER decision once the clear-floor false positive is fixed.
- Make `/api/autonomy/start` return immediately and run in the background.
- Validate PAN_CENTER so off-center objects can be picked up.

See [TECH_DEBT.md](TECH_DEBT.md) for the full list and [MAP.md](MAP.md) for which code is live and which is in `legacy/`.

## License

The code in this repository is released under the MIT License. See [LICENSE](LICENSE). The models it calls are licensed separately by Ai2: MolmoPoint-8B and Molmo2-ER are Apache 2.0, and the MolmoPoint-8B model card asks for use in line with Ai2's Responsible Use Guidelines.
