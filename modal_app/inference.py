"""Modal app: Molmo2-ER-4B inference endpoint for porch security reasoning.

Deploy:
    modal deploy modal_app/inference.py

Quick test (uses Modal's local entrypoint):
    modal run modal_app/inference.py::main --image-path data/test_images/example.jpg

Test the deployed HTTP endpoint:
    export PORCH_ENDPOINT_URL=https://...modal.run
    python scripts/test_inference.py data/test_images/example.jpg
"""

import base64
import io
import os
import time
from typing import Optional

import modal

from . import prompts
from .classifier import parse_response


APP_NAME = "porch-patrol-inference"
MODEL_NAME = "allenai/Molmo2-ER-4B"
GPU_TYPE = "A100-40GB"
KEEP_WARM = 0  # set to 1 during active testing; 0 saves cost

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git")
    .pip_install(
        "torch==2.6.0",
        "torchvision==0.21.0",
        "transformers==4.57.1",
        "accelerate==1.4.0",
        "pillow>=10.0.0",
        "einops>=0.8.0",
        "requests>=2.31.0",
        "fastapi[standard]>=0.110.0",
    )
)

app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name("molmo2-er-cache", create_if_missing=True)
CACHE_DIR = "/cache"


@app.cls(
    gpu=GPU_TYPE,
    volumes={CACHE_DIR: volume},
    timeout=600,
    scaledown_window=300,
    min_containers=KEEP_WARM,
)
class PorchVision:
    @modal.enter()
    def load_model(self):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        os.environ["HF_HOME"] = CACHE_DIR
        os.environ["TRANSFORMERS_CACHE"] = CACHE_DIR

        print(f"Loading {MODEL_NAME}...")
        t0 = time.time()
        self.processor = AutoProcessor.from_pretrained(
            MODEL_NAME,
            trust_remote_code=True,
            padding_side="left",
            cache_dir=CACHE_DIR,
        )
        self.model = AutoModelForImageTextToText.from_pretrained(
            MODEL_NAME,
            trust_remote_code=True,
            torch_dtype=torch.bfloat16,
            device_map="auto",
            cache_dir=CACHE_DIR,
            low_cpu_mem_usage=True,
        )
        self.model.eval()
        print(f"Model dtype: {next(self.model.parameters()).dtype}")
        if torch.cuda.is_available():
            print(f"GPU memory after load: {torch.cuda.memory_allocated() / 1e9:.2f} GB")
        print(f"Model loaded in {time.time() - t0:.1f}s")

    @modal.method()
    def reason(self, image_b64: str, prompt: Optional[str] = None) -> dict:
        """Run threat-assessment reasoning on a base64-encoded JPEG.

        Returns a dict with parsed decision + raw response + timing.
        """
        from PIL import Image
        import torch

        prompt_text = prompt or prompts.THREAT_ASSESSMENT_PROMPT
        img = Image.open(io.BytesIO(base64.b64decode(image_b64))).convert("RGB")

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {"type": "image", "image": img},
                ],
            }
        ]

        t0 = time.time()
        inputs = self.processor.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
            padding=True,
        )
        inputs = {k: v.to(self.model.device) for k, v in inputs.items()}

        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            output = self.model.generate(
                **inputs,
                max_new_tokens=300,
                do_sample=False,
            )

        prompt_len = inputs["input_ids"].size(1)
        generated_tokens = output[0, prompt_len:]
        text = self.processor.decode(generated_tokens, skip_special_tokens=True).strip()
        latency_ms = (time.time() - t0) * 1000

        decision = parse_response(text)
        return {
            "raw_response": text,
            "classification": decision.classification.value,
            "confidence": decision.confidence.value,
            "reasoning": decision.reasoning,
            "actions": [a.value for a in decision.actions],
            "latency_ms": round(latency_ms, 1),
        }


@app.function(image=image)
@modal.fastapi_endpoint(method="POST")
def porch_endpoint(payload: dict) -> dict:
    """HTTPS endpoint for the bot. POST {"image_b64": "<base64 jpeg>"}."""
    image_b64 = payload.get("image_b64")
    if not image_b64:
        return {"error": "missing image_b64"}

    prompt = payload.get("prompt")  # optional override

    vision = PorchVision()
    return vision.reason.remote(image_b64, prompt)


@app.local_entrypoint()
def main(image_path: str):
    """CLI for ad-hoc testing.

    Usage: modal run modal_app/inference.py::main --image-path data/test_images/example.jpg
    """
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("ascii")

    vision = PorchVision()
    result = vision.reason.remote(image_b64)

    print("\n=== Result ===")
    print(f"Classification: {result['classification']}")
    print(f"Confidence:     {result['confidence']}")
    print(f"Reasoning:      {result['reasoning']}")
    print(f"Actions:        {result['actions']}")
    print(f"Latency:        {result['latency_ms']}ms")
    print(f"\nRaw response:\n{result['raw_response']}")
