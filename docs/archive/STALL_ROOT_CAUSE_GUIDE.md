# How to Identify the Depth Reader Stall Root Cause

Once the diagnostic test completes, the logs will contain key information pointing directly to the root cause.

## What to Look For in `/tmp/depth_only_diagnosis.log`

### Scenario 1: MARKER_SEARCH Timeout (Most Likely)
```
... [many successful frames] ...
2026-05-24 12:27:45,123 - INFO - ✓ Found marker after 4 bytes
2026-05-24 12:27:45,148 - INFO - ✓ Found marker after 4 bytes
2026-05-24 12:27:45,173 - INFO - ✓ Found marker after 4 bytes
2026-05-24 12:27:45,198 - WARNING - TIMEOUT (stage: MARKER_SEARCH) after 45280 bytes, window=deadbeef
2026-05-24 12:27:47,199 - WARNING - TIMEOUT (stage: MARKER_SEARCH) after 32000 bytes, window=cafebabe
... [repeated MARKER_SEARCH timeouts] ...
```

**Root Cause**: Frame boundary corruption. The reader is scanning past where it should find the next marker.

**Next Steps**:
1. Number of bytes scanned before timeout indicates how far into the next frame we got
2. Window contents show what the stream is actually producing
3. If bytes scanned >> 38,400 (frame size), the end marker was never written
4. If bytes scanned << 38,400, the frame was truncated or corrupted

**Possible Fixes**:
- Add frame resynchronization logic that searches for NEXT valid marker instead of failing
- Add corruption detection/recovery in depth_wrapper
- Increase marker search timeout or add debug to log raw bytes

---

### Scenario 2: HEADER_READ Timeout
```
2026-05-24 12:27:45,123 - INFO - ✓ Found marker after 4 bytes
2026-05-24 12:27:45,148 - WARNING - TIMEOUT (stage: HEADER_READ) got 8/20 bytes
2026-05-24 12:27:47,149 - WARNING - TIMEOUT (stage: HEADER_READ) got 8/20 bytes
...
```

**Root Cause**: Stream interruption during header transmission. Subprocess is sending partial headers or stream is closing mid-transmission.

**Next Steps**:
1. Check if header bytes look valid or corrupted
2. Check depth_wrapper subprocess health (is it still alive?)
3. Investigate if frame synchronization marker causes issues downstream

**Possible Fixes**:
- Increase header read timeout
- Add keepalive mechanism
- Fix depth_wrapper to ensure atomic header writes

---

### Scenario 3: PAYLOAD_READ Timeout
```
2026-05-24 12:27:45,198 - DEBUG - Header: type=0, 160x120, 38400 bytes
2026-05-24 12:27:45,199 - WARNING - TIMEOUT (stage: PAYLOAD_READ) got 10240/38400 bytes
2026-05-24 12:27:47,200 - WARNING - TIMEOUT (stage: PAYLOAD_READ) got 10240/38400 bytes
...
```

**Root Cause**: Stream stalls mid-frame transmission. Subprocess is not writing complete frames.

**Next Steps**:
1. Check if subprocess is blocked writing to stdout
2. Check system resources (memory, CPU, I/O)
3. See if subprocess buffer is full

**Possible Fixes**:
- Increase select() timeout for payload reads
- Check subprocess buffering (already set to unbuffered)
- Add subprocess health monitoring

---

### Scenario 4: No Timeouts (Stall at System Level)
```
... [many successful frames] ...
2026-05-24 12:27:45,173 - INFO - ✓ Found marker after 4 bytes
2026-05-24 12:27:45,198 - DEBUG - ✓ Frame complete: 120x160
[no output for several seconds]
```

**Root Cause**: Deeper issue - stream becomes unreadable without timeout firing (select() returns ready but read() produces nothing, or blocks indefinitely).

**Next Steps**:
1. Check subprocess status when stall occurs
2. Add explicit logging inside select() loop
3. Check for stream closure (read() returns empty bytes)
4. Investigate Jetson/kernel select() behavior under sustained load

**Possible Fixes**:
- Add subprocess health checks
- Implement automatic stream restart
- Add connection timeout with reconnection logic

---

## Interpretation Guide

| Log Pattern | Likely Cause | Severity |
|---|---|---|
| Many MARKER_SEARCH timeouts | Frame boundary corruption | High - Needs protocol fix |
| HEADER_READ timeout | Stream interruption | Medium - Timing/keepalive issue |
| PAYLOAD_READ timeout | Subprocess stall | Medium - Resource/buffering issue |
| No timeout, just stalls | Unreadable stream | High - System-level issue |
| Zero timeouts (test completes) | No issue detected | Success - Stall is intermittent or environment-dependent |

## After Identifying Root Cause

1. **Update logs with frame number** where stall first occurs
2. **Note exact timeout message** and byte counts
3. **Implement targeted fix** based on root cause
4. **Re-test** for 300+ seconds to verify fix holds
5. **Document** the issue and solution for future reference

## Quick Analysis Command (On Jetson)

```bash
# Count total frames read
grep "Frame complete" /tmp/depth_only_diagnosis.log | wc -l

# Check for any errors
grep -E "TIMEOUT|EOF|ERROR|Invalid" /tmp/depth_only_diagnosis.log

# Show first timeout and surrounding context
grep -B2 -A2 "TIMEOUT\|EOF\|ERROR" /tmp/depth_only_diagnosis.log | head -30

# Show frame complete rate (should be ~30 per second)
tail -200 /tmp/depth_only_diagnosis.log | grep "Frame complete" | wc -l
```

## Expected Clean Run

If there's NO stall:
```
[10:00 UTC] [6.1s] Frames: 183, FPS: 30.0, Errors: 0
[10:05 UTC] [11.1s] Frames: 330, FPS: 29.8, Errors: 0
[10:10 UTC] [16.2s] Frames: 487, FPS: 30.1, Errors: 0
... continues cleanly for 10 minutes ...
TEST COMPLETE
Frames read: 18000
FPS: 30.0
Errors: 0
```

If there IS a stall, you'll see:
```
[10:07 UTC] [387.2s] Frames: 11645, FPS: 30.1, Errors: 0, Last frame: 0.0s ago
[10:08 UTC] [392.3s] Frames: 11760, FPS: 30.0, Errors: 0, Last frame: 5.1s ago ⚠️ STALLED
[10:08 UTC] [397.4s] Frames: 11760, FPS: 29.6, Errors: 245, Last frame: 10.2s ago ⚠️ STALLED
[timeout/EOF error messages in log]
```

That pattern immediately tells us:
- Stall occurred at frame 11,760 (~387 seconds)
- Error count jumped from 0 to 245 (245 failed reads)
- Last successful frame was 5+ seconds ago
- Check logs for which stage timed out
