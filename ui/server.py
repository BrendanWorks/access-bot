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
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel


ROOT = Path(__file__).resolve().parent.parent
WATCH_DIR = ROOT / "data" / "test_images"
PROCESSED_FILE = ROOT / "data" / "processed.json"
LABELS_FILE = ROOT / "data" / "labels.csv"
INDEX_HTML = Path(__file__).resolve().parent / "index.html"

VALID_LABELS = ["NORMAL", "DELIVERY", "PICKUP", "SUSPICIOUS", "THEFT", "THEFT_EXTERNAL", "UNKNOWN", ""]
EXTENSIONS = (".jpg", ".jpeg", ".png")
REQUEST_TIMEOUT_SEC = 900

WATCH_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Porch Patrol UI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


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


# ---------- State assembly ----------

def assemble_state() -> dict:
    processed = load_processed()
    labels = load_labels()
    files = list_images()

    items = []
    for name in files:
        result = processed.get(name)
        label = labels.get(name, {})
        gt = label.get("ground_truth", "") or ""

        # Matching rules:
        # - THEFT_EXTERNAL is a provenance variant of THEFT.
        # - The current prompt teaches the model to emit SUSPICIOUS for theft-like
        #   behavior (it cannot output THEFT). So a SUSPICIOUS prediction on a
        #   THEFT/THEFT_EXTERNAL ground-truth row is a hit.
        match = None
        if result and gt and gt not in ("UNKNOWN", ""):
            predicted = result["classification"]
            if gt in ("THEFT", "THEFT_EXTERNAL"):
                match = predicted in ("THEFT", "SUSPICIOUS")
            else:
                match = (predicted == gt)
        items.append({
            "filename": name,
            "processed": result is not None,
            "predicted": result["classification"] if result else None,
            "confidence": result["confidence"] if result else None,
            "reasoning": result["reasoning"] if result else None,
            "latency_ms": result["latency_ms"] if result else None,
            "ground_truth": gt,
            "is_external": (gt == "THEFT_EXTERNAL"),
            "is_staged": (label.get("is_staged", "") == "yes"),
            "notes": label.get("notes", ""),
            "match": match,
        })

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
    endpoint = os.environ.get("PORCH_ENDPOINT_URL", "")
    return {"images": items, "stats": stats, "endpoint_url": endpoint, "ts": datetime.now().isoformat()}


# ---------- Inference ----------

def classify_one(filename: str) -> dict:
    endpoint = os.environ.get("PORCH_ENDPOINT_URL")
    if not endpoint:
        raise HTTPException(status_code=500, detail="PORCH_ENDPOINT_URL not set")

    image_path = WATCH_DIR / filename
    if not image_path.exists():
        raise HTTPException(status_code=404, detail=f"Image not found: {filename}")

    image_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    response = requests.post(
        endpoint, json={"image_b64": image_b64}, timeout=REQUEST_TIMEOUT_SEC
    )
    response.raise_for_status()
    data = response.json()
    if "error" in data:
        raise HTTPException(status_code=502, detail=f"Modal error: {data['error']}")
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


@app.get("/api/state")
def get_state():
    return assemble_state()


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
