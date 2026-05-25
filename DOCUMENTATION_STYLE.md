# Documentation Style Guide

## Root Documentation Policy

The root directory contains only active workflow documentation. All other docs live in `docs/archive/` to keep the project root lean and navigable.

### Files at Root (Active Workflow)

These 13 files document the current state and ongoing development:

- **README.md** — project overview and entry point
- **ACTION_CHECKLIST.md** — current action items
- **ASSEMBLY_AND_BRINGUP.md** — hardware assembly process
- **AUTONOMY_README.md** — autonomy system docs
- **BACKLOG.md** — upcoming features and known issues
- **DECISIONS.md** — key architectural decisions
- **DEMO_LOGGING.md** — demo observation and logging
- **DEMO_QUICK_REFERENCE.md** — quick reference for demos
- **DEPTH_CAMERA_SETUP.md** — depth camera setup process
- **HARDWARE.md** — hardware specifications and pinouts
- **MOTOR_CONTROLLER_GUIDE.md** — motor control reference
- **SERVO_CONTROLLER_GUIDE.md** — servo control reference
- **VIDEO_RECORDING_GUIDE.md** — video recording process

### Archived Documentation

All superseded, historical, or completed-phase documentation moves to `docs/archive/` with timestamp in the filename.

Examples of archived content:
- Status snapshots (CURRENT_STATUS_2026-05-15.md)
- Completed implementation guides
- Debugging notes from past sessions
- Superseded deployment instructions
- POC and research documents

## Guidelines for Documentation Maintenance

### Update, Don't Create

1. When documenting a new topic, check if a doc at root already covers it
2. If yes, update the existing doc
3. If no, either:
   - Create it at root (if it's active workflow)
   - Add it to docs/archive/ (if it's historical or completed)

### Moving Docs to Archive

When a doc is no longer part of current development:

1. Include a timestamp in the filename: `DEPLOYMENT_2026-05-24.md`
2. Move to `docs/archive/`
3. Optionally add a note at the top: "Archived 2026-05-24 — see [NEW_DOC.md] for current info"

### Example Workflow

**Scenario:** You've just completed a feature and written detailed notes.

1. Extract the essential reference info → update root doc (e.g., MOTOR_CONTROLLER_GUIDE.md)
2. Move detailed session notes → `docs/archive/MOTOR_INTEGRATION_2026-05-24.md`
3. Keep root documentation current for future developers

## Rationale

- **Root is discoverable** — new developers and future-you find active workflow docs first
- **Archive is reversible** — no information is deleted, just organized
- **Reduces context switching** — fewer files to scan before starting work
- **Timestamps enable history** — can trace decision-making and debugging across sessions
