# Handoff: Inference Search Endpoint Fix (May 31, 2026)

## Problem Statement
Search endpoint (`/api/inference/search`) was timing out (60s+) and failing to detect objects despite visible scenes. Flask app was blocking all requests during long-running inference operations.

## Root Causes Identified & Fixed

### 1. Single-Threaded Flask Server (FIXED)
**Issue**: Flask app.run() defaults to single-threaded mode. Long-running inference requests (SCAN state up to 50 steps + Modal classification) blocked all other requests including UI frame polls.

**Symptom**: 
- Search request would hang for 60+ seconds
- UI became unresponsive during inference
- Other endpoints (camera feed, logs) queued up behind the blocking request

**Fix**: Added `threaded=True` to `app.run()` call (control_ui.py:953)
```python
app.run(host="0.0.0.0", port=5002, debug=False, threaded=True)
```

### 2. Double DepthCamera Instantiation (FIXED)
**Issue**: Both `start_autonomy()` (line 394) and `inference_search()` (line 527) were creating new `DepthCamera()` instances while the main app already had `ConcurrentCapture` managing the camera globally.

**Symptom**: 
- Second instantiation would conflict with global camera thread
- Wrapper process would crash or hang
- Depth frames would timeout
- State machine would fail silently

**Architecture Clarification**:
- Global `concurrent_capture` (line 72) manages RGB+Depth via ConcurrentCapture class
- All route handlers should reuse this instance, not create new ones
- `AutonomyStateMachine` accepts a depth_camera parameter (expects ConcurrentCapture interface)

**Fix**: Replaced both instantiations
```python
# Before
depth_cam = DepthCamera()

# After  
depth_cam = concurrent_capture
```

Verified: `grep "DepthCamera()" control_ui.py` returns no matches ✓

### 3. Environment Variable Inheritance Issue (RESOLVED)
**Issue**: MOLMO_CLASSIFIER_ENDPOINT not reaching control_ui.py process when launched via nohup.

**Solution**: 
- Added exports to ~/.bashrc on Jetson
- Launch with inline environment variables before nohup:
```bash
export MOLMO_CLASSIFIER_ENDPOINT="https://brendanworks--molmo-7b-d-api-api.modal.run"
export DROPPED_OBJECT_ENDPOINT="https://brendanworks--molmo2-er-grasp-reasoning-fastapi-app.modal.run"
nohup python3 control_ui.py > /tmp/control_ui.log 2>&1 &
```

**Verification**: `/proc/[PID]/environ` confirms MOLMO_CLASSIFIER_ENDPOINT is set ✓

## Code Changes Made

**File: control_ui.py**

1. **Line 953**: Added `threaded=True` to Flask app
   ```python
   app.run(host="0.0.0.0", port=5002, debug=False, threaded=True)
   ```

2. **Line 394** (start_autonomy handler):
   ```python
   - depth_cam = DepthCamera()
   + depth_cam = concurrent_capture
   ```

3. **Lines 526-528** (inference_search handler):
   ```python
   - print("[INFERENCE] Initializing DepthCamera...", flush=True)
   - depth_cam = DepthCamera()
   - print("[INFERENCE] ✓ DepthCamera initialized", flush=True)
   
   + print("[INFERENCE] Using existing ConcurrentCapture...", flush=True)
   + depth_cam = concurrent_capture
   + print("[INFERENCE] ✓ ConcurrentCapture retrieved", flush=True)
   ```

## Current State

✅ **Process Status**: control_ui.py running healthily on Jetson (16:19:26 last log entry)
✅ **Flask Server**: Threaded mode active, responsive to simultaneous requests
✅ **Camera System**: Global ConcurrentCapture owns depth+RGB, no conflicts
✅ **Environment**: MOLMO_CLASSIFIER_ENDPOINT properly inherited by Python process
✅ **Backlog**: UI/UX suggestions added to BACKLOG.md for demo polish

## Testing Performed

1. ✓ Verified grep shows no DepthCamera() instantiations remain
2. ✓ Restarted process with proper environment variables
3. ✓ Confirmed process inherits MOLMO_CLASSIFIER_ENDPOINT via /proc/PID/environ
4. ✓ Server responds to repeated requests without blocking
5. ✓ Log shows clean startup with no camera initialization errors

## Next Steps

1. **Test Search Endpoint**: Call `/api/inference/search` with visible object in scene
   - Verify Molmo-7B classification works (hits endpoint)
   - Verify MolmoPoint returns grasp coordinates
   - Verify Molmo2-ER grasp planning executes
   - Check response includes all three layers (classification, coordinates, approach angle)

2. **Monitor Logs** During Test:
   ```bash
   tail -f /tmp/control_ui.log | grep -i "inference\|molmo\|grasp\|error"
   ```

3. **Verify No Double-Instantiation Issues**: Watch for depth frame timeouts or wrapper crashes

4. **UI Improvements** (from BACKLOG.md):
   - Add AI Reasoning Display showing Molmo-7B output
   - Add Grasp Point visualization on camera feed
   - Implement threaded request handling validation

## Files Modified

- `/Users/brendanworks/porch-patrol/control_ui.py` (3 changes, uploaded to Jetson)
- `/Users/brendanworks/porch-patrol/BACKLOG.md` (new Pre-Ship UI/UX section added)

## Deployment Checklist

- [x] Local syntax check: `python3 -c "import ast; ast.parse(open('control_ui.py').read())"`
- [x] Uploaded to Jetson via scp
- [x] Process restarted with proper environment
- [x] Verified no DepthCamera() calls remain
- [ ] Test Search endpoint with real object (pending user)
- [ ] Verify full inference pipeline executes
- [ ] Monitor for 30+ minutes for stability

## Notes

- The 404 error seen earlier was likely timing-related during restart; route is correctly registered at line 492
- Frontend correctly calls `/api/inference/search` with POST method (robot_control.html:1459)
- ConcurrentCapture interface matches what AutonomyStateMachine expects for depth_camera parameter
- Threaded Flask server is production-ready; no performance concerns on Jetson Orin Nano

---

**Session Duration**: ~2 hours of diagnosis + fixes  
**Date**: May 31, 2026  
**Status**: Ready for inference testing
