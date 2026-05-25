# AccessBot Deployment to Jetson Orin Nano

Complete guide for deploying the AccessBot inference pipeline to Jetson hardware.

**Estimated time:** 30-45 minutes (including downloads and tests)

---

## Overview

This deployment includes:
- **Two-stage inference pipeline:** Claude vision (object classification) + Molmo2-ER (grasp planning)
- **Local motor/sensor control:** Motors, servos, lights, safety, audio
- **Logging:** JSONL structured logs to disk
- **Mock mode:** Test without hardware for development

**Hardware requirements:**
- Jetson Orin Nano (tested) or Jetson Orin/AGX (should work)
- JetPack 6.x with CUDA 12.x
- Internet connectivity for Modal API calls
- 4+ GB available disk space

---

## Pre-Flight Checklist (on your laptop)

✅ Before deploying to Jetson, verify on your development machine:

### 1. Modal Endpoint Deployed

```bash
# Deploy the inference models to Modal
cd ~/porch-patrol
modal deploy modal_app/inference.py

# Verify deployment succeeded — you should see:
# ✓ Created web function dropped_object_endpoint => https://...modal.run
```

**Output:** Copy the endpoint URLs:
- `DROPPED_OBJECT_ENDPOINT=https://yourname--porch-patrol-inference-dropped-object-endpoint.modal.run`
- `PORCH_ENDPOINT_URL=https://yourname--porch-patrol-inference-porch-endpoint.modal.run`

### 2. Test Inference Locally

```bash
# Test the two-stage pipeline on your laptop
cp .env.example .env
nano .env  # Fill in ANTHROPIC_API_KEY and Modal endpoints

# Activate your Python environment (venv, conda, etc.)
source venv/bin/activate  # or: conda activate porch-patrol

# Install dependencies
pip install -r requirements.txt

# Test inference pipeline
python3 -m bot.test_inference data/test_images/Mug.jpg

# You should see:
# ✅ Inference pipeline test successful!
# Object Type:   mug
# Confidence:    0.80
# ...
```

### 3. Prepare .env File

```bash
# Verify your .env has all required keys:
# - ANTHROPIC_API_KEY (from console.anthropic.com)
# - DROPPED_OBJECT_ENDPOINT (from modal deploy output)
# - PORCH_ENDPOINT_URL (from modal deploy output)

cat .env | grep -E "ANTHROPIC_API_KEY|DROPPED_OBJECT_ENDPOINT|PORCH_ENDPOINT_URL"
# Should print 3 non-empty lines
```

---

## Deploy to Jetson (One-Liner)

### Step 1: Copy Files via SCP

Run this from your laptop, replacing `jetson` with the actual username/IP:

```bash
cd ~/porch-patrol

scp -r bot/ requirements.txt .env.example DEPLOYMENT.md .gitignore \
    jetson@192.168.1.100:/home/jetson/porch-patrol/

# Or if using a specific port:
# scp -P 2222 -r bot/ ... jetson@192.168.1.100:/home/jetson/porch-patrol/

# Wait for transfer to complete (~30 seconds)
```

**For SSH without password**, set up key-based auth first:
```bash
ssh-keygen -t ed25519 -f ~/.ssh/jetson_key
ssh-copy-id -i ~/.ssh/jetson_key jetson@192.168.1.100
# Then use: scp -i ~/.ssh/jetson_key -r ...
```

### Step 2: SSH to Jetson and Set Up

```bash
ssh jetson@192.168.1.100

# Go to project directory
cd ~/porch-patrol

# Create Python virtual environment with system site-packages access
# IMPORTANT: --system-site-packages allows access to JetPack's optimized cv2
python3 -m venv --system-site-packages venv

# Activate venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip setuptools wheel

# Install Python dependencies
pip install -r requirements.txt

# Verify OpenCV (cv2) is accessible from system site-packages
python3 -c "import cv2; print(f'OpenCV {cv2.__version__} ready')"

# Note: cv2 is accessed from JetPack system packages (already optimized)
# Do NOT pip install opencv (will break NVIDIA-optimized version)

# Copy .env and fill in secrets
cp .env.example .env
nano .env  # Edit with your API keys

# Verify environment is set correctly
grep ANTHROPIC_API_KEY .env
# Should show: ANTHROPIC_API_KEY=sk-ant-...
```

