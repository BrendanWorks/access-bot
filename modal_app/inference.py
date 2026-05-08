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
import json
import os
import re
import time
from dataclasses import dataclass
from typing import Optional

import modal


# Hardcoded classifiers to avoid Modal import issues
@dataclass
class DroppedObjectDetection:
    object_type: str
    object_description: str
    location: str
    surface_type: str
    obstacles: str
    grasp_point: str
    confidence: float
    reasoning: str
    raw_response: str


def parse_dropped_object_response(response: str) -> DroppedObjectDetection:
    """Parse a dropped object detection response into structured data."""
    match = re.search(r"\{.*\}", response, re.DOTALL)
    parsed = {}
    if match:
        try:
            data = json.loads(match.group(0))
            parsed = {
                "object_type": str(data.get("object_type", "unknown")).lower().strip(),
                "object_description": str(data.get("object_description", "")).strip(),
                "location": str(data.get("location", "")).strip(),
                "surface_type": str(data.get("surface_type", "unknown")).lower().strip(),
                "obstacles": str(data.get("obstacles", "")).strip(),
                "grasp_point": str(data.get("grasp_point", "")).strip(),
                "confidence": float(data.get("confidence", 0.0)),
                "reasoning": str(data.get("reasoning", "")).strip(),
            }
        except (json.JSONDecodeError, ValueError):
            pass

    return DroppedObjectDetection(
        object_type=parsed.get("object_type", "unknown"),
        object_description=parsed.get("object_description", ""),
        location=parsed.get("location", ""),
        surface_type=parsed.get("surface_type", "unknown"),
        obstacles=parsed.get("obstacles", ""),
        grasp_point=parsed.get("grasp_point", ""),
        confidence=parsed.get("confidence", 0.0),
        reasoning=parsed.get("reasoning", ""),
        raw_response=response,
    )


APP_NAME = "porch-patrol-inference"
MODEL_NAME = "allenai/Molmo2-ER-4B"
GPU_TYPE = "A100-40GB"
KEEP_WARM = 0  # set to 1 during active testing; 0 saves cost

# Prompts hardcoded here (avoids importing modal_app.prompts in Modal container)
THREAT_ASSESSMENT_PROMPT = """You are analyzing a porch security camera frame to assess delivery vs. theft.

ANALYZE IN THIS ORDER (be very specific):
1. **Clothing & Appearance**: Describe the person's shirt/jacket color, pants type (jeans, cargo, sweatpants, dress pants?), logos or branding, whether clothing is uniform/matched (same color top and bottom indicates delivery). Flag: hoodie pulled low, face covering, sweatpants, mismatched colors = suspicious.
2. **Gait & Confidence**: Do they walk directly to the door with purpose, or do they scan/hesitate/look around? Thieves look over their shoulder. Delivery people move with confidence.
3. **Vehicle Context**: Is there a marked delivery vehicle (UPS truck, Amazon van, USPS vehicle) visible in the driveway or street? This is the strongest delivery signal.
4. **What they're carrying and how**: Box, package, bag? Held securely or awkwardly? Are they holding a scanner/clipboard (delivery indicator)?
5. **Interaction with porch**: Do they PLACE a package at the door (delivery) or GRAB a package FROM the porch (pickup/theft)? Do they linger or move quickly?

CRITICAL RULES:
- If no person is visible in the frame, classify as NORMAL with high confidence. Do not invent a person.
- Describe only what you can actually see. Do not fabricate uniforms, logos, or details.
- If person is wearing hoodie pulled low, sweatpants, or mismatched clothing colors → likely SUSPICIOUS.
- If no delivery vehicle visible and no uniform elements → likely SUSPICIOUS.
- If they're grabbing a package that's already there → PICKUP or SUSPICIOUS depending on context.
- If they're placing a new package → DELIVERY (especially if uniform + vehicle present).

Respond in JSON:
{
  "description": "detailed observations from steps 1-5 above",
  "classification": "DELIVERY|PICKUP|NORMAL|SUSPICIOUS",
  "confidence": 0.0-1.0,
  "reasoning": "why this classification based on the detailed observations"
}
"""

