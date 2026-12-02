# Deployment

## Two-Stage Deployment

### Stage 1: Modal Inference App (laptop, today)

```bash
# 1. Install Modal client
pip install -r requirements.txt

# 2. Authenticate (browser opens)
modal token new

# 3. Deploy
modal deploy modal_app/inference.py

# 4. Modal prints a URL like:
#    https://yourname--porch-patrol-inference-porch-endpoint.modal.run
#    Save this — the bot needs it.

# 5. Smoke test
export PORCH_ENDPOINT_URL=https://...modal.run
python scripts/test_inference.py data/test_images/01_empty_day.jpg
```

### Stage 2: Bot Deployment (Jetson, after hardware is assembled)

```bash
# On the Jetson:
git clone <repo-url> ~/porch-patrol
cd ~/porch-patrol
bash scripts/setup_jetson.sh

# Set endpoint
export PORCH_ENDPOINT_URL=https://...modal.run
export NTFY_TOPIC=porch-patrol-yourname-secret  # for push notifications

# Subscribe to ntfy on your phone first:
# Open the ntfy app, subscribe to your topic.

# Run smoke tests
make bot-test-camera
make bot-test-servos
make bot-test-lights
make bot-test-audio
make bot-test-motors    # chassis on blocks!
make bot-test-e2e

# Run the real loop
make bot-run
```

## Cost Management

Modal A10G is billed by the second:

- **Active testing:** ~$1.10/hr. Don't leave it running idle.
- **`min_containers=0`** in `inference.py` means containers shut down after 5 min idle.
- **`min_containers=1`** keeps one warm — set this only during active demo sessions.
- **Model weights cached** in a Modal Volume. Cold start downloads weights once; subsequent cold starts re-mount the volume.

To toggle warm pool:

```python
# modal_app/inference.py
KEEP_WARM = 1   # was 0
```

Then `modal deploy` again.

## Pre-Demo Checklist

The night before a porch demo:

- [ ] 4S LiPo charged to 15.2V+ (don't store above 15.2V long-term)
- [ ] Motor battery pack charged (2670-2U USB charger)
- [ ] MicroSD has logs cleared (`make clean-logs`)
- [ ] Modal endpoint URL exported on the bot
- [ ] `make bot-test-e2e` passes
- [ ] Phone subscribed to ntfy topic
- [ ] Camera lens wiped clean
- [ ] Speaker volume turned up

## Demo Day

- [ ] Set `KEEP_WARM=1` and redeploy ~30 min before recording (warms up Modal)
- [ ] Place bot on porch with line of sight to walkway
- [ ] Verify it boots and `make bot-run` connects
- [ ] Run staged scenarios (delivery → pickup → theft)
- [ ] Pull logs after: `data/logs/run-*.jsonl`
- [ ] Set `KEEP_WARM=0` and redeploy after to stop billing

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Cold start >60s | Volume not mounted | Check Modal dashboard; first deploy downloads weights |
| Camera capture timeout | Wrong CSI cable / connector flipped | Check 22-pin ribbon orientation |
| Servo jitter | Power instability | Add capacitor across servo V+/GND |
| Motor twitches at boot | GPIO undefined state | Stay clear of chassis until script runs |
| `403 Forbidden` from Modal | URL wrong | Check `modal app list` for current endpoint |
| Bot reboots randomly | Brownout from servos/motors | Servos must use separate buck or proper bulk caps |
