# Auto-Collecting Nest Events

Goal: get Nest event frames into `data/test_images/` automatically as they happen, so the watcher script can classify them in near-real-time.

Three options ranked by effort.

---

## Option 1: Manual export (works today, zero setup)

The fastest path. Use this until you have ~30 events labeled.

1. When the Nest app shows an event you want to use:
2. Tap the event → screenshot the key frame on your phone
3. Open Photos on your Mac (or AirDrop the screenshot)
4. Save the image into `~/porch-patrol/data/test_images/` with a descriptive name:
   ```
   2026-05-08_amazon_delivery_morning.jpg
   2026-05-08_homeowner_pickup_evening.jpg
   2026-05-09_neighbor_walks_dog.jpg
   ```

**Time per event:** ~30 seconds.

The watcher (`scripts/watch_and_classify.py`) will pick up new files automatically.

---

## Option 2: iCloud Photos + folder watcher (semi-automatic)

If Nest events save to your iPhone's camera roll OR you screenshot them, iCloud can sync them to your Mac, then a folder-watch script (e.g., `Hazel`, or a launchd Folder Action) can move the new images into `data/test_images/`.

**Steps:**
1. On iPhone: enable iCloud Photos sync
2. On Mac: confirm photos appear in `~/Pictures/Photos Library.photoslibrary/originals/...`
3. Use [Hazel](https://www.noodlesoft.com/hazel/) or a `launchd` watch to move any photo containing "porch" or matching a regex into `data/test_images/`

This still requires you to *take* the screenshot from the Nest app, but skips the AirDrop step.

**Effort:** ~30 minutes to set up Hazel rules. **Don't bother for v0.1** — Option 1 is fine.

---

## Option 3: Google Smart Device Management API (real automation, more work)

The proper path for a production deployment. Requires GCP setup but gives you live event triggers and thumbnail URLs.

**Steps:**
1. Register a Google Cloud project
2. Enable the **Smart Device Management API**
3. Pay the **$5 one-time Device Access fee**
4. Set up OAuth2 with the right scopes:
   - `https://www.googleapis.com/auth/sdm.service`
5. Add your Nest device to the project (via the Device Access Console)
6. Subscribe to the `sdm.devices.events.CameraEventImage` event via Pub/Sub
7. Pipe events into a small Modal cron / FastAPI endpoint that:
   - Receives the event payload
   - Fetches the thumbnail URL (short-lived, ~30s)
   - Saves the image into `data/test_images/`
   - Triggers the watcher

**Effort:** ~2–4 hours to wire up, plus the $5 fee. **Skip until Phase 0 gate passes** — no point automating if we're not building the robot.

References:
- https://developers.google.com/nest/device-access
- https://developers.google.com/nest/device-access/api/camera

---

## Recommendation for now

**Use Option 1.** Aim for ~30 events over 5–7 days. The watcher script handles the rest:

```bash
# Terminal 1: leave this running
cd ~/porch-patrol && source .venv/bin/activate
export PORCH_ENDPOINT_URL=https://brendanworks--porch-patrol-inference-porch-endpoint.modal.run
python scripts/watch_and_classify.py
```

Drop new images into `data/test_images/`, see results appear in `data/results_running.md` within 30 seconds.

Update `data/labels.csv` with ground truth as you capture. Keep `is_staged` honest — staged events count differently for our gate decision.