### Step 3: Test on Jetson

```bash
# Still in ssh session on Jetson
source venv/bin/activate
export $(cat .env | xargs)

# Test with mock hardware (no real hardware needed yet)
python3 -m bot.test_inference --mock data/test_images/Mug.jpg

# If you have a test image on Jetson:
python3 -m bot.test_inference /path/to/image.jpg

# You should see:
# ✅ Inference pipeline test successful!
```

### Step 4: Run the Bot

```bash
# Start the main bot loop (will run forever until Ctrl+C)
source venv/bin/activate
export $(cat .env | xargs)
python3 -m bot.main

# You should see:
# Logging to data/logs/run-20260509-143022.jsonl
# Endpoint: https://yourname--...modal.run
# [timestamp] NORMAL (confidence) [latency]ms → [actions]
# ...
```

Press `Ctrl+C` to stop the bot gracefully.

---

## Enable Auto-Start (Systemd)

To run the bot automatically on boot:

```bash
# 1. Update systemd service file with your username
# Edit on Jetson: nano ~/porch-patrol/systemd/porch-patrol.service
# Change:
#   User=YOUR_JETSON_USERNAME  (e.g., jetson)
#   WorkingDirectory=/home/YOUR_USERNAME/porch-patrol

# 2. Install and enable service
sudo cp ~/porch-patrol/systemd/porch-patrol.service /etc/systemd/system/
sudo systemctl daemon-reload

# 3. Update service to use venv Python
sudo systemctl edit porch-patrol
# Add or modify ExecStart line:
#   ExecStart=/home/jetson/porch-patrol/venv/bin/python3 -m bot.main
# Save and close (Ctrl+X, Y, Enter)

# 4. Enable auto-start and start service
sudo systemctl enable porch-patrol
sudo systemctl start porch-patrol

# 5. Verify it's running
sudo systemctl status porch-patrol

# View live logs
sudo journalctl -u porch-patrol -f

# Stop it anytime
sudo systemctl stop porch-patrol
```

---

## Troubleshooting

### "ANTHROPIC_API_KEY not set"

**Problem:** `RuntimeError: ANTHROPIC_API_KEY not set`

**Solution:**
```bash
# Verify .env exists and has the key
cat .env | grep ANTHROPIC_API_KEY

# If missing, edit it
nano .env
export $(cat .env | xargs)

# Verify it's in environment
echo $ANTHROPIC_API_KEY
# Should print: sk-ant-...

# Then retry
python3 -m bot.test_inference image.jpg
```

### "Modal endpoint timeout"

**Problem:** `RequestException: Connection timeout` to Modal endpoint

**Causes:**
- Internet connectivity issue
- Modal endpoint not deployed yet
- Endpoint URL is incorrect

**Solution:**
```bash
# Check internet
ping 8.8.8.8

# Verify endpoint URL
cat .env | grep ENDPOINT

# Test connectivity to Modal
curl -I https://yourname--porch-patrol-inference-dropped-object-endpoint.modal.run

# If curl fails, endpoint is unreachable or wrong URL
# Redeploy Modal: modal deploy modal_app/inference.py
```

### "Image too large (>5MB)"

**Problem:** `ValueError: Image too large: X.X MB exceeds 5 MB limit`

**Solution:** Compress image before processing
```python
from PIL import Image
img = Image.open('large_image.jpg')
img.resize((int(img.width * 0.7), int(img.height * 0.7))).save('small_image.jpg', quality=75)
```

### "cv2 import error"

**Problem:** `ModuleNotFoundError: No module named 'cv2'`

