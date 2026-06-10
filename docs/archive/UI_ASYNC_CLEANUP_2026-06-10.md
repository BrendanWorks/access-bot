# AccessBot Control UI: Async-Safety and Honest-Status Cleanup

**Session Date**: 2026-06-10
**Focus**: Control UI reliability (inference state clearing, polling race fixes), AI2 reasoning panel redesign, and replacing fake status indicators with live device data.
**Scope**: Frontend (`templates/robot_control.html`) plus one backend endpoint (`control_ui.py`). No changes to the inference pipeline, motors, or depth stack.

All work landed on `main`. Commit range: `790459d..8f86584`.

---

## What Was Accomplished

### 1. Inference UI state clearing (`clearInferenceUI`)
A single function now wipes every panel and variable populated during an inference run, so a new search or a reset starts from a blank slate.

Cleared: polling interval, `graspState`, RGB reticle, depth reticle, AI2 reasoning panel, header step badges, pipeline status label, grasp panel, TGT_RANGE readout, and closure-rate history (`tgtLastValue` / `tgtLastTime`). Live sensor inputs keep flowing; only the displayed readouts return to idle.

Called at the top of `runDetect()` (after the concurrent-search guards) and from `resetPipeline()`. The session token is bumped in those two functions only, never inside `clearInferenceUI`, so a run never invalidates its own polls.

### 2. Polling race fixes
Three layered bugs in the 500 ms `pollInferenceState` loop were found and fixed:

- **Interval resurrection after reset.** `pollInferenceState` is async; a poll caught mid-await when reset fired would resume after the interval was cleared, hit the self-reschedule block, and spawn a new interval nothing tracked. Fix: a `pollingStopped` latch set by `clearInferenceUI` and checked in the self-reschedule guard.
- **Completion-path nulling.** Confirmed that the "interval is null at reset" symptom was correct behavior: the completion branch nulls the interval when inference finishes, so by reset time there is nothing left to clear.
- **Post-reset UI repopulation ghost.** In-flight fetches that began before reset resolved afterward and wrote stale data to the DOM. Fix: a monotonic `inferenceSessionId` token plus an `AbortController`. Each poll captures its session; a response whose token has moved is dropped before any DOM write, and the in-flight fetch is aborted outright on reset or new search. See `DECISIONS.md` (2026-06-10) for the rationale.

### 3. Concurrent-search status banner (Phase 2)
The "Please wait for the current search to finish." notice was corrupting the AI2 pipeline-status label. It now routes to a dedicated `#status-banner` above the INFERENCE section, auto-clearing after 4 seconds via a helper that does not stack timers. Triggered from both the same-tab `isSearchInProgress` guard (the path a re-click actually hits) and the cross-tab backend 409 handler.

### 4. AI2 reasoning panel redesign (Phase 3.1)
The panel was rebuilt to a richer layout:

- Pipeline steps render as styled pill rows (status dot, bold name, status word, right-aligned latency).
- Decision-tree rows: muted label, white value, right-aligned severity indicator dot, zebra-banded inside a rounded container.
- Decision box: severity-colored border and glow, a DECISION label above the large decision text, and a right-hand stack with the subtitle and live grasp distance.

Severity mapping (`sevColor`): green safe, amber warning, red unsafe, across Scene complexity, Obstacles, Stability, Confidence, and Decision.

Robustness fixes driven by live data:
- `normVal` strips trailing punctuation (`"Low."` to `"low"`). The backend really does emit trailing periods and commas, which had been breaking both the displayed text and the dot-color equality checks.
- Flex layout (`label flex-shrink:0`, `value flex:1 / min-width:0 / nowrap`, `dot flex-shrink:0`) so values like "Very High" display in full and never push the dot off screen.
- Scene complexity accepts both the Simple/Medium/Complex and Low/Medium/High vocabularies (the live model uses the latter).

### 5. Honest status indicators (Phase 3)
Removed cosmetic or hardcoded UI that did not reflect reality:

