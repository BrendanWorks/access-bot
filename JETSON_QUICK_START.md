# Jetson Quick Start: AccessBot with Depth Camera

**Total time: ~20 minutes**

Quick copy-paste commands to get AccessBot running on Jetson Orin Nano with Astra Pro depth camera.

## Prerequisites

- ✅ Jetson Orin Nano with JetPack 5.x+
- ✅ SSH access to Jetson
- ✅ Astra Pro USB camera connected
- ✅ .env file with API keys (from dev machine)

## 1. SSH to Jetson

```bash
ssh jetson@<jetson-ip-address>
# or: ssh jetson@192.168.1.100
```

## 2. Clone or Update Repository

### First time (clone):
```bash
cd ~
git clone <repo-url> porch-patrol
cd porch-patrol
```

### Already cloned (update):
```bash
cd ~/porch-patrol
git pull origin main
```

## 3. Install Python Dependencies

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install dependencies
pip install -r requirements.txt

# Install numpy separately (sometimes needed)
pip install numpy
```

**Note:** opencv-python and Jetson.GPIO should be pre-installed via JetPack. Skip if errors.

## 4. Install Depth Camera SDK

Choose ONE option:

### Option A: Modern approach (recommended)
```bash
# Install Orbbec official SDK
sudo apt-get update
sudo apt-get install -y libusb-1.0-0-dev libudev-dev
pip install pyorbbecsdk

echo "✓ pyorbbecsdk installed"
```

### Option B: Fallback approach
```bash
# Install OpenNI2
sudo apt-get install -y libopenni2-0 libopenni2-dev
pip install openni-python

echo "✓ openni-python installed"
```

## 5. Set Up USB Permissions

Allow unprivileged access to Astra camera:

```bash
# Create udev rule
sudo tee /etc/udev/rules.d/50-astra.rules > /dev/null << 'EOF'
# Astra Pro (2bc5:0403)
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0403", MODE="0666", GROUP="users"

# Astra Pro HD (2bc5:0501)
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0501", MODE="0666", GROUP="users"
EOF

# Reload udev
sudo udevadm control --reload-rules
sudo udevadm trigger

# Verify camera is detected
lsusb | grep 2bc5
# Expected: Bus 001 Device 007: ID 2bc5:0403 Orbbec Astra Pro
```

## 6. Copy Configuration

```bash
# Copy .env from dev machine to Jetson
# On your laptop:
scp .env jetson@<jetson-ip>:~/porch-patrol/

# Or manually create it on Jetson:
cd ~/porch-patrol
cp .env.example .env
nano .env
# Fill in: ANTHROPIC_API_KEY, DROPPED_OBJECT_ENDPOINT, PORCH_ENDPOINT_URL
```

## 7. Test Components Individually

### Test RGB camera:
```bash
cd ~/porch-patrol
source venv/bin/activate
python3 << 'EOF'
import cv2
cap = cv2.VideoCapture(0)
ret = cap.isOpened()
print("✓ RGB camera OK" if ret else "❌ RGB camera failed")
cap.release()
EOF
```

### Test depth camera:
```bash
python3 -m bot.test_depth_camera
# Expected: "Depth camera test successful!"
```

### Test with mock (no hardware):
```bash
python3 -m bot.test_depth_camera --mock
# Expected: Uses generated depth data
```

### Test inference pipeline:
```bash
python3 -m bot.test_inference data/test_images/Mug.jpg
# Or with mock:
PORCH_MOCK=1 python3 -m bot.test_inference --mock data/test_images/Mug.jpg
```

## 8. Run Flask Web UI

```bash
cd ~/porch-patrol
source venv/bin/activate
python3 app.py

# Expected output:
# ✓ RGB camera capture thread started
# ✓ Depth camera initialized with pyorbbecsdk
# ✓ Depth camera capture thread started
# AccessBot UI running on http://0.0.0.0:5000
```

Open browser and navigate to: `http://<jetson-ip>:5000`

- Click "Locate Object"
- Results should show:
  - Object Type
  - Confidence
  - **Distance** (in meters)
  - **3D Position** (X, Y, Z in mm)

## 9. Optional: Enable Auto-Start (systemd)

Run on boot:

