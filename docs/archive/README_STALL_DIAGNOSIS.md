# Quick Start: Depth Reader Stall Diagnosis

## What I Fixed

Added **stage-by-stage diagnostic logging** to identify exactly where the depth reader stalls. The enhanced logging will show:
- Which reading stage times out (marker search → header → payload → end marker)
- How many bytes were successfully read before failure
- Exact error details at each stage

## Files Changed

- **concurrent_capture.py** — Updated with detailed stage logging (deploy to Jetson)
- **test_depth_stall_diagnosis.py** — New 5-minute diagnostic test (deploy to Jetson)

## Quick Deployment (Choose One)

### Option A: Auto-Deploy (If SSH key configured)
```bash
cd /Users/brendanworks/porch-patrol
./deploy_and_test.sh
```
This will automatically deploy and run the 5-minute diagnostic test on Jetson.

### Option B: Manual Deployment
1. **SSH to Jetson:**
   ```bash
   ssh jetson@10.0.0.193
   cd /home/jetson/porch-patrol
   ```

2. **Copy files** (from your local machine, open new terminal):
   ```bash
   scp /Users/brendanworks/porch-patrol/concurrent_capture.py jetson@10.0.0.193:/home/jetson/porch-patrol/
   scp /Users/brendanworks/porch-patrol/test_depth_stall_diagnosis.py jetson@10.0.0.193:/home/jetson/porch-patrol/
   ```

3. **Kill existing Flask and run diagnostic:**
   ```bash
   pkill -f "python3 app.py"
   python3 test_depth_stall_diagnosis.py ./depth_wrapper 300
   ```
   (Runs 5-minute test, press Ctrl+C to stop anytime)

## What to Expect

The test will print status every 5 seconds showing:
- Frame count and FPS
- Error/timeout counts
- Thread state
- Queue size
- Subprocess health

**If it stalls:**
```
[12809] STALLED: no frame for 2.0s, subprocess alive: True
```

## Getting Detailed Results

After test runs, check the detailed logs:

```bash
# On Jetson:
tail -100 /tmp/depth_diagnosis.log | grep "TIMEOUT\|EOF"

# Or from your Mac:
ssh jetson@10.0.0.193 'tail -100 /tmp/depth_diagnosis.log' | grep "TIMEOUT\|EOF"
```

Look for messages like:
```
[get_next_depth_frame] TIMEOUT (stage: MARKER_SEARCH) after 12345 bytes
[get_next_depth_frame] select() timeout (stage: HEADER_READ) got 2/20 bytes  
[get_next_depth_frame] EOF (stage: PAYLOAD_READ) got 1024/38400 bytes
```

## Next Step

**Run the diagnostic test and paste the output** showing which stage times out. That single piece of information will tell us exactly what's broken and how to fix it.

## Troubleshooting

**"Cannot connect to Jetson via SSH"**
- Deploy files manually using the Manual Deployment steps above
- Or use SCP with password: `scp -o "PubkeyAuthentication=no" ...`

**Test hangs/doesn't produce output**
- Check that depth_wrapper binary exists: `ls -la ./depth_wrapper`
- Check permissions: `chmod +x ./depth_wrapper`

**Can't transfer files**
- Use alternative methods (cloud storage, git, email)
- Or manually edit files on Jetson using `nano` or `vim`

---

**Key takeaway:** Once we see which stage times out, we'll know exactly how to fix it. The diagnostic is the critical missing piece.
