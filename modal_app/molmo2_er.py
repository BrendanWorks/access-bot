#!/usr/bin/env python3
"""
Molmo2-ER-4B VQA & Grasp Reasoning Endpoint (AI2 Vision-Language Model)
Class-based GPU pattern with persistent model in memory.

Used by bot/grasp_executor.py for:
1. Grasp success verification (yes/no VQA on gripper state)
2. Object description & analysis for retrieval planning

Deploy:
    modal deploy modal_app/molmo2_er.py

Endpoints:
- POST /api/grasp-reason   -> {job_id, status}
- GET /api/grasp-reason/{job_id} -> {status, result}
"""

import base64
import json
import os
import re
import time
import traceback
import uuid
from io import BytesIO
from typing import Any, Dict, Optional

import modal
from fastapi import FastAPI
from pydantic import BaseModel
from PIL import Image as PILImage

# ============================================================================
# Modal App Configuration
# ============================================================================

app = modal.App("molmo2-er-grasp-reasoning-v2")

MODEL_NAME = "allenai/Molmo2-ER-4B"
CACHE_DIR = "/cache"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .env({
        "HF_HOME": CACHE_DIR,
        "TRANSFORMERS_CACHE": CACHE_DIR,
        "TRANSFORMERS_NO_TF": "1",
        "USE_TF": "0",
        "TF_CPP_MIN_LOG_LEVEL": "3",
    })
    .pip_install(
        "torch==2.6.0",
        "torchvision==0.21.0",
        "transformers==4.57.1",
        "pillow>=10.0.0",
        "einops>=0.8.0",
        "accelerate==1.4.0",
        "fastapi[standard]>=0.104.0",
        "uvicorn[standard]>=0.24.0",
    )
)

volume = modal.Volume.from_name("molmo2-er-cache", create_if_missing=True)

# Persistent job store using modal.Dict (survives container restarts)
jobs = modal.Dict.from_name("molmo2-er-jobs-v2", create_if_missing=True)

# ============================================================================
# Request/Response Models
# ============================================================================

class GraspReasonRequest(BaseModel):
    """VQA request for grasp reasoning."""
    image_base64: str
    prompt: str
    object_type: Optional[str] = None


# ============================================================================
# GPU Class: Model stays resident in memory for container lifetime
# ============================================================================

