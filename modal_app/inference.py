"""Modal inference endpoint: Dropped object grasp planning with MolmoPoint.

Model:
- MolmoPoint-8B: Outputs pixel coordinates [x, y] for precise grasp point localization
- Used for dropped object retrieval: "Point to the [OBJECT_TYPE]" → [x, y]

Deploy:
    modal deploy modal_app/inference.py

Quick test (uses Modal's local entrypoint):
    modal run modal_app/inference.py::main --image-path data/test_images/example.jpg --object-type mug

Test the deployed HTTP endpoint:
    curl -X POST https://yourname--porch-patrol-inference-dropped-object-endpoint.modal.run/ \
      -H "Content-Type: application/json" \
      -d '{"image_b64": "...", "object_type": "mug"}'
"""

import base64
import io
import os
import time
from typing import Optional

import modal


APP_NAME = "porch-patrol-inference"
MODEL_NAME = "allenai/MolmoPoint-8B"  # MolmoPoint for direct pixel coordinate extraction
GPU_TYPE = "A100-40GB"
KEEP_WARM = 0  # set to 1 during active testing; 0 saves cost

# Prompt for dropped object grasp planning
DROPPED_OBJECT_PROMPT = """Point to the [OBJECT_TYPE]."""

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
        print(f"✓ Loaded {MODEL_NAME}")
        print(f"Model type: {type(self.model).__name__}")
        print(f"Model dtype: {next(self.model.parameters()).dtype}")
        print(f"Has extract_image_points: {hasattr(self.model, 'extract_image_points')}")
        if torch.cuda.is_available():
            print(f"GPU memory after load: {torch.cuda.memory_allocated() / 1e9:.2f} GB")
        print(f"Model loaded in {time.time() - t0:.1f}s")

    @modal.method()
    def reason(self, image_b64: str, prompt: Optional[str] = None, object_type: Optional[str] = None) -> dict:
        """Run reasoning on a base64-encoded JPEG with MolmoPoint for direct point extraction.

        If object_type is provided, it will be injected into the prompt as [OBJECT_TYPE].
        Returns dict with extracted points + raw response + timing.
        """
        from PIL import Image
        import torch

        prompt_text = prompt or DROPPED_OBJECT_PROMPT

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
        # MolmoPoint: request pointing metadata for coordinate extraction
        try:
            inputs = self.processor.apply_chat_template(
                messages,
                tokenize=True,
                add_generation_prompt=True,
                return_tensors="pt",
                return_dict=True,
                padding=True,
                return_pointing_metadata=True,
            )
            metadata = inputs.pop("metadata")
            inputs = {k: v.to(self.model.device) for k, v in inputs.items()}
            print(f"[MolmoPoint] Input IDs shape: {inputs['input_ids'].shape}")

            with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
                output = self.model.generate(
                    **inputs,
                    logits_processor=self.model.build_logit_processor_from_inputs(inputs),
                    max_new_tokens=300,
                )

            print(f"[MolmoPoint] Output shape: {output.shape}")
            input_token_count = inputs["input_ids"].size(1)
            output_token_count = output.shape[1]
            print(f"[MolmoPoint] Input tokens: {input_token_count}, Output tokens: {output_token_count}")

            if output_token_count <= input_token_count:
                print(f"[MolmoPoint] WARNING: Model generated {output_token_count - input_token_count} new tokens (or negative!)")

            generated_tokens = output[:, input_token_count:]
            print(f"[MolmoPoint] Generated tokens shape: {generated_tokens.shape}")
            print(f"[MolmoPoint] Raw token IDs (first 50): {generated_tokens[0, :min(50, generated_tokens.shape[1])].tolist()}")

            # Decode to see actual tokens
            try:
                sample_text = self.processor.decode(generated_tokens[0])
                print(f"[MolmoPoint] Decoded sample (first 100 chars): {sample_text[:100]}")
            except Exception as e:
                print(f"[MolmoPoint] Decode failed: {e}")

            # MolmoPoint: extract points from special tokens (keep special tokens for point decoding)
            generated_text = self.processor.post_process_image_text_to_text(
                generated_tokens,
                skip_special_tokens=False,
                clean_up_tokenization_spaces=False
            )[0]
            print(f"[MolmoPoint] Generated text length: {len(generated_text)}, content: '{generated_text[:300]}'")

            # Extract pixel coordinates from generated tokens
            if len(generated_text) > 0:
                print(f"[MolmoPoint] Metadata keys: {list(metadata.keys())}")
                points = self.model.extract_image_points(
                    generated_text,
                    metadata["token_pooling"],
                    metadata["subpatch_mapping"],
                    metadata["image_sizes"]
                )
                print(f"[MolmoPoint] Extracted {len(points)} points: {points}")
            else:
                print(f"[MolmoPoint] WARNING: Generated text is empty, skipping point extraction")
                points = []
        except Exception as e:
            print(f"[MolmoPoint] ERROR during inference: {e}")
            import traceback
            traceback.print_exc()
            points = []
            generated_text = ""

        latency_ms = (time.time() - t0) * 1000

        print(f"[DIAGNOSTIC-2] MolmoPoint raw points: {points}, PIL Image dims: {img.width}x{img.height}", flush=True)
        return {
            "points": points,  # List of [object_id, image_num, x, y]
            "raw_response": generated_text,
            "latency_ms": round(latency_ms, 1),
            "image_width": img.width,
            "image_height": img.height,
        }


