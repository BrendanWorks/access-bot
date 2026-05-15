# AccessBot Quickstart Guide

**You are here:** Phase A (Static Guard) complete, ready for Jetson deployment.

---

## What's Ready Now

✅ **Inference Pipeline:** Two-stage Claude + Molmo2-ER classification system  
✅ **Depth Camera:** OrbbecSDK integration with real frame capture  
✅ **Configuration:** Environment-based secrets management  
✅ **Documentation:** Deployment, validation, and implementation guides  

---

## 3-Step Deployment

### Step 1: Prepare (5 minutes)

```bash
# 1a. On your laptop, verify inference works
cd ~/porch-patrol
python3 -m bot.test_inference data/test_images/Mug.jpg

# 1b. If that fails, you need to set up .env first:
cp .env.example .env
nano .env  # Add ANTHROPIC_API_KEY and DROPPED_OBJECT_ENDPOINT
export $(cat .env | xargs)
python3 -m bot.test_inference data/test_images/Mug.jpg
```

**Expected output:**
```
📊 Results:
   Object Type:   mug
   Confidence:    0.80
   Grasp Point:   ...
✅ Inference pipeline test successful!
```

### Step 2: Transfer (2 minutes)

```bash
# Copy to Jetson
cd ~/porch-patrol
scp -r bot/ requirements.txt .env.example DEPLOYMENT.md VALIDATION.md .gitignore \
    jetson@192.168.1.100:/home/jetson/porch-patrol/
```

### Step 3: Test on Jetson (10 minutes)

```bash
# SSH to Jetson
ssh jetson@192.168.1.100

# Set up Python environment
cd ~/porch-patrol
python3 -m venv --system-site-packages venv
source venv/bin/activate
pip install -r requirements.txt

# Set up secrets
cp .env.example .env
nano .env  # Add your API keys
export $(cat .env | xargs)

# Test inference
python3 -m bot.test_inference --mock data/test_images/Mug.jpg

# If mock works, test with real APIs
python3 -m bot.test_inference data/test_images/RX_Bottle.jpg
```

---

## What to Test Next

### Local Testing (1 hour)
Follow **Phase 1** in `VALIDATION.md`:
- [ ] Test inference on your laptop
- [ ] Test with mock hardware
- [ ] Verify all dependencies work

### Jetson Testing (2-3 hours)
Follow **Phase 2** in `VALIDATION.md`:
- [ ] Copy files and set up venv
- [ ] Test inference on Jetson
- [ ] Test depth camera standalone
- [ ] Test full bot loop
- [ ] Test web UI

### Integration Testing (2-3 hours)
Follow **Phase 3** in `VALIDATION.md`:
- [ ] Test with real dropped objects
- [ ] Benchmark performance
- [ ] Measure depth accuracy
- [ ] Verify logs are written

### Stress Testing (optional, 1 hour+)
Follow **Phase 4** in `VALIDATION.md`:
- [ ] Monitor memory usage
- [ ] Test USB stability
- [ ] Test concurrent requests

---

## If You Get Stuck

### Problem: "ANTHROPIC_API_KEY not set"

**Fix:** Load environment variables
```bash
export $(cat .env | xargs)
echo $ANTHROPIC_API_KEY  # Should print sk-ant-...
```

### Problem: "Modal endpoint timeout"

**Fix:** Check internet connectivity and URL
```bash
curl -v https://your-endpoint-url.modal.run
# If it times out, verify endpoint URL in .env
```

### Problem: "Depth camera shows 0x0"

**Fix:** Already handled in code with 0.5s stagger. Check logs in app.py output.

### Problem: "ImportError: No module named anthropic"

**Fix:** Install dependencies
```bash
source venv/bin/activate
pip install anthropic>=0.25.0
```

See full troubleshooting in `DEPLOYMENT.md`.

---

## Files You'll Need

```
DEPLOYMENT.md              ← Full setup instructions (400 lines)
VALIDATION.md              ← Testing procedures (400+ lines)
IMPLEMENTATION_SUMMARY.md  ← What's been built (300+ lines)
QUICKSTART.md              ← This file

bot/inference_client.py    ← Two-stage inference (sync API)
bot/test_inference.py      ← Test script (entry point)
bot/config.py              ← Configuration from .env
.env.example               ← Secrets template

depth_wrapper.cpp          ← Depth camera C++ source
build_depth_wrapper.sh     ← Build script for Jetson
```

---

## FAQ

**Q: Do I need to compile depth_wrapper on Jetson?**  
A: Yes, but only once. Run `bash build_depth_wrapper.sh` on Jetson. The script will compile it to 42KB binary.

**Q: Can I test without the depth camera?**  
A: Yes, use `--mock` flag or set `PORCH_MOCK=1`. Inference still works, just with mock depth.

**Q: How long does inference take?**  
A: ~13-15 seconds per image (2-3s Claude + 10-11s Molmo2-ER)

**Q: Can I run multiple classifications in parallel?**  
A: Current design is synchronous (one at a time). OK for ~1-2 FPS capture rate.

**Q: Where are logs written?**  
A: `data/logs/run-YYYYMMDD-HHMMSS.jsonl` (JSONL format, easy to parse)

**Q: How do I enable auto-start on boot?**  
A: See "Enable Auto-Start (Systemd)" in `DEPLOYMENT.md`

**Q: What if the depth camera doesn't work?**  
A: App falls back to mock depth automatically. Check `VALIDATION.md` Phase 2.3 for diagnostics.

---

## What's Next (Phase B)

After validation passes:

1. **Motor Integration** — Connect L298N motor driver, test movement
2. **Gripper Control** — Connect PCA9685 servos, test positioning  
3. **Grasp Planning** — Map Molmo2-ER output to motor angles
4. **End-to-End Demo** — Capture object → Classify → Plan → Grasp

See `IMPLEMENTATION_SUMMARY.md` for full Phase B roadmap.

---

## Key References

- **Deployment:** `DEPLOYMENT.md` (read this first)
- **Testing:** `VALIDATION.md` (read this before testing)
- **Technical Details:** `IMPLEMENTATION_SUMMARY.md` (read for context)
- **Depth Camera:** `depth_wrapper.cpp` (for hardware details)
- **Inference:** `bot/inference_client.py` (docstrings explain everything)

---

## Timeline

- **Now:** Jetson setup + validation (6-10 hours)
- **Next week:** Phase B motor integration (4-8 hours)
- **May 23-26:** Hardware build (onsite at demo location)
- **June 4:** Live demo of end-to-end system

---

**Status:** Ready for deployment ✅  
**Last Updated:** May 14, 2026  
**Questions?** Check the detailed guides above.