@app.cls(
    image=image,
    gpu="A100",
    memory=(30 * 1024, 40 * 1024),
    volumes={CACHE_DIR: volume},
    timeout=600,
    scaledown_window=300,
)
class GraspReasoningModel:
    """Molmo2-ER model class - loads model once, stays resident."""

    @modal.enter()
    def load_model(self):
        """Load processor and model on container startup."""
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        t0 = time.time()
        print(f"[GraspReasoningModel] Loading processor ({MODEL_NAME})...", flush=True)
        self.processor = AutoProcessor.from_pretrained(
            MODEL_NAME,
            trust_remote_code=True,
        )
        print(f"[GraspReasoningModel] Processor loaded in {time.time() - t0:.1f}s", flush=True)

        t0 = time.time()
        print(f"[GraspReasoningModel] Loading model ({MODEL_NAME}, bfloat16, device_map=auto)...", flush=True)
        self.model = AutoModelForImageTextToText.from_pretrained(
            MODEL_NAME,
            trust_remote_code=True,
            dtype=torch.bfloat16,
            device_map="auto",
        )
        self.model.eval()
        print(f"[GraspReasoningModel] Model loaded in {time.time() - t0:.1f}s", flush=True)

        if torch.cuda.is_available():
            gpu_mem = torch.cuda.memory_allocated() / 1e9
            print(f"[GraspReasoningModel] GPU memory: {gpu_mem:.1f}GB allocated", flush=True)

    @modal.method()
    def reason(
        self,
        job_id: str,
        image_b64: str,
        prompt: str,
        object_type: Optional[str],
    ) -> dict:
        """Run inference on a base64-encoded image.

        Returns dict with reasoning, location, surface_type, etc.
        """
        import torch

        job_start = time.time()
        stage_timings = {}

        # Mark as running
        jobs[job_id] = {
            "status": "running",
            "created_at": jobs.get(job_id, {}).get("created_at"),
            "started_at": job_start,
            "updated_at": job_start,
        }

        try:
            print(f"[{job_id}] Inference starting", flush=True)

            # ====== Stage 1: Decode Image ======
            t0 = time.time()
            print(f"[{job_id}] Decoding image", flush=True)
            img = PILImage.open(BytesIO(base64.b64decode(image_b64))).convert("RGB")
            stage_timings["decode_image"] = time.time() - t0
            print(f"[{job_id}] Image decoded in {stage_timings['decode_image']:.1f}s", flush=True)

            # ====== Stage 2: Prepare Inputs ======
            t0 = time.time()
            print(f"[{job_id}] Preparing inputs", flush=True)
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image", "image": img},
                    ],
                }
            ]

            inputs = self.processor.apply_chat_template(
                messages,
                tokenize=True,
                add_generation_prompt=True,
                return_tensors="pt",
                return_dict=True,
                padding=True,
            )
            inputs = {k: v.to(self.model.device) for k, v in inputs.items()}
            stage_timings["prepare_inputs"] = time.time() - t0
            print(f"[{job_id}] Inputs prepared in {stage_timings['prepare_inputs']:.1f}s", flush=True)

            # ====== Stage 3: Model Inference ======
            t0 = time.time()
            print(f"[{job_id}] Starting inference (max_new_tokens=512)", flush=True)
            with torch.inference_mode():
                output = self.model.generate(
                    **inputs,
                    max_new_tokens=512,
                    temperature=0.7,
                )
            stage_timings["inference"] = time.time() - t0
            print(f"[{job_id}] Inference complete in {stage_timings['inference']:.1f}s", flush=True)

            # ====== Stage 4: Decode Output ======
            t0 = time.time()
            print(f"[{job_id}] Decoding output", flush=True)
            input_token_count = inputs["input_ids"].size(1)
            generated_tokens = output[0, input_token_count:]
            reasoning = self.processor.decode(generated_tokens, skip_special_tokens=True)
            stage_timings["decode_output"] = time.time() - t0
            print(f"[{job_id}] Output decoded in {stage_timings['decode_output']:.1f}s", flush=True)

            # ====== Parse Result ======
            print(f"[{job_id}] Parsing model output (raw length: {len(reasoning)} chars)", flush=True)
            parsed = _parse_molmo2er_response(reasoning)

            result = {
                "object_description": parsed.get("object_description", ""),
                "location": parsed.get("location", ""),
                "surface_type": parsed.get("surface_type", ""),
                "obstacles": parsed.get("obstacles", ""),
                "grasp_point": parsed.get("grasp_point", ""),
                "reasoning": parsed.get("reasoning", reasoning[:512]),  # Fallback to raw output
            }

            # ====== Store Result ======
            job_end = time.time()
            total_latency = job_end - job_start
            jobs[job_id] = {
                "status": "complete",
                "created_at": jobs.get(job_id, {}).get("created_at"),
                "started_at": job_start,
                "finished_at": job_end,
                "updated_at": job_end,
                "total_latency_seconds": round(total_latency, 2),
                "stage_timings_seconds": {k: round(v, 2) for k, v in stage_timings.items()},
                "result": result,
            }
            print(f"[{job_id}] Complete in {total_latency:.1f}s", flush=True)
            print(f"[{job_id}] Timing breakdown: {stage_timings}", flush=True)

            return result

        except Exception as e:
            job_end = time.time()
            total_latency = job_end - job_start
            error_trace = traceback.format_exc()
            print(f"[{job_id}] ERROR: {e}", flush=True)
            print(f"[{job_id}] Traceback: {error_trace}", flush=True)

            jobs[job_id] = {
                "status": "error",
                "created_at": jobs.get(job_id, {}).get("created_at"),
                "started_at": job_start,
                "finished_at": job_end,
                "updated_at": job_end,
                "total_latency_seconds": round(total_latency, 2),
                "error": str(e),
                "traceback": error_trace[-2000:],
            }
            raise


