# Jetson Orin Nano Setup

JetPack 6.x (Ubuntu 22.04) is the target. The Super Developer Kit usually ships flashed.

## First Boot

1. Plug into HDMI display + USB keyboard/mouse for initial setup
2. Complete the Ubuntu first-run wizard
3. Connect to Wi-Fi (this is your primary link to Modal)
4. Open a terminal and verify:
   ```bash
   uname -a            # should show aarch64
   nvidia-smi          # GPU should be visible
   sudo apt update
   ```

## Re-flashing (if needed)

If you got the unit pre-flashed with an older JetPack or you bricked it:

1. Get NVIDIA SDK Manager on a separate Linux/Ubuntu machine
2. Put the Jetson in recovery mode (jumper between FORCE_RECOVERY and GND while powering on)
3. Connect via USB-C to the host
4. Run SDK Manager and flash JetPack 6.x

> ⚠️ Allow 1–2 hours for first-time flashing. Don't do this on Day 3 of build week.

## Configure GPIO + I2C + SPI

```bash
# Add yourself to the right groups
sudo usermod -aG gpio,i2c,spi,dialout $USER

# Verify I2C bus is active (Orin Nano user I2C is bus 7)
sudo apt install -y i2c-tools
sudo i2cdetect -y -r 7
# Expect 0x40 to show up once PCA9685 is connected

# Reboot to apply group changes
sudo reboot
```

## Clone the Repo and Run Setup

```bash
git clone <your-repo-url> ~/porch-patrol
cd ~/porch-patrol
bash scripts/setup_jetson.sh
```

## Set the Modal Endpoint URL

After `modal deploy modal_app/inference.py` (from your laptop), it prints a URL. Set it on the bot:

```bash
echo 'export PORCH_ENDPOINT_URL=https://your-url.modal.run' >> ~/.bashrc
echo 'export NTFY_TOPIC=porch-patrol-yourname-secret' >> ~/.bashrc
source ~/.bashrc
```

## Auto-start on Boot (Optional)

Once the bot is reliable, install the systemd service:

```bash
sudo cp systemd/porch-patrol.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now porch-patrol
journalctl -u porch-patrol -f
```

## Verifying the Stack

Run smoke tests in this order:

1. `make bot-test-camera` — captures `data/test_images/camera_test.jpg`
2. `make bot-test-servos` — pan-tilt sweeps; verify no binding
3. `make bot-test-lights` — strip cycles colors and strobes
4. `make bot-test-audio` — speaker plays "greeting / warning / alarm"
5. `make bot-test-motors` — **chassis on blocks!** drives forward/back/turn
6. `make bot-test-e2e` — captures frame, sends to Modal, prints decision

If any step fails, fix before moving on.

## Performance Tuning

- **MAX-N power mode** (Orin Nano Super, 25W): `sudo nvpmodel -m 0 && sudo jetson_clocks`
- Watch thermals: `tegrastats`
- Save power on battery: `sudo nvpmodel -m 1` (15W mode)

## Useful Diagnostics

```bash
# Camera detected by libargus?
ls /dev/video*

# Capture one frame via gstreamer
gst-launch-1.0 nvarguscamerasrc num-buffers=1 ! \
  'video/x-raw(memory:NVMM),width=1280,height=720' ! \
  nvjpegenc ! filesink location=/tmp/test.jpg

# Watch GPU/CPU/thermal
sudo tegrastats

# Check Jetson.GPIO
python3 -c "import Jetson.GPIO as GPIO; print(GPIO.JETSON_INFO)"
```
