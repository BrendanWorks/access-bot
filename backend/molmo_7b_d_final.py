#!/usr/bin/env python3
"""
Molmo-7B-D Vision-Language Model Classifier (AI2-First Architecture)
Async GPU job pattern with modal.Dict persistent job store.

Deploy: modal deploy backend/molmo_7b_d_final.py
Endpoint: https://<workspace>--molmo-7b-d-api-api.modal.run
"""

import base64
import sys
import time
import traceback
import uuid
from io import BytesIO
from typing import Any, Dict

import modal
from fastapi import FastAPI
from pydantic import BaseModel
from PIL import Image as PILImage

# ============================================================================
# Modal App Configuration
# ============================================================================

app = modal.App("molmo-7b-d-api")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .env({
        "HF_HOME": "/cache/huggingface",
        "TRANSFORMERS_CACHE": "/cache/huggingface",
        "TRANSFORMERS_NO_TF": "1",
        "USE_TF": "0",
        "TF_CPP_MIN_LOG_LEVEL": "3",
    })
    .pip_install(
        "torch>=2.5.0",
        "torchvision>=0.18.0",
        "transformers==4.46.0",
        "pillow>=10.0.0",
        "einops>=0.7.0",
        "accelerate>=0.28.0",
        "fastapi[standard]>=0.104.0",
        "uvicorn[standard]>=0.24.0",
    )
)

# Persistent job store using modal.Dict (survives container restarts)
jobs = modal.Dict.from_name("molmo-7b-d-jobs", create_if_missing=True)

# ============================================================================
# Request/Response Models
# ============================================================================

class ClassifyRequest(BaseModel):
    """Image classification request."""
    image_base64: str


# ============================================================================
# GPU Job Function (runs independently)
# ============================================================================

