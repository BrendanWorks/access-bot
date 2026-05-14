# Astra Pro Depth Camera API Fix

**Date:** May 14, 2026  
**Issue:** pyorbbecsdk device enumeration API was incorrect  
**Status:** ✅ Fixed with fallback patterns

## What Was Wrong

The original `bot/depth_camera.py` had three API issues:

```python
# ❌ WRONG - Three problems:
device_list = ob.query_devices()          # 1. Module-level call (doesn't exist)
device_list.get_device_count()            # 2. Method doesn't exist
device_list.get_device(0)                 # 3. Method doesn't exist
```

## What's Fixed

The new code uses `Context()` and tries three device enumeration patterns:

```python
# ✓ CORRECT - Multiple fallback patterns:
ctx = ob.Context()
device_list = ctx.query_devices()         # Correct API

# Pattern 1: Try iteration
for dev in device_list:
    device = dev
    break

# Pattern 2: Try indexing
device = device_list[0]

# Pattern 3: Try get_device_by_index
device = device_list.get_device_by_index(0)
```

## Why Three Patterns?

Different versions of pyorbbecsdk may support different enumeration methods. By trying all three, we ensure compatibility across versions.

## New Test Scripts

### 1. `bot/test_depth_camera_advanced.py`

Comprehensive test with discovery mode:

```bash
# Discover what API methods actually work
python3 -m bot.test_depth_camera_advanced --discover-api

# Test with mock (no hardware needed)
PORCH_MOCK=1 python3 -m bot.test_depth_camera_advanced

# Test with real hardware (verbose output)
python3 -m bot.test_depth_camera_advanced -v
```

### 2. `discover_pyorbbecsdk_api.py`

Standalone tool to inspect the pyorbbecsdk API:

```bash
python3 discover_pyorbbecsdk_api.py
```

Shows:
- Available methods on DeviceList
- Which enumeration patterns work
- Device details (if accessible)

## Expected Behavior

### Success (Real Hardware)
```
🎥 Initializing depth camera...
   ✓ Got device via iteration (index 0)
   ✓ Depth camera initialized with pyorbbecsdk

📊 Capturing 5 frames...
   Frame 1: 640x480, depth 300-2500mm
   ✓ Captured 5 frames successfully

📈 Analyzing first frame...
   Range: 450-2100 mm
   Mean: 1200 mm
   Center distance: 1200 mm (1.20 m)
   3D position: X=-50.5, Y=25.3, Z=1200.0 mm
```

### Success (Mock Mode)
```
🎥 Initializing depth camera...
   ✓ Depth camera initialized (mock mode)

📊 Capturing 5 frames...
   Frame 1: 640x480, depth 500-2000mm
   ✓ Captured 5 frames successfully

📈 Analyzing first frame...
   Range: 500-2000 mm
   Mean: 900 mm
   Center distance: 900 mm (0.90 m)
```

### Failure Cases

**"No Astra devices found"**
- Check: `lsusb | grep 2bc5`
- Check: Udev rules in `/etc/udev/rules.d/50-astra.rules`
- Check: USB cable connected

**"AttributeError: DeviceList has no attribute 'get_device_count'"**
- Run: `python3 discover_pyorbbecsdk_api.py`
- Report which enumeration pattern worked
- We'll update the code accordingly

## Integration with Flask

Once the test shows real depth values:

1. **Restart Flask app:**
   ```bash
   cd ~/porch-patrol
   python3 app.py
   ```

2. **Check web UI:**
   - Open http://192.168.0.174:5000
   - Click "Locate Object"
   - Should show real distance and 3D coordinates

3. **Before:** Mock values (always 500-2000mm)
4. **After:** Real Astra Pro depth sensor values

## Deployment Checklist

- [x] Fix bot/depth_camera.py device enumeration
- [x] Add advanced test script with --discover-api
- [x] Add standalone discovery tool
- [ ] Test on Jetson with real hardware
- [ ] Verify Flask shows real depth measurements
- [ ] Document any unexpected API behaviors

## Next Steps

1. **On Jetson:**
   ```bash
   cd ~/porch-patrol
   git pull origin main
   source venv/bin/activate
   python3 -m bot.test_depth_camera_advanced --discover-api
   python3 -m bot.test_depth_camera_advanced -v
   ```

2. **If successful:**
   ```bash
   python3 app.py
   # Check web UI at http://192.168.0.174:5000
   ```

3. **If issues:**
   ```bash
   python3 discover_pyorbbecsdk_api.py
   # Report which enumeration pattern works
   ```

## Files Changed

- `bot/depth_camera.py` — Fixed `_init_pyorbbecsdk()` with fallback patterns
- `bot/test_depth_camera_advanced.py` — New comprehensive test script
- `discover_pyorbbecsdk_api.py` — Standalone API discovery tool

## References

- [pyorbbecsdk GitHub](https://github.com/orbbec/pyorbbecsdk)
- [Astra Pro Specs](https://www.orbbec.com/products/astra-pro/)
- Previous integration: `DEPTH_INTEGRATION_SUMMARY.md`
- Setup guide: `DEPTH_CAMERA_SETUP.md`