- **Fake RGB status light** removed (the `.ab-live` pulsing dot had no hardware backing), along with its now-dead CSS and keyframe. The "RGB FEED" label stays.
- **WiFi SSID** is now live. New endpoint `GET /api/wifi-ssid` reads the active SSID via `nmcli`; the header and footer fetch it on load and every 10 seconds. This exposed that the hardcoded "Impala64" was wrong: the Jetson is actually on "Arpanet" (2.4 GHz).
- **WiFi signal strength** is now live (was a hardcoded 78 percent). The same endpoint returns the `nmcli` signal (0 to 100); the footer updates and color-codes it.
- **READY/OFFLINE** label is wired to the live signal: READY (green) at signal >= 30, OFFLINE (red) below 30 or when disconnected. Replaced `updateWifiStatus()`, which read the hardcoded strength and always showed READY.

---

## Key Files Changed

- `templates/robot_control.html`: all UI work above.
- `control_ui.py`: added the `/api/wifi-ssid` endpoint (SSID plus signal via `nmcli`).
- `dummy_data.py`: the hardcoded `wifi_ssid` and `wifi_strength` remain as the server-render fallback only; the live fetch overrides them on load. See follow-ups.

---

## Verification

Backend behavior was verified live against the production Jetson (192.168.0.174):
- Four-step search/reset sequences show clean per-search state with no cross-search bleed.
- Concurrent searches are rejected with 409.
- `/api/wifi-ssid` returns the real SSID and signal (`{"ssid":"Arpanet","signal":59}`).

Frontend render and async logic were verified by exercising the exact deployed functions in a browser with controlled state and with the real live payload (including a live GO result). The polling-race and session-token fixes were proven with deterministic race repros (no `[POLL_RESCHEDULED]` or stale DOM write after reset).

Note: a literal capture of the operator's on-device Safari was not possible from this environment, so visual proofs use the deployed render logic driven with live or controlled state rather than a screenshot of the Jetson browser itself.

---

## Known Follow-ups

- **Dummy-data fallback flash.** `dummy_data.py` still serves `wifi_ssid: "Impala64"` and `wifi_strength: 78` for the initial server render, visible for the fraction of a second before the first fetch lands. Options: render a neutral placeholder, or wire `get_system_status()` to call the SSID helper server-side.
- **Jetson dev-server saturation.** The single-threaded Flask dev server briefly stops answering new connections during the roughly two-minute MolmoPoint plus Molmo2-ER inference. The API recovers afterward. A threaded or production WSGI server would remove the stall.
- **Backend value hygiene.** The model emits trailing punctuation and a Low/Medium/High complexity scale. The frontend now normalizes both, but tightening the prompt or parse in `control_ui.py` would let the UI trust the values as-is.

---

## Commit List (oldest to newest)

- `790459d` Reformat AI2 reasoning panel and grasp summary for readability
- `aa0e3d9` Write all VQA fields into inference_state for frontend
- `62daf55` UI batch: remove test-image dropdown, depth legend, manual button centering, Astra Pro badge, version panel, friendlier concurrent message
- `4e1e1fa` clearInferenceUI: wipe inference state before each search
- `a33dd57` Merge phase1 async-ghost fixes into main UI (hand-merge)
- `dab1dbe` Phase 2: concurrent-search status banner
- `5d99854` Phase 3.1: color-code decision tree (CSS classes)
- `e8356e4` Phase 3.1 rev: severity via indicator dots
- `e08a979` Phase 3.1 rev2: richer reasoning panel to match reference
- `d590828` Phase 3.1 final: layout, punctuation, confidence fixes
- `f3ae936` Phase 3.1: Low/Medium/High scene-complexity vocabulary
- `342edd4` Phase 3: remove fake RGB light, live WiFi SSID
- `88285e5` Phase 3: live WiFi signal strength
- `8f86584` Phase 3: wire READY/OFFLINE to live WiFi signal
