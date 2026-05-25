# Depth Reader Stall Diagnostic - Deployment Instructions

## Summary of Changes

I've added **detailed stage-by-stage logging** to `concurrent_capture.py` to identify exactly where and when the depth reader stalls. The new logging will tell us:

- Which stage times out (marker search, header read, payload read, or end marker read)
- How many bytes were scanned before timeout
- Window contents and stream state
- Exact diagnostic info when stall occurs

## Files to Deploy to Jetson

1. **concurrent_capture.py** - Updated with enhanced logging (replace existing)
2. **test_depth_stall_diagnosis.py** - New comprehensive diagnostic test script

## Deployment Steps

### Option 1: Manual Copy via scp

```bash
# From your local machine:
scp /Users/brendanworks/porch-patrol/concurrent_capture.py jetson@10.0.0.193:/home/jetson/porch-patrol/
scp /Users/brendanworks/porch-patrol/test_depth_stall_diagnosis.py jetson@10.0.0.193:/home/jetson/porch-patrol/
```

### Option 2: Direct File Edit on Jetson

SSH to Jetson and edit the files directly with nano/vim, or use `cat > file` to paste content.

## Running the Diagnostic Test

Once files are deployed to the Jetson:

```bash
cd /home/jetson/porch-patrol

# Kill any existing Flask instance
pkill -f "python3 app.py"

# Run the enhanced diagnostic test (5-minute duration)
python3 test_depth_stall_diagnosis.py ./depth_wrapper 300

# OR shorter test (60 seconds):
python3 test_depth_stall_diagnosis.py ./depth_wrapper 60
```

## What to Look For in Output

The test will print status every 5 seconds showing:
- Frame count and FPS
- Error/timeout counts
- Thread state (running/stalled/error)
- Queue size
- Subprocess health

**Key indicators:**
- If it reaches 12,800+ frames then stalls → synchronization issue after many frames
- If it stalls quickly (< 100 frames) → immediate stream problem
- If timeouts accumulate → select() timeout in specific stage
- If subprocess dies (subprocess_alive: False) → depth_wrapper crash

## Checking Detailed Logs

After the test completes, check the detailed stage logs:

```bash
tail -100 /tmp/depth_diagnosis.log | grep "TIMEOUT\|EOF\|select()"
```

This will show exactly which stage times out and with what details.

## Key Logging Stages

Look for these messages in the log to identify the failure point:

- `[get_next_depth_frame] TIMEOUT (stage: MARKER_SEARCH)` - Couldn't find frame marker
- `[get_next_depth_frame] TIMEOUT (stage: HEADER_READ)` - Couldn't read frame header
- `[get_next_depth_frame] TIMEOUT (stage: PAYLOAD_READ)` - Couldn't read frame data
- `[get_next_depth_frame] TIMEOUT (stage: END_MARKER_READ)` - Couldn't find end marker
- `[get_next_depth_frame] select() timeout` - Stream has no data ready
- `[get_next_depth_frame] EOF` - Stream closed unexpectedly

## After Getting Results

Once you run the test and get the stall logs, paste the output here and we'll identify:
1. Which stage is timing out
2. Pattern of failure (immediate vs after N frames)
3. Root cause (stream issue, subprocess problem, or frame corruption)
4. Next fix to apply

## Expected Baseline

With the fixes applied, we expect:
- Sustained 29.7 FPS for entire test duration
- Zero timeouts
- Queue size oscillating between 1-2
- Thread state: "running"
- Zero errors
