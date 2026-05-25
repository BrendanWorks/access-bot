# Diagnostic Changes to Isolate Depth Reader Stall

## Problem Summary

The depth reader works perfectly for several minutes (12,809+ frames at 29.7 FPS) then completely stalls with no new frames being read. The subprocess remains alive but stops producing readable data.

## Root Cause: Unknown (Requires Detailed Logging)

We don't yet know if the stall is caused by:
1. **Marker scanning infinite loop** - A specific byte pattern causes the sliding window to never match the marker
2. **Stream corruption** - A malformed frame breaks the protocol synchronization
3. **Subprocess output closure** - The depth_wrapper closes stdout while remaining alive
4. **Select() anomaly** - The select() call on Jetson exhibits unexpected behavior under load
5. **Memory/resource leak** - Some resource exhaustion after extended operation

## Solution: Stage-Based Diagnostic Logging

The updated `concurrent_capture.py` adds **detailed logging at each stage** of frame reading:

### Modified: `get_next_depth_frame()` Function (lines 57-162)

**Before:** Logged only generic "TIMEOUT" and "EOF" messages

**After:** Logs include:
- Exact stage where timeout occurs (MARKER_SEARCH, HEADER_READ, PAYLOAD_READ, END_MARKER_READ)
- Bytes scanned/received at each stage
- Window contents (for marker search)
- Remaining time before timeout
- Whether failure was due to timeout or EOF

### New Logging Messages

Each failure now logs exactly which stage failed:

```
[get_next_depth_frame] TIMEOUT (stage: MARKER_SEARCH) after 12345 bytes, window=abcdef12
[get_next_depth_frame] select() timeout (stage: HEADER_READ) got 2/20 bytes
[get_next_depth_frame] EOF (stage: PAYLOAD_READ) got 1024/38400 bytes
[get_next_depth_frame] TIMEOUT (stage: END_MARKER_READ) before select() call
[get_next_depth_frame] Invalid end marker: got abcdef12, expected deadbeef
```

### New: Enhanced Test Script `test_depth_stall_diagnosis.py`

Provides:
- 5-minute sustained capture test
- Status printing every 5 seconds
- Detailed diagnostics logging to `/tmp/depth_diagnosis.log`
- Tracks frame-by-frame stage completion
- Identifies exact frame number where stall occurs
- Monitors subprocess health continuously

## What the Diagnostics Will Reveal

Once we run the test and get logs, we can determine:

### If stall occurs in MARKER_SEARCH:
- **Symptom:** "TIMEOUT (stage: MARKER_SEARCH) after N bytes"
- **Cause:** Either stream corruption or the marker never appears
- **Solution:** Debug depth_wrapper output format or add frame resynchronization logic

### If stall occurs in HEADER_READ:
- **Symptom:** "TIMEOUT (stage: HEADER_READ) got 5/20 bytes"
- **Cause:** Frame header incomplete or stream interrupted
- **Solution:** Add header resynchronization or check wrapper

### If stall occurs in PAYLOAD_READ:
- **Symptom:** "TIMEOUT (stage: PAYLOAD_READ) got 10000/38400 bytes"
- **Cause:** Stream stalls mid-frame transmission
- **Solution:** Increase select() timeout or add keepalive

### If stall occurs in END_MARKER_READ:
- **Symptom:** "TIMEOUT (stage: END_MARKER_READ) got 2/4 bytes"
- **Cause:** End marker not being written
- **Solution:** Debug depth_wrapper end-of-frame logic

### If stall is EOF (not timeout):
- **Symptom:** "EOF (stage: X) got N/M bytes"
- **Cause:** Subprocess closing stdout unexpectedly
- **Solution:** Check wrapper for premature exit or stream closure

## Deployment

Run from `/Users/brendanworks/porch-patrol/`:

```bash
# Option 1: Automatic (if SSH key configured)
./deploy_and_test.sh

# Option 2: Manual steps
# 1. SSH to Jetson
# 2. Copy concurrent_capture.py to /home/jetson/porch-patrol/
# 3. Copy test_depth_stall_diagnosis.py to /home/jetson/porch-patrol/
# 4. Run: cd /home/jetson/porch-patrol && python3 test_depth_stall_diagnosis.py ./depth_wrapper 300
```

## What To Do With Results

Once the test runs and logs are collected:

1. Check `/tmp/depth_diagnosis.log` for TIMEOUT/EOF messages
2. Paste the key log lines here
3. We'll identify:
   - Which stage fails
   - Pattern (consistent or variable)
   - Exact frame number
   - Root cause

## Expected Normal Operation

With no stalls:
```
✓ Sustained 29.7 FPS
✓ Zero timeout messages
✓ Zero EOF messages  
✓ Thread state: running
✓ Queue oscillating 1-2
✓ Subprocess alive throughout
```

## Expected Stall Pattern

Will see one of:
```
Frame 12809 ✓ read successfully
Frame 12810 timeout at stage X
Frame 12810 timeout at stage X
Frame 12810 timeout at stage X
... (continuous timeouts)
```

This pattern will immediately identify what's broken.