**Solution:** OpenCV must be installed via JetPack, not pip
```bash
# On Jetson:
sudo apt install python3-opencv

# Verify installation
python3 -c "import cv2; print(cv2.__version__)"
```

### "GPIO permission denied"

**Problem:** `PermissionError: No access to /dev/mem` when motors run

**Solution:** Add user to gpio group (requires Jetson.GPIO)
```bash
sudo groupadd -f -r gpio
sudo usermod -a -G gpio jetson
newgrp gpio  # Apply group change to current session

# Then retry
python3 -m bot.main
```

### "systemd service fails to start"

**Problem:** `systemctl status porch-patrol` shows failed

**Solution:**
```bash
# Check what went wrong
sudo systemctl status porch-patrol
sudo journalctl -u porch-patrol --no-pager | tail -20

# Common issues:
# 1. ExecStart path is wrong → verify venv path exists
# 2. EnvironmentFile= path is wrong → verify .env path
# 3. Working directory doesn't exist → create it

# Fix and restart
sudo systemctl daemon-reload
sudo systemctl restart porch-patrol
```

---

## Monitoring

### View Live Logs

```bash
# From Jetson (real-time)
tail -f data/logs/run-*.jsonl

# Last 10 entries
tail -10 data/logs/run-*.jsonl

# Parse JSONL (pretty-print)
tail -20 data/logs/run-*.jsonl | python3 -m json.tool

# Count classifications in log
tail -100 data/logs/run-*.jsonl | grep -o '"classification":"[^"]*' | sort | uniq -c
```

### System Health

```bash
# Check memory/CPU usage
free -h
top -b -n 1 | head -20

# Check disk space
df -h

# Check temperature (Jetson-specific)
cat /sys/devices/virtual/thermal/thermal_zone*/temp

# Monitor Modal API usage (on your laptop)
modal volume get porch-patrol
```

---

## Uninstall / Clean Up

```bash
# Stop the bot
sudo systemctl stop porch-patrol
sudo systemctl disable porch-patrol

# Remove systemd service
sudo rm /etc/systemd/system/porch-patrol.service
sudo systemctl daemon-reload

# Remove project directory
rm -rf ~/porch-patrol

# Or just disable without deleting:
sudo systemctl disable porch-patrol
```

---

## Next Steps

After successful deployment:

1. **Collect real test data** (15-20 dropped objects, varied lighting)
2. **Validate grasp strategies** on actual Jetson hardware
3. **Integrate hardware control** (motors, gripper) in Phase B
4. **Prepare for demo** (May 23-26 hardware build, June 4 demo)

---

## Support

**Questions or issues?**

1. Check troubleshooting section above
2. Review logs: `tail -f data/logs/run-*.jsonl`
3. Test inference directly: `python3 -m bot.test_inference image.jpg`
4. Verify environment: `env | grep PORCH`

---

## Appendix: Directory Structure on Jetson

After deployment, your Jetson should have:

```
/home/jetson/porch-patrol/
├── .env                              # Your secrets (not in git)
├── .env.example                      # Template (in git)
├── .gitignore
├── DEPLOYMENT.md                     # This file
├── requirements.txt
├── bot/
│   ├── __init__.py
│   ├── inference_client.py           # Two-stage pipeline
│   ├── test_inference.py             # Standalone test
│   ├── config.py
│   ├── main.py                       # Main event loop
│   ├── camera.py
│   ├── motors.py
│   ├── servos.py
│   ├── lights.py
│   ├── audio.py
│   ├── safety.py
│   ├── notifier.py
│   └── requirements.txt              # Hardware deps
├── data/
│   ├── logs/                         # JSONL logs
│   └── test_images/                  # Test images
├── systemd/
│   └── porch-patrol.service
└── venv/                             # Python virtual environment
    ├── bin/
    │   ├── python3                   # Isolated Python
    │   └── pip
    └── lib/python3.*/site-packages/  # Isolated packages
```

---

**Last updated:** May 9, 2026  
**Version:** 1.0.0  
**Status:** Production ready