DROPPED_OBJECT_PROMPT = """You are analyzing a floor/surface image to help a mobile robot retrieve a dropped object.

CRITICAL: Before you answer anything, you MUST identify the specific object. Do not guess. Do not default to common categories. Look carefully at every detail.

STEP 1 - OBJECT IDENTIFICATION (mandatory, must complete before proceeding):
Examine the object in detail:
- Shape: Is it round, rectangular, cylindrical, irregular?
- Size: Estimate relative to surrounding context (small coin-sized, hand-sized, larger?)
- Color(s): What specific colors do you see?
- Texture: Smooth, ridged, metallic, plastic, fabric, rubber?
- Distinguishing features: Any text, logos, buttons, patterns, openings?
- Material indicators: Does it appear metal, plastic, glass, organic (food)?

Based on these observations, what is this object? Choose from: banana, keys, phone, pen, glasses, wallet, remote_control, flashlight, game_controller, bottle, salt_shaker, scissors, spoon, tape, tomato, or OTHER.

Do not say "looks like it could be a banana" — commit: "This is a [SPECIFIC OBJECT]."

STEP 2 - LOCATION & SURFACE:
- Where is it on the floor/surface? (center, edge, corner, under furniture?)
- What surface type? (tile, carpet, hardwood, concrete?)
- Estimated distance from camera?
- Any obstacles blocking access?

STEP 3 - GRASP STRATEGY:
Based on the object type identified in Step 1, what's the optimal grasp point?
- For keys: grab the keyring loop
- For phone: approach from the side, avoid the screen
- For banana: approach the stem area
- For pen: pinch grip on the barrel
- For bottle: top of the cap or the neck
- For glasses: from the side of the frame
- Etc.

STEP 4 - CONFIDENCE:
How confident are you in this identification? (0.0-1.0)
- High (0.8+): Clear, distinct object with no ambiguity
- Medium (0.5-0.8): Recognizable but some uncertainty due to angle/lighting/clutter
- Low (<0.5): Ambiguous or partially hidden

Respond in JSON only:
{
  "object_type": "[EXACT OBJECT NAME]",
  "object_description": "[detailed description from Step 1]",
  "location": "[position and distance from Step 2]",
  "surface_type": "tile|carpet|hardwood|concrete|other",
  "obstacles": "none or description",
  "grasp_point": "[specific grasp strategy from Step 3]",
  "confidence": 0.0-1.0,
  "reasoning": "[why you're confident or uncertain in this identification]"
}
"""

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
        """Run reasoning on a base64-encoded JPEG.

        Returns dict with raw response + timing. Parsing is done by the caller.
        """
        from PIL import Image
        import torch

        prompt_text = prompt or THREAT_ASSESSMENT_PROMPT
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

        return {
            "raw_response": text,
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


@app.function(image=image)
@modal.fastapi_endpoint(method="POST")
def dropped_object_endpoint(payload: dict) -> dict:
    """HTTPS endpoint for dropped object detection and retrieval.
    POST {"image_b64": "<base64 jpeg>", "prompt": "<optional custom prompt>"}
    Returns object type, location, surface, obstacles, grasp point, and confidence.
    """
    image_b64 = payload.get("image_b64")
    if not image_b64:
        return {"error": "missing image_b64"}

    prompt = payload.get("prompt") or DROPPED_OBJECT_PROMPT

    vision = PorchVision()
    result = vision.reason.remote(image_b64, prompt)

    # Parse the dropped object specific JSON response
    detection = parse_dropped_object_response(result["raw_response"])

    return {
        "object_type": detection.object_type,
        "object_description": detection.object_description,
        "location": detection.location,
        "surface_type": detection.surface_type,
        "obstacles": detection.obstacles,
        "grasp_point": detection.grasp_point,
        "confidence": detection.confidence,
        "reasoning": detection.reasoning,
        "latency_ms": result["latency_ms"],
    }


@app.local_entrypoint()
def main(image_path: str, mode: str = "porch"):
    """CLI for ad-hoc testing.

    Usage (porch detection):
        modal run modal_app/inference.py::main --image-path data/test_images/example.jpg

    Usage (dropped object detection):
        modal run modal_app/inference.py::main --image-path data/test_images/example.jpg --mode dropped-object
    """
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("ascii")

    vision = PorchVision()

    if mode == "dropped-object":
        result = vision.reason.remote(image_b64, DROPPED_OBJECT_PROMPT)
        detection = parse_dropped_object_response(result["raw_response"])

        print("\n=== Dropped Object Detection Result ===")
        print(f"Object Type:    {detection.object_type}")
        print(f"Description:    {detection.object_description}")
        print(f"Location:       {detection.location}")
        print(f"Surface Type:   {detection.surface_type}")
        print(f"Obstacles:      {detection.obstacles}")
        print(f"Grasp Point:    {detection.grasp_point}")
        print(f"Confidence:     {detection.confidence}")
        print(f"Reasoning:      {detection.reasoning}")
        print(f"Latency:        {result['latency_ms']}ms")
    else:
        result = vision.reason.remote(image_b64)

        print("\n=== Porch Security Result ===")
        print(f"Latency:        {result['latency_ms']}ms")
        print(f"\nRaw response:\n{result['raw_response']}")
        return

    print(f"\nRaw response:\n{result['raw_response']}")
