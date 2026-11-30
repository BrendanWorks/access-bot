# AccessBot Startup Guide

## One-Time Setup

Add this to your `~/.bashrc` or `~/.zshrc` on the Jetson:

```bash
alias access='~/porch-patrol/start_app.sh'
```

Then reload your shell:
```bash
source ~/.bashrc  # or ~/.zshrc
```

## Starting the App

From any directory on the Jetson:

```bash
access
```

This will:
1. ✓ Kill any stale processes from previous runs (depth_wrapper, camera processes)
2. ✓ Clean up the environment
3. ✓ Start the Flask app with both RGB and depth cameras
4. ✓ Display logs in real-time

## What the Startup Script Does

The `start_app.sh` script handles:
- **Automatic cleanup**: Kills stale `depth_wrapper`, `camera_process`, and `depth_process` instances
- **Resource release**: Waits for proper shutdown before starting new processes
- **Robust startup**: The app now has built-in cleanup at startup (via updated `app.py`)
- **Crash recovery**: Both `depth_camera_orbbecsdk.py` and `depth_process.py` now detect and restart dead wrapper processes
- **Logging**: Displays app logs to console while running in background

## System Improvements

The OrbbecSDK wrapper is stateless (doesn't clean up on its own), so we've added:

1. **app.py startup cleanup**: Kills any existing processes before initializing cameras
2. **depth_camera_orbbecsdk.py**: Improved cleanup of threads and subprocess on close
3. **depth_process.py**: Detects wrapper crashes and auto-restarts the camera
4. **start_app.sh**: Shell script that ensures clean environment before startup

## Accessing the Web UI

Once the app starts, the web UI is available at:
```
http://<jetson-ip>:5000
```

Example:
```
http://<jetson-ip>:5000
```

## Stopping the App

```bash
pkill -f "python3 app.py"
```

Or press Ctrl+C while the startup script is running.

## Troubleshooting

### "RGB camera opened: 0x0 @ 0 FPS" or "Failed to read frame"

The Astra Pro's RGB stream may not be on `/dev/video0`, or the device needs initialization time.

1. **Clear port and stale processes:**
   ```bash
   ~/porch-patrol/run_diagnostics.sh
   ```

2. **Test what video devices are available:**
   ```bash
   python3 ~/porch-patrol/bot/test_video_devices.py
   ```
   This will show which `/dev/video*` devices exist and if they're readable.

3. **Key improvements in latest version:**
   - Depth camera now starts FIRST (initializes Astra Pro USB device)
   - RGB camera tries multiple device numbers (/dev/video0, /dev/video2, /dev/video1, etc.)
   - Each device is tested before trying to capture frames

4. **If still failing:**
   - Check that Astra Pro is plugged in: `lsusb | grep -i astra` (should show `2bc5:0403`)
   - Verify depth works independently: `python3 -c "from bot.depth_camera_orbbecsdk import DepthCamera; c = DepthCamera(); print(c._backend)"`
   - Check permissions: `/dev/video*` should be readable by your user

### "Address already in use - Port 5000 is in use by another program"

Flask instance from previous run is still bound to port 5000.

```bash
# Kill all Python processes
pkill -9 python3

# Or specifically port 5000
lsof -i :5000 | grep LISTEN | awk '{print $2}' | xargs kill -9

# Then restart
access
```