def _parse_molmo2er_response(response: str) -> dict:
    """Parse Molmo2-ER model output.

    Tries JSON first (preferred), falls back to text extraction.
    Removes confidence and approach_angle fields if present.

    Returns dict with: object_description, location, surface_type, obstacles,
    grasp_point, reasoning
    """
    parsed = {}

    # Try JSON parsing first
    match = re.search(r"\{.*\}", response, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            # Extract only desired fields, ignore confidence and approach_angle
            parsed = {
                "object_description": str(data.get("object_description", "")).strip(),
                "location": str(data.get("location", "")).strip(),
                "surface_type": str(data.get("surface_type", "")).strip(),
                "obstacles": str(data.get("obstacles", "")).strip(),
                "grasp_point": str(data.get("grasp_point", "")).strip(),
                "reasoning": str(data.get("reasoning", "")).strip(),
            }
            if parsed.get("object_description") or parsed.get("reasoning"):
                return parsed
        except json.JSONDecodeError:
            pass

    # Fallback: extract text fields with regex
    parsed = {
        "object_description": _extract_field(response, "object_description") or "",
        "location": _extract_field(response, "location") or "",
        "surface_type": _extract_field(response, "surface_type") or "",
        "obstacles": _extract_field(response, "obstacles") or "",
        "grasp_point": _extract_field(response, "grasp_point") or "",
        "reasoning": _extract_field(response, "reasoning") or response[:512],
    }

    return parsed


def _extract_field(text: str, field_name: str) -> Optional[str]:
    """Extract a field value from model output using regex.

    Looks for patterns like: "field_name: value" or "field_name": value"
    """
    # Try quoted format first: "field_name": "value"
    pattern = rf'"{field_name}"\s*:\s*"([^"]*)"'
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return match.group(1).strip()

    # Try unquoted format: field_name: value (until next field or newline)
    pattern = rf'{field_name}\s*:\s*([^\n]+?)(?=\n|$)'
    match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    if match:
        return match.group(1).strip()

    return None


# ============================================================================
# FastAPI Endpoints
# ============================================================================

web_app = FastAPI(
    title="Molmo2-ER Grasp Reasoning API",
    description="VQA and reasoning for robotic grasp planning",
)


@web_app.post("/api/grasp-reason")
def api_grasp_reason(req: GraspReasonRequest):
    """Submit image + prompt for grasp reasoning (returns immediately with job_id)."""
    job_id = str(uuid.uuid4())
    now = time.time()
    jobs[job_id] = {
        "status": "queued",
        "created_at": now,
        "updated_at": now,
    }
    print(f"[{job_id}] Job queued (grasp-reason)", flush=True)

    # Spawn GPU job asynchronously (non-blocking)
    model = GraspReasoningModel()
    model.reason.spawn(job_id, req.image_base64, req.prompt, req.object_type)

    return {
        "status": "queued",
        "job_id": job_id,
    }


@web_app.get("/api/grasp-reason/{job_id}")
def api_grasp_reason_status(job_id: str) -> Dict[str, Any]:
    """Poll for job status and results."""
    job = jobs.get(job_id)
    if job is None:
        return {
            "status": "not_found",
            "job_id": job_id,
        }
    return {
        "job_id": job_id,
        **job,
    }


@web_app.get("/health")
def health():
    """Health check endpoint."""
    return {"ok": True, "model": "Molmo2-ER-4B"}


# ============================================================================
# ASGI App
# ============================================================================

@app.function(image=image)
@modal.asgi_app(requires_proxy_auth=True)
def api():
    """Serve FastAPI app via ASGI."""
    return web_app