```bash
# Update systemd service file
sudo tee /etc/systemd/system/porch-patrol.service > /dev/null << 'EOF'
[Unit]
Description=AccessBot Porch Patrol
After=network.target

[Service]
Type=simple
User=jetson
WorkingDirectory=/home/jetson/porch-patrol
ExecStart=/home/jetson/porch-patrol/venv/bin/python3 /home/jetson/porch-patrol/app.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable porch-patrol
sudo systemctl start porch-patrol

# Check status
sudo systemctl status porch-patrol

# View logs
sudo journalctl -u porch-patrol -f
```

## Troubleshooting

### "No module named 'openni'" or "No module named 'pyorbbecsdk'"

```bash
# Reinstall in activated venv
source venv/bin/activate
pip install pyorbbecsdk
# or
pip install openni-python
```

### "No devices found" from depth camera

```bash
# Check USB connection
lsusb | grep 2bc5
# If empty: reconnect USB cable

# Check permissions
ls -la /dev/bus/usb/001/ | grep 007
# Should be readable (r--r--r-- or rw------- with user=jetson)

# Reload udev rules and retry
sudo udevadm control --reload-rules
sudo udevadm trigger
```

### "Could not initialize camera" from Flask

```bash
# Check if camera is in use
lsof /dev/video0

# Check cv2 installation
python3 -c "import cv2; print(cv2.__version__)"
# Should print version (likely 4.5.x or newer)
```

### Flask app won't start

```bash
# Check Python version
python3 --version
# Should be 3.9+

# Check if port 5000 is in use
sudo lsof -i :5000
# If used, either kill process or use different port

# Run with debug output
python3 app.py 2>&1 | tee debug.log
```

### Depth values all zeros

See "Troubleshooting" section in [DEPTH_CAMERA_SETUP.md](DEPTH_CAMERA_SETUP.md#troubleshooting)

## Next Steps

### 1. Monitor logs in production
```bash
sudo journalctl -u porch-patrol -f --output cat
```

### 2. Adjust camera calibration
Edit `bot/config.py` to fine-tune depth intrinsics for better 3D accuracy

### 3. Implement navigation
Use distance measurements to drive motors toward detected objects

### 4. Test full pipeline
```bash
# Run main bot loop (not just web UI)
python3 -m bot.main
```

## Performance Notes

- **RGB capture:** ~30 FPS
- **Depth capture:** ~10 FPS (separate thread, non-blocking)
- **Inference:** ~13.5s per object (Claude + Molmo2)
- **Total pipeline:** RGB → Depth → Inference → Results (non-blocking)

All components run asynchronously, so the web UI stays responsive even during inference.

## File Structure on Jetson

```
~/porch-patrol/
├── app.py                      # Flask web UI
├── .env                        # API keys (COPY FROM DEV)
├── requirements.txt            # Python dependencies
├── bot/
│   ├── inference_client.py    # Claude + Modal pipeline
│   ├── depth_camera.py        # Astra Pro integration
│   ├── camera.py              # RGB capture
│   ├── config.py              # Configuration
│   ├── main.py                # Main bot loop
│   └── test_*.py              # Test scripts
├── modal_app/
│   └── inference.py           # Modal endpoints (deployed separately)
├── templates/
│   └── index.html             # Web UI frontend
└── data/
    ├── logs/                  # Inference logs (auto-created)
    └── test_images/           # Test data
```

## Copy-Paste One-Liner for Full Setup

If all prerequisites are met:

```bash
cd ~ && git clone <repo-url> porch-patrol && cd porch-patrol && \
python3 -m venv venv && source venv/bin/activate && \
pip install -r requirements.txt && \
pip install pyorbbecsdk && \
sudo tee /etc/udev/rules.d/50-astra.rules > /dev/null << 'EOF'
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0403", MODE="0666"
SUBSYSTEMS=="usb", ATTRS{idVendor}=="2bc5", ATTRS{idProduct}=="0501", MODE="0666"
EOF
sudo udevadm control --reload-rules && sudo udevadm trigger && \
echo "✓ Setup complete. Run: python3 app.py"
```

---

**Status:** Ready for Jetson deployment  
**Next phase:** Motor control and navigation via depth camera  
**Estimated time to full bot operation:** 30 minutes after this setup
