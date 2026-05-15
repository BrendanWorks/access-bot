"""Local browser UI for managing porch-patrol Phase 0 evaluation.

Run:
    make ui    # opens http://localhost:8000 in your browser

Endpoints:
    GET  /                         single-page UI
    GET  /api/state                full state (images + stats)
    POST /api/upload               save uploaded image(s) to data/test_images/
    POST /api/process              classify all unprocessed images
    POST /api/reprocess            clear cache, classify everything
    POST /api/process/{filename}   reclassify one image
    PUT  /api/labels/{filename}    set ground_truth for one image
    DELETE /api/image/{filename}   delete image + cached result + label
    GET  /image/{filename}         raw image (for thumbnail preview)
"""

from __future__ import annotations

import base64
import csv
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import threading
from io import BytesIO

import anthropic
import cv2
import numpy as np
import requests
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel


ROOT = Path(__file__).resolve().parent.parent
WATCH_DIR = ROOT / "data" / "test_images"
PROCESSED_FILE = ROOT / "data" / "processed.json"
LABELS_FILE = ROOT / "data" / "labels.csv"
INDEX_HTML = Path(__file__).resolve().parent / "index.html"
DROPPED_OBJECTS_HTML = Path(__file__).resolve().parent / "dropped-objects-ui.html"

# Mode can be "porch" or "dropped-objects"
MODE_FILE = ROOT / "data" / ".ui_mode"

VALID_LABELS = ["NORMAL", "DELIVERY", "PICKUP", "SUSPICIOUS", "THEFT", "THEFT_EXTERNAL", "UNKNOWN", ""]
EXTENSIONS = (".jpg", ".jpeg", ".png")
REQUEST_TIMEOUT_SEC = 900

WATCH_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Porch Patrol UI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------- Depth Camera Streaming ----------

class DepthFrameBuffer:
    """Thread-safe buffer for depth frames."""
    def __init__(self):
        self.lock = threading.Lock()
        self.frame = None
        self.timestamp = None

    def set_frame(self, depth_frame):
        """Store depth frame from background thread."""
        with self.lock:
            self.frame = depth_frame
            self.timestamp = time.time()

    def get_frame(self):
        """Retrieve latest depth frame."""
        with self.lock:
            return self.frame, self.timestamp

depth_buffer = DepthFrameBuffer()
depth_capture_thread = None
depth_running = False


def depth_capture_loop():
    """Background thread that continuously captures depth frames."""
    try:
        from bot.depth_camera_orbbecsdk import DepthCamera

        camera = DepthCamera()
        if not camera._backend:
            print("⚠️  Depth camera unavailable")
            return

        print("✓ Depth camera initialized for streaming")

        while depth_running:
            try:
                frame = camera.capture_depth()
                if frame:
                    depth_buffer.set_frame(frame)
            except Exception as e:
                print(f"⚠️  Depth capture error: {e}")
                time.sleep(0.5)

        camera.close()
    except Exception as e:
        print(f"❌ Depth camera error: {e}")


@app.on_event("startup")
async def startup_depth_camera():
    """Start depth camera background thread on app startup."""
    global depth_capture_thread, depth_running

    try:
        depth_running = True
        depth_capture_thread = threading.Thread(target=depth_capture_loop, daemon=True)
        depth_capture_thread.start()
        print("✓ Depth camera stream started")
    except Exception as e:
        print(f"⚠️  Depth camera startup error: {e}")


@app.on_event("shutdown")
async def shutdown_depth_camera():
    """Stop depth camera thread on shutdown."""
    global depth_running
    depth_running = False


