#!/usr/bin/env python3
"""
Standalone MolmoPoint test - verify model works before Modal integration.
Based on HuggingFace official examples.
"""

import sys
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor

def test_molmopoint_standalone():
    """Test MolmoPoint locally with prescription bottle image."""

    print("=" * 70)
    print("MolmoPoint Standalone Test")
    print("=" * 70)

    # Model and image paths
    MODEL_ID = "allenai/MolmoPoint-8B"
    IMAGE_PATH = "data/test_images/RX_Bottle.jpg"

    print(f"\n1️⃣  Loading model: {MODEL_ID}")
    try:
        processor = AutoProcessor.from_pretrained(
            MODEL_ID,
            trust_remote_code=True,
            padding_side="left",
        )
        print(f"   ✓ Processor loaded")

        model = AutoModelForImageTextToText.from_pretrained(
            MODEL_ID,
            trust_remote_code=True,
            torch_dtype=torch.bfloat16,
            device_map="auto",
            low_cpu_mem_usage=True,
        )
        model.eval()
        print(f"   ✓ Model loaded")
        print(f"   Model dtype: {next(model.parameters()).dtype}")
        print(f"   Has extract_image_points: {hasattr(model, 'extract_image_points')}")

    except Exception as e:
        print(f"   ✗ Failed to load model: {e}")
        return False

    print(f"\n2️⃣  Loading image: {IMAGE_PATH}")
    try:
        image = Image.open(IMAGE_PATH).convert("RGB")
        print(f"   ✓ Image loaded: {image.size}")
    except Exception as e:
        print(f"   ✗ Failed to load image: {e}")
        return False

    print(f"\n3️⃣  Creating inference prompt (asking for pointing)")
    prompt = """You are analyzing an image to help a mobile robot grasp a dropped object.

The object to retrieve: prescription bottle

TASK: Point to exactly where the robot should grasp the prescription bottle.

Please point to:
1. The best grasp location on the prescription bottle
2. Another part of the object (top or bottom) to help define its bounding box

Then describe:
- Surface type (tile, carpet, hardwood, concrete, other)
- Any obstacles blocking access
- Confidence in your grasp strategy (0.0-1.0)
- Brief reasoning for why this is a good grasp point

Focus on clear spatial pointing. The robot will use your point coordinates."""

    print(f"   ✓ Prompt created ({len(prompt)} chars)")

    print(f"\n4️⃣  Preparing inputs with pointing metadata")
    try:
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image", "image": image},
                ],
            }
        ]

        # Request pointing metadata - THIS IS CRITICAL for MolmoPoint
        inputs = processor.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
            padding=True,
            return_pointing_metadata=True,  # CRITICAL: Request pointing metadata
        )

        print(f"   ✓ Inputs prepared")
        print(f"   Input keys: {list(inputs.keys())}")

        # Extract and save metadata
        metadata = inputs.pop("metadata")
        print(f"   Metadata keys: {list(metadata.keys())}")
        print(f"   Token pooling shape: {metadata['token_pooling'].shape if 'token_pooling' in metadata else 'N/A'}")

        # Move inputs to device
        inputs = {k: v.to(model.device) for k, v in inputs.items()}
        print(f"   Input IDs shape: {inputs['input_ids'].shape}")

    except Exception as e:
        print(f"   ✗ Failed to prepare inputs: {e}")
        import traceback
        traceback.print_exc()
        return False

    print(f"\n5️⃣  Running inference (generating with logits processor)")
    try:
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            # THIS is critical: use build_logit_processor_from_inputs
            # It ensures MolmoPoint generates the right special tokens for pointing
            output = model.generate(
                **inputs,
                max_new_tokens=300,
                do_sample=False,
                logits_processor=model.build_logit_processor_from_inputs(inputs),
            )

        print(f"   ✓ Generation complete")
        print(f"   Output shape: {output.shape}")

    except Exception as e:
        print(f"   ✗ Generation failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    print(f"\n6️⃣  Processing generated tokens")
    try:
        prompt_len = inputs["input_ids"].size(1)
        generated_tokens = output[0, prompt_len:]
        print(f"   ✓ Extracted generated tokens")
        print(f"   Generated tokens shape: {generated_tokens.shape}")
        print(f"   First 20 token IDs: {generated_tokens[:20]}")

    except Exception as e:
        print(f"   ✗ Failed to extract tokens: {e}")
        return False

    print(f"\n7️⃣  Post-processing (keeping special tokens for point extraction)")
    try:
        generated_text = processor.post_process_image_text_to_text(
            generated_tokens,
            skip_special_tokens=False,  # CRITICAL: Keep special tokens
            clean_up_tokenization_spaces=False
        )[0]

        print(f"   ✓ Generated text processed")
        print(f"   Text length: {len(generated_text)}")
        print(f"   Text preview: {generated_text[:200]}")

        if len(generated_text) == 0:
            print(f"   ⚠️  WARNING: Generated text is empty!")
            print(f"   This means the model didn't generate output")
            return False

    except Exception as e:
        print(f"   ✗ Post-processing failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    print(f"\n8️⃣  Extracting pixel coordinates from special tokens")
    try:
        if not hasattr(model, 'extract_image_points'):
            print(f"   ✗ Model doesn't have extract_image_points method!")
            return False

        points = model.extract_image_points(
            generated_text,
            metadata["token_pooling"],
            metadata["subpatch_mapping"],
            metadata["image_sizes"]
        )

        print(f"   ✓ Points extracted")
        print(f"   Points: {points}")
        print(f"   Number of points: {len(points)}")

        if len(points) == 0:
            print(f"   ⚠️  WARNING: No points extracted!")
            print(f"   This means the model didn't generate pointing tokens")
            print(f"   Check if the prompt properly requests pointing")
            return False

        # Analyze points
        for i, point in enumerate(points):
            print(f"   Point {i}: object_id={point[0]}, image_num={point[1]}, x={point[2]}, y={point[3]}")

    except Exception as e:
        print(f"   ✗ Point extraction failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    print(f"\n" + "=" * 70)
    print(f"✅ SUCCESS: MolmoPoint works standalone!")
    print(f"=" * 70)
    print(f"\nKey findings:")
    print(f"  • Model loaded successfully")
    print(f"  • Generated {len(points)} pointing tokens")
    print(f"  • First point (grasp location): ({points[0][2]}, {points[0][3]})")
    print(f"\nNext: Wire this into Modal with these settings:")
    print(f"  • return_pointing_metadata=True in apply_chat_template")
    print(f"  • logits_processor=model.build_logit_processor_from_inputs(inputs)")
    print(f"  • skip_special_tokens=False in post_process_image_text_to_text")
    print(f"  • extract_image_points() for coordinate extraction")

    return True

if __name__ == "__main__":
    success = test_molmopoint_standalone()
    sys.exit(0 if success else 1)
