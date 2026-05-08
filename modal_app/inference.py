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
    location: str
    surface_type: str
    obstacles: str
    grasp_point: str
    approach_angle: str
    confidence: float
    reasoning: str
    raw_response: str


def parse_dropped_object_response(response: str) -> DroppedObjectDetection:
    """Parse a dropped object grasp strategy response into structured data."""
    match = re.search(r"\{.*\}", response, re.DOTALL)
    parsed = {}
    if match:
        try:
            data = json.loads(match.group(0))
            parsed = {
                "object_type": str(data.get("object_type", "unknown")).lower().strip(),
                "location": str(data.get("location", "")).strip(),
                "surface_type": str(data.get("surface_type", "unknown")).lower().strip(),
                "obstacles": str(data.get("obstacles", "")).strip(),
                "grasp_point": str(data.get("grasp_point", "")).strip(),
                "approach_angle": str(data.get("approach_angle", "")).strip(),
                "confidence": float(data.get("confidence", 0.0)),
                "reasoning": str(data.get("reasoning", "")).strip(),
            }
        except (json.JSONDecodeError, ValueError):
            pass

    return DroppedObjectDetection(
        object_type=parsed.get("object_type", "unknown"),
        location=parsed.get("location", ""),
        surface_type=parsed.get("surface_type", "unknown"),
        obstacles=parsed.get("obstacles", ""),
        grasp_point=parsed.get("grasp_point", ""),
        approach_angle=parsed.get("approach_angle", ""),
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

The object type has already been identified as: [OBJECT_TYPE]

Your job is to determine the optimal grasp strategy for this specific object.

STEP 1 - LOCATE THE OBJECT:
- Where is it on the floor/surface? (center, edge, corner, under furniture?)
- What surface type? (tile, carpet, hardwood, concrete?)
- Estimated distance from camera?
- Any obstacles blocking access?

STEP 2 - ANALYZE THE OBJECT FOR GRASPING:
Look at the [OBJECT_TYPE] in this image and determine:
- What material is it? (ceramic, plastic, metal, glass, fabric, rubber?)
- What's the most stable grip point?
- Are there any fragile areas to avoid?
- What approach angle works best?

STEP 3 - GRASP STRATEGY (object-specific):
Based on the [OBJECT_TYPE], recommend the grasp approach:

- **banana**: Approach the stem end, pinch grip
- **keys**: Grab the keyring loop or largest key
- **phone**: Side grip, avoid screen
- **pen**: Barrel pinch grip, avoid the tip
- **glasses**: Pinch from the bridge or temple
- **wallet**: Flat grip from the edge, avoid opening
- **remote_control**: Side grip, avoid buttons
- **flashlight**: Barrel grip below the lens
- **game_controller**: Two-hand grip on sides or handles
- **bottle**: Top of cap or neck
- **salt_shaker**: Top of the cap/shaker head
- **scissors**: Handle grip (avoid blades)
- **spoon**: Handle grip at the end
- **tape**: Edge grip to unroll or grab the spool
- **tomato**: Gentle pinch to avoid bruising
- **mug**: Handle grip or rim pinch
- **[OBJECT_TYPE]**: [Use visual analysis to infer safe grasp point]

STEP 4 - CONFIDENCE:
How confident are you in this grasp strategy? (0.0-1.0)
- High (0.8+): Clear approach, no obstacles, stable grip point visible
- Medium (0.5-0.8): Workable but some uncertainty due to angle/clutter
- Low (<0.5): Difficult to grasp or significant obstacles

Respond in JSON only:
{
  "object_type": "[OBJECT_TYPE]",
  "location": "[position and distance]",
  "surface_type": "tile|carpet|hardwood|concrete|other",
  "obstacles": "none or description",
  "grasp_point": "[specific grasp strategy]",
  "approach_angle": "[direction to approach from]",
  "confidence": 0.0-1.0,
  "reasoning": "[why this grasp strategy and confidence level]"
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
    def reason(self, image_b64: str, prompt: Optional[str] = None, object_type: Optional[str] = None) -> dict:
        """Run reasoning on a base64-encoded JPEG.

        If object_type is provided, it will be injected into the prompt as [OBJECT_TYPE].
        Returns dict with raw response + timing. Parsing is done by the caller.
        """
        from PIL import Image
        import torch

        prompt_text = prompt or THREAT_ASSESSMENT_PROMPT

        # Inject object_type into prompt if provided
        if object_type:
            prompt_text = prompt_text.replace("[OBJECT_TYPE]", object_type)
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
    """HTTPS endpoint for dropped object grasp planning.
    POST {"image_b64": "<base64 jpeg>", "object_type": "<object name>", "prompt": "<optional custom prompt>"}

    object_type: Required. The object to grasp (banana, phone, mug, etc.)
    Returns location, surface, obstacles, grasp point, approach angle, and confidence.
    """
    image_b64 = payload.get("image_b64")
    object_type = payload.get("object_type")

    if not image_b64:
        return {"error": "missing image_b64"}
    if not object_type:
        return {"error": "missing object_type"}

    prompt = payload.get("prompt") or DROPPED_OBJECT_PROMPT

    vision = PorchVision()
    result = vision.reason.remote(image_b64, prompt, object_type)

    # Parse the dropped object specific JSON response
    detection = parse_dropped_object_response(result["raw_response"])

    return {
        "object_type": detection.object_type,
        "location": detection.location,
        "surface_type": detection.surface_type,
        "obstacles": detection.obstacles,
        "grasp_point": detection.grasp_point,
        "approach_angle": getattr(detection, "approach_angle", ""),
        "confidence": detection.confidence,
        "reasoning": detection.reasoning,
        "latency_ms": result["latency_ms"],
    }


@app.local_entrypoint()
def main(image_path: str, mode: str = "porch", object_type: str = ""):
    """CLI for ad-hoc testing.

    Usage (porch detection):
        modal run modal_app/inference.py::main --image-path data/test_images/example.jpg

    Usage (dropped object grasp planning):
        modal run modal_app/inference.py::main --image-path data/test_images/example.jpg --mode dropped-object --object-type mug
    """
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("ascii")

    vision = PorchVision()

    if mode == "dropped-object":
        if not object_type:
            print("Error: --object-type required for dropped-object mode")
            return

        result = vision.reason.remote(image_b64, DROPPED_OBJECT_PROMPT, object_type)
        detection = parse_dropped_object_response(result["raw_response"])

        print("\n=== Dropped Object Grasp Planning Result ===")
        print(f"Object Type:    {detection.object_type}")
        print(f"Location:       {detection.location}")
        print(f"Surface Type:   {detection.surface_type}")
        print(f"Obstacles:      {detection.obstacles}")
        print(f"Grasp Point:    {detection.grasp_point}")
        print(f"Approach Angle: {detection.approach_angle}")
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