@app.get("/api/depth/frame")
async def get_depth_frame():
    """Get latest depth frame as JPEG image."""
    frame, timestamp = depth_buffer.get_frame()

    if frame is None:
        raise HTTPException(status_code=503, detail="No depth frame available")

    try:
        # Extract depth map (uint16)
        depth_map = frame.depth_map.astype(np.float32)

        # Normalize to 0-255 for visualization
        # Use percentile-based normalization to handle outliers
        valid_depths = depth_map[depth_map > 0]
        if len(valid_depths) == 0:
            raise HTTPException(status_code=503, detail="No valid depth data")

        min_depth = np.percentile(valid_depths, 2)
        max_depth = np.percentile(valid_depths, 98)

        # Clip and normalize
        depth_normalized = np.clip((depth_map - min_depth) / (max_depth - min_depth + 1e-6) * 255, 0, 255).astype(np.uint8)

        # Apply colormap (Turbo: blue=close, red=far)
        depth_colored = cv2.applyColorMap(depth_normalized, cv2.COLORMAP_TURBO)

        # Encode as JPEG
        success, jpeg_bytes = cv2.imencode('.jpg', depth_colored, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not success:
            raise HTTPException(status_code=500, detail="Failed to encode JPEG")

        return StreamingResponse(BytesIO(jpeg_bytes.tobytes()), media_type="image/jpeg")

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Depth frame encoding error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ---------- Persistence helpers ----------

def load_processed() -> dict:
    if not PROCESSED_FILE.exists():
        return {}
    return json.loads(PROCESSED_FILE.read_text())


def save_processed(processed: dict):
    PROCESSED_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROCESSED_FILE.write_text(json.dumps(processed, indent=2))


def load_labels() -> dict[str, dict]:
    if not LABELS_FILE.exists():
        return {}
    out = {}
    with LABELS_FILE.open() as f:
        for row in csv.DictReader(f):
            out[row["filename"]] = row
    return out


def save_labels(labels: dict[str, dict]):
    LABELS_FILE.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["filename", "ground_truth", "is_staged", "notes"]
    with LABELS_FILE.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for name in sorted(labels):
            row = labels[name]
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def list_images() -> list[str]:
    paths = []
    for ext in EXTENSIONS:
        paths.extend(WATCH_DIR.glob(f"*{ext}"))
        paths.extend(WATCH_DIR.glob(f"*{ext.upper()}"))
    return sorted({p.name for p in paths})


def safe_filename(name: str) -> str:
    """Sanitize filename — only allow basenames, no path traversal."""
    name = os.path.basename(name)
    if not re.match(r"^[\w\-. ]+$", name):
        raise HTTPException(status_code=400, detail=f"Invalid filename: {name}")
    return name


def get_mode() -> str:
    """Get current UI mode (porch or dropped-objects)."""
    if MODE_FILE.exists():
        return MODE_FILE.read_text().strip() or "porch"
    return "porch"


def set_mode(mode: str) -> str:
    """Set UI mode."""
    if mode not in ("porch", "dropped-objects"):
        raise HTTPException(status_code=400, detail=f"Invalid mode: {mode}")
    MODE_FILE.parent.mkdir(parents=True, exist_ok=True)
    MODE_FILE.write_text(mode)
    return mode


# ---------- State assembly ----------

def assemble_state() -> dict:
    processed = load_processed()
    labels = load_labels()
    files = list_images()
    mode = get_mode()

    items = []
    for name in files:
        result = processed.get(name)
        label = labels.get(name, {})
        gt = label.get("ground_truth", "") or ""

        # Matching rules (for porch mode only):
        # - THEFT_EXTERNAL is a provenance variant of THEFT.
        # - The current prompt teaches the model to emit SUSPICIOUS for theft-like
        #   behavior (it cannot output THEFT). So a SUSPICIOUS prediction on a
        #   THEFT/THEFT_EXTERNAL ground-truth row is a hit.
        match = None
        if result and gt and gt not in ("UNKNOWN", "") and mode == "porch":
            predicted = result.get("classification")
            if predicted and gt in ("THEFT", "THEFT_EXTERNAL"):
                match = predicted in ("THEFT", "SUSPICIOUS")
            elif predicted:
                match = (predicted == gt)

        # Build item based on mode
        item = {
            "filename": name,
            "processed": result is not None,
            "ground_truth": gt,
            "is_external": (gt == "THEFT_EXTERNAL"),
            "is_staged": (label.get("is_staged", "") == "yes"),
            "notes": label.get("notes", ""),
            "latency_ms": result.get("latency_ms") if result else None,
            "match": match,
        }

        if mode == "porch":
            item.update({
                "predicted": result.get("classification") if result else None,
                "confidence": result.get("confidence") if result else None,
                "reasoning": result.get("reasoning") if result else None,
            })
        else:  # dropped-objects mode
            item.update({
                "object_type": result.get("object_type") if result else None,
                "confidence": result.get("confidence") if result else None,
                "location": result.get("location") if result else None,
                "surface_type": result.get("surface_type") if result else None,
                "obstacles": result.get("obstacles") if result else None,
                "grasp_point": result.get("grasp_point") if result else None,
                "approach_angle": result.get("approach_angle") if result else None,
                "reasoning": result.get("reasoning") if result else None,
            })

        items.append(item)

    evaluated = [i for i in items if i["match"] is not None]
    correct = [i for i in evaluated if i["match"]]
    stats = {
        "total": len(items),
        "processed": sum(1 for i in items if i["processed"]),
        "unprocessed": sum(1 for i in items if not i["processed"]),
        "labeled": sum(1 for i in items if i["ground_truth"] and i["ground_truth"] != "UNKNOWN"),
        "evaluated": len(evaluated),
        "correct": len(correct),
        "accuracy": (len(correct) / len(evaluated)) if evaluated else None,
    }
    mode = get_mode()
    if mode == "dropped-objects":
        endpoint = os.environ.get("DROPPED_OBJECT_ENDPOINT", "https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run")
    else:
        endpoint = os.environ.get("PORCH_ENDPOINT_URL", "")
    return {"images": items, "stats": stats, "endpoint_url": endpoint, "ts": datetime.now().isoformat()}


# ---------- Inference ----------

def classify_one(filename: str) -> dict:
    mode = get_mode()
    image_path = WATCH_DIR / filename
    if not image_path.exists():
        raise HTTPException(status_code=404, detail=f"Image not found: {filename}")

    image_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    t0 = time.time()

    # Two-stage pipeline for dropped-objects mode
    if mode == "dropped-objects":
        print(f"[{filename}] Starting two-stage pipeline: Claude vision + Molmo2-ER", flush=True)

        try:
            # Stage 1: Claude Vision - classify object type locally (synchronous)
            print(f"[{filename}] Stage 1: Claude vision classification...", flush=True)
            client = anthropic.Anthropic()
            vision_response = client.messages.create(
                model="claude-opus-4-1",
                max_tokens=50,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": image_b64
                                }
                            },
                            {
                                "type": "text",
                                "text": "What household object is this? Answer with only the object name. Be specific (e.g., 'keys', 'banana', 'phone', 'pen', 'flashlight', 'remote control', etc.). Do not explain, just the name."
                            }
                        ]
                    }
                ]
            )
            object_type = vision_response.content[0].text.strip().lower()
            print(f"[{filename}] Stage 1 result: {object_type}", flush=True)
        except Exception as e:
            print(f"[{filename}] Claude vision failed: {e}", flush=True)
            raise HTTPException(status_code=502, detail=f"Claude vision failed: {str(e)}")

        # Stage 2: Molmo2-ER - grasp planning with object_type parameter
        print(f"[{filename}] Stage 2: Calling Molmo2-ER for grasp planning...", flush=True)
        endpoint = os.environ.get("DROPPED_OBJECT_ENDPOINT", "https://brendanworks--porch-patrol-inference-dropped-object-endpoint.modal.run")

        response = requests.post(
            endpoint,
            json={"image_b64": image_b64, "object_type": object_type},
            timeout=REQUEST_TIMEOUT_SEC
        )
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise HTTPException(status_code=502, detail=f"Modal error: {data['error']}")

        print(f"[{filename}] Stage 2 complete: {data.get('object_type')} grasp strategy determined", flush=True)
    else:
        # Porch mode - standard endpoint
        base_endpoint = os.environ.get("PORCH_ENDPOINT_URL")
        if not base_endpoint:
            raise HTTPException(status_code=500, detail="PORCH_ENDPOINT_URL not set")
        print(f"[{filename}] Porch mode: calling endpoint...", flush=True)

        response = requests.post(
            base_endpoint, json={"image_b64": image_b64}, timeout=REQUEST_TIMEOUT_SEC
        )
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise HTTPException(status_code=502, detail=f"Modal error: {data['error']}")

    # Add mode metadata
    data["_mode"] = mode
    data["latency_ms"] = round((time.time() - t0) * 1000, 1)
    print(f"[{filename}] Complete: {data.get('object_type')} in {data.get('latency_ms')}ms", flush=True)
    return data


