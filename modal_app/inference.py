"""Modal app: Molmo2-ER inference endpoint for porch security reasoning.

Deploy with:
    modal deploy modal_app/inference.py

Test:
    python scripts/test_inference.py data/test_images/example.jpg
"""

import base64
import io
import os
import time
from typing import Optional

import modal

from . import prompts
from .classifier import Decision, parse_response


APP_NAME = "porch-patrol-inference"
MODEL_NAME = "allenai/Molmo2-ER-4B"
GPU_TYPE = "A10G"
KEEP_WARM = 0  # Set to 1 during active test sessions; 0 for idle/cost savings.

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git")
    .pip_install(
        "torch==2.4.0",
        "torchvision==0.19.0",
        "transformers>=4.45.0",
        "accelerate>=0.34.0",
        "pillow>=10.0.0",
        "einops>=0.8.0",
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
        from transformers import AutoModelForCausalLM, AutoProcessor

        os.environ["HF_HOME"] = CACHE_DIR
        os.environ["TRANSFORMERS_CACHE"] = CACHE_DIR

        print(f"Loading {MODEL_NAME}...")
        t0 = time.time()
        self.processor = AutoProcessor.from_pretrained(
            MODEL_NAME, trust_remote_code=True, cache_dir=CACHE_DIR
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            MODEL_NAME,
            trust_remote_code=True,
            torch_dtype=torch.bfloat16,
            device_map="cuda",
            cache_dir=CACHE_DIR,
        )
        self.model.eval()
        print(f"Model loaded in {time.time() - t0:.1f}s")

    @modal.method()
    def reason(self, image_b64: str, prompt: Optional[str] = None) -> dict:
        """Run threat-assessment reasoning on a base64-encoded image.

        Returns a dict containing the raw response, parsed decision, and timing.
        """
        from PIL import Image
        import torch

        if prompt is None:
            prompt = prompts.THREAT_ASSESSMENT_PROMPT

        img_bytes = base64.b64decode(image_b64)
        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")

        t0 = time.time()
        inputs = self.processor.process(images=[img], text=prompt)
        inputs = {k: v.to(self.model.device).unsqueeze(0) for k, v in inputs.items()}

        with torch.inference_mode():
            output = self.model.generate_from_batch(
                inputs,
                max_new_tokens=300,
                do_sample=False,
                stop_strings="<|endoftext|>",
                tokenizer=self.processor.tokenizer,
            )

        generated_tokens = output[0, inputs["input_ids"].size(1):]
        text = self.processor.tokenizer.decode(generated_tokens, skip_special_tokens=True)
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
    """HTTPS endpoint for the bot to POST images and receive decisions.

    Expected payload: {"image_b64": "<base64>"}
    """
    image_b64 = payload.get("image_b64")
    if not image_b64:
        return {"error": "missing image_b64"}

    vision = PorchVision()
    result = vision.reason.remote(image_b64)
    return result


@app.local_entrypoint()
def main(image_path: str):
    """Local CLI for ad-hoc testing.

    Usage: modal run modal_app/inference.py --image-path data/test_images/example.jpg
    """
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("ascii")

    vision = PorchVision()
    result = vision.reason.remote(image_b64)

    print("\n=== Result ===")
    print(f"Classification: {result['classification']}")
    print(f"Confidence: {result['confidence']}")
    print(f"Reasoning: {result['reasoning']}")
    print(f"Actions: {result['actions']}")
    print(f"Latency: {result['latency_ms']}ms")
    print(f"\nRaw response:\n{result['raw_response']}")