@app.function(image=image)
@modal.fastapi_endpoint(method="POST", requires_proxy_auth=True)
def dropped_object_endpoint(payload: dict) -> dict:
    """HTTPS endpoint for dropped object grasp planning with MolmoPoint.
    POST {"image_b64": "<base64 jpeg>", "object_type": "<object name>", "prompt": "<optional custom prompt>"}

    object_type: Required. The object to grasp (banana, phone, mug, etc.)
    Returns pixel coordinates for grasp point, bounding box, and reasoning.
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

    # MolmoPoint returns direct pixel coordinates as list of [object_id, image_num, x, y]
    points = result.get("points", [])
    img_width = result.get("image_width", 640)
    img_height = result.get("image_height", 480)
    print(f"[DIAGNOSTIC-3] Modal response: image_width={img_width}, image_height={img_height}, (fallback check: result.get('image_width')={result.get('image_width')}, result.get('image_height')={result.get('image_height')})", flush=True)

    # Extract grasp point: use first point if available, otherwise default to center
    grasp_point = None
    if points and len(points) > 0:
        # points format: [[object_id, image_num, x, y], ...]
        # Use the first point as grasp location
        grasp_point = [int(points[0][2]), int(points[0][3])]

    # Estimate bounding box from points if multiple points available
    bbox = None
    if points and len(points) >= 2:
        # If we have 2+ points, treat as opposite corners of bounding box
        x_coords = [p[2] for p in points[:2]]
        y_coords = [p[3] for p in points[:2]]
        bbox = [min(x_coords), min(y_coords), max(x_coords), max(y_coords)]
    elif grasp_point:
        # Fallback: estimate 80x80 box around grasp point
        gx, gy = grasp_point
        bbox = [max(0, gx - 40), max(0, gy - 40), min(img_width - 1, gx + 40), min(img_height - 1, gy + 40)]

    return {
        "object_type": object_type,
        "grasp_point": grasp_point,
        "bounding_box": bbox,
        "points": points,  # Raw point data from MolmoPoint
        "latency_ms": result["latency_ms"],
    }


@app.local_entrypoint()
def main(image_path: str, object_type: str = ""):
    """CLI for ad-hoc testing.

    Usage (dropped object grasp planning):
        modal run modal_app/inference.py::main --image-path data/test_images/example.jpg --object-type mug
    """
    if not object_type:
        print("Error: --object-type required")
        return

    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("ascii")

    vision = PorchVision()
    result = vision.reason.remote(image_b64, DROPPED_OBJECT_PROMPT, object_type)

    points = result.get("points", [])
    print("\n=== Dropped Object Grasp Planning Result ===")
    print(f"Object Type:    {object_type}")
    print(f"Points:         {points}")
    print(f"Latency:        {result['latency_ms']}ms")

    if points and len(points) > 0:
        grasp_x, grasp_y = int(points[0][2]), int(points[0][3])
        print(f"Grasp Point:    ({grasp_x}, {grasp_y})")
    else:
        print(f"Grasp Point:    None")

    print(f"\nRaw response:\n{result['raw_response']}")