def classify_batch(filenames: list[str]) -> dict:
    """Classify each filename, persisting results as we go."""
    processed = load_processed()
    errors = []
    for name in filenames:
        try:
            print(f"  → classifying {name}", flush=True)
            processed[name] = classify_one(name)
            save_processed(processed)
        except Exception as e:
            errors.append({"filename": name, "error": str(e)})
            print(f"  ✗ {name}: {e}", flush=True)
    return {"processed_count": len(filenames) - len(errors), "errors": errors}


# ---------- Routes ----------

@app.get("/", response_class=HTMLResponse)
def root():
    return INDEX_HTML.read_text()


@app.get("/dropped-objects", response_class=HTMLResponse)
def dropped_objects_ui():
    return DROPPED_OBJECTS_HTML.read_text()


@app.get("/api/state")
def get_state():
    state = assemble_state()
    state["mode"] = get_mode()
    return state


@app.post("/api/mode/{mode}")
def set_ui_mode(mode: str):
    new_mode = set_mode(mode)
    state = assemble_state()
    state["mode"] = new_mode
    return state


@app.get("/image/{filename}")
def get_image(filename: str):
    name = safe_filename(filename)
    path = WATCH_DIR / name
    if not path.exists():
        raise HTTPException(status_code=404)
    return FileResponse(path)