@app.function(image=image, gpu="A100", memory=(30 * 1024, 40 * 1024), timeout=600)
def classify_gpu_job(job_id: str, image_base64: str) -> dict:
    """
    Standalone GPU job - runs independently, stores results in modal.Dict.

    Timing instrumentation built-in:
    - Logs all major stages with timestamps
    - Returns timing breakdown in result
    """
    import torch
    from transformers import AutoModelForCausalLM, AutoProcessor, GenerationConfig
    from transformers.modeling_utils import PreTrainedModel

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
        print(f"[{job_id}] GPU job starting", flush=True)

        # ====== Stage 1: Compatibility Patch ======
        t0 = time.time()
        if not hasattr(PreTrainedModel, "all_tied_weights_keys"):
            print(f"[{job_id}] Patching PreTrainedModel.all_tied_weights_keys", flush=True)
            PreTrainedModel.all_tied_weights_keys = {}
        stage_timings["patch"] = time.time() - t0

        # ====== Stage 2: Load Processor ======
        t0 = time.time()
        print(f"[{job_id}] Loading processor (Molmo-7B-D-0924)", flush=True)
        processor = AutoProcessor.from_pretrained(
            "allenai/Molmo-7B-D-0924",
            trust_remote_code=True,
        )
        stage_timings["processor_load"] = time.time() - t0
        print(f"[{job_id}] Processor loaded in {stage_timings['processor_load']:.1f}s", flush=True)

        # ====== Stage 3: Load Model ======
        t0 = time.time()
        print(f"[{job_id}] Loading model (Molmo-7B-D-0924, bfloat16, device_map=auto)", flush=True)
        model = AutoModelForCausalLM.from_pretrained(
            "allenai/Molmo-7B-D-0924",
            trust_remote_code=True,
            torch_dtype=torch.bfloat16,
            device_map="auto",
        )
        model.eval()
        stage_timings["model_load"] = time.time() - t0
        print(f"[{job_id}] Model loaded in {stage_timings['model_load']:.1f}s", flush=True)

        if torch.cuda.is_available():
            gpu_mem = torch.cuda.memory_allocated() / 1e9
            print(f"[{job_id}] GPU memory: {gpu_mem:.1f}GB allocated", flush=True)

        # ====== Stage 4: Decode Image ======
        t0 = time.time()
        print(f"[{job_id}] Decoding image", flush=True)
        img = PILImage.open(BytesIO(base64.b64decode(image_base64))).convert("RGB")
        stage_timings["decode_image"] = time.time() - t0
        print(f"[{job_id}] Image decoded in {stage_timings['decode_image']:.1f}s", flush=True)

        # ====== Stage 5: Prepare Inputs ======
        t0 = time.time()
        print(f"[{job_id}] Preparing inputs", flush=True)
        prompt = (
            "You are analyzing an image for a robot retrieval task. "
            "Identify: (1) What household object is this? "
            "(2) What surface/environment? (3) Any obstacles or clutter? "
            "Answer concisely in 2-3 lines."
        )

        inputs = processor.process(
            images=[img],
            text=prompt,
        )

        # Add batch dimension, move to device, and cast to model dtype
        inputs = {
            k: v.unsqueeze(0).to(model.device).to(torch.bfloat16)
               if hasattr(v, "unsqueeze") and v.dtype in [torch.float32, torch.float64]
               else v.unsqueeze(0).to(model.device) if hasattr(v, "unsqueeze")
               else v
            for k, v in inputs.items()
        }

        # Add position_ids if not present
        if "position_ids" not in inputs:
            seq_length = inputs["input_ids"].shape[1]
            inputs["position_ids"] = torch.arange(
                seq_length, dtype=torch.long, device=model.device
            ).unsqueeze(0)

        stage_timings["prepare_inputs"] = time.time() - t0
        print(f"[{job_id}] Inputs prepared in {stage_timings['prepare_inputs']:.1f}s", flush=True)

        # ====== Stage 6: Model Inference ======
        t0 = time.time()
        print(f"[{job_id}] Starting inference (max_new_tokens=300)", flush=True)
        with torch.inference_mode():
            output = model.generate_from_batch(
                inputs,
                GenerationConfig(max_new_tokens=300),
                tokenizer=processor.tokenizer,
            )
        stage_timings["inference"] = time.time() - t0
        print(f"[{job_id}] Inference complete in {stage_timings['inference']:.1f}s", flush=True)

        # ====== Stage 7: Decode Output ======
        t0 = time.time()
        print(f"[{job_id}] Decoding output", flush=True)
        prompt_len = inputs["input_ids"].size(1)
        generated_tokens = output[0, prompt_len:]
        reasoning = processor.tokenizer.decode(generated_tokens, skip_special_tokens=True)
        stage_timings["decode_output"] = time.time() - t0
        print(f"[{job_id}] Output decoded in {stage_timings['decode_output']:.1f}s", flush=True)

        # ====== Parse Result ======
        lines = reasoning.lower().split("\n")
        object_type = "unknown"
        environment = "unknown"
        obstacles = "none"

        for line in lines:
            if any(x in line for x in ["object", "item", "is a", "is the"]):
                object_type = line.strip()[:100]
            if any(x in line for x in ["surface", "environment", "floor", "table", "on a"]):
                environment = line.strip()[:100]
            if any(x in line for x in ["obstacle", "clutter", "clear"]):
                obstacles = line.strip()[:100]

        result = {
            "object_type": object_type,
            "environment": environment,
            "obstacles": obstacles,
            "confidence": 0.85,
            "reasoning": reasoning[:256],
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


# ============================================================================
# FastAPI Endpoints
# ============================================================================

web_app = FastAPI(
    title="Molmo-7B-D Classifier",
    description="Image classification with async GPU job spawning (AI2)",
)


@web_app.post("/api/classify")
def api_classify(req: ClassifyRequest):
    """Submit image for classification (returns immediately with job_id)."""
    job_id = str(uuid.uuid4())
    now = time.time()
    jobs[job_id] = {
        "status": "queued",
        "created_at": now,
        "updated_at": now,
    }
    print(f"[{job_id}] Job queued", flush=True)
    # Spawn GPU job asynchronously (non-blocking)
    classify_gpu_job.spawn(job_id, req.image_base64)
    return {
        "status": "queued",
        "job_id": job_id,
    }


@web_app.get("/api/classify/{job_id}")
def api_result(job_id: str) -> Dict[str, Any]:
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
    return {"ok": True, "model": "Molmo-7B-D-0924"}


# ============================================================================
# ASGI App
# ============================================================================

@app.function(image=image)
@modal.asgi_app(requires_proxy_auth=True)
def api():
    """Serve FastAPI app via ASGI."""
    return web_app
