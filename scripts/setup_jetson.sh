#!/usr/bin/env bash
# Setup script for the Jetson Orin Nano. Run AFTER flashing JetPack 6.x.
# Usage: bash scripts/setup_jetson.sh
set -euo pipefail

echo "==> Updating apt"
sudo apt-get update
sudo apt-get install -y \
    python3-pip python3-venv \
    python3-opencv \
    espeak-ng alsa-utils \
    i2c-tools \
    git build-essential

echo "==> Enabling I2C, SPI, GPIO permissions"
sudo usermod -aG gpio,i2c,spi,dialout "$USER" || true
sudo systemctl enable nvgetty.service || true

# Required for adafruit-blinka on Jetson
echo "==> Installing Jetson.GPIO + Blinka prerequisites"
sudo pip3 install --upgrade pip
sudo pip3 install Jetson.GPIO

# Allow non-root GPIO access
sudo groupadd -f -r gpio
sudo udevadm control --reload-rules && sudo udevadm trigger

echo "==> Installing Python deps for the bot"
pip3 install --user -r bot/requirements.txt

echo "==> Verifying I2C bus (PCA9685 should appear at 0x40 once connected)"
sudo i2cdetect -y -r 7 || true

cat <<'EOF'

==========================================================
Jetson setup complete. Next steps:

  1. Reboot to apply group changes:    sudo reboot
  2. After reboot, source your env:    export PORCH_ENDPOINT_URL=...
  3. Test camera:                       python3 scripts/test_camera.py
  4. Test motors (wheels off floor):    python3 scripts/test_motors.py
  5. Test servos:                       python3 scripts/test_servos.py
  6. Test lights:                       python3 scripts/test_lights.py
  7. Test audio:                        python3 scripts/test_audio.py
  8. End-to-end:                        python3 scripts/test_e2e.py
  9. Run the Flask app:                 python3 -u control_ui.py
==========================================================
EOF