@app.post("/api/upload")
async def upload(files: list[UploadFile] = File(...)):
    saved = []
    for upload_file in files:
        name = safe_filename(upload_file.filename or "image.jpg")
        if not name.lower().endswith(EXTENSIONS):
            continue
        target = WATCH_DIR / name
        # Avoid clobbering: append suffix if name already exists
        if target.exists():
            stem = target.stem
            suffix = target.suffix
            counter = 1
            while target.exists():
                target = WATCH_DIR / f"{stem}_{counter}{suffix}"
                counter += 1
        target.write_bytes(await upload_file.read())
        saved.append(target.name)
    return {"saved": saved, "state": assemble_state()}


@app.post("/api/process")
def process_unprocessed():
    processed = load_processed()
    files = list_images()
    pending = [f for f in files if f not in processed]
    result = classify_batch(pending)
    return {"action": "process", **result, "state": assemble_state()}


@app.post("/api/reprocess")
def reprocess_all():
    if PROCESSED_FILE.exists():
        PROCESSED_FILE.unlink()
    files = list_images()
    result = classify_batch(files)
    return {"action": "reprocess", **result, "state": assemble_state()}


@app.post("/api/process/{filename}")
def process_one(filename: str):
    name = safe_filename(filename)
    processed = load_processed()
    try:
        processed[name] = classify_one(name)
        save_processed(processed)
        return {"action": "process_one", "filename": name, "state": assemble_state()}
    except HTTPException:
        raise
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


class LabelUpdate(BaseModel):
    ground_truth: str = ""
    is_staged: Optional[bool] = None
    notes: Optional[str] = None


@app.put("/api/labels/{filename}")
def set_label(filename: str, update: LabelUpdate):
    name = safe_filename(filename)
    if update.ground_truth not in VALID_LABELS:
        raise HTTPException(status_code=400, detail=f"Invalid ground_truth: {update.ground_truth}")

    labels = load_labels()
    row = labels.get(name, {"filename": name, "ground_truth": "", "is_staged": "", "notes": ""})
    row["filename"] = name
    row["ground_truth"] = update.ground_truth
    if update.is_staged is not None:
        row["is_staged"] = "yes" if update.is_staged else "no"
    if update.notes is not None:
        row["notes"] = update.notes
    labels[name] = row
    save_labels(labels)
    return {"action": "set_label", "filename": name, "state": assemble_state()}


@app.delete("/api/image/{filename}")
def delete_image(filename: str):
    name = safe_filename(filename)
    path = WATCH_DIR / name
    if path.exists():
        path.unlink()

    processed = load_processed()
    if name in processed:
        del processed[name]
        save_processed(processed)

    labels = load_labels()
    if name in labels:
        del labels[name]
        save_labels(labels)

    return {"action": "delete", "filename": name, "state": assemble_state()}
