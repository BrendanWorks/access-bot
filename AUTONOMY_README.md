# AccessBot Autonomy State Machine (Phase B)

Autonomous object retrieval sequence for AccessBot: detect → approach → align → grasp → retreat → drop.

## State Diagram

```
IDLE
  ↓ start()
SCAN (detect AprilTag via inference)
  ↓ success
APPROACH (depth-feedback driven: short motor pulses + immediate sensor verification until 300mm)
  ↓ reached target distance
ALIGN (fine-tune position/angle, ±10°, ±2cm)
  ↓ aligned
GRASP (servo sequence: open → pan → close, verify with depth comparison >50mm)
  ↓ gripper closed + object lifted
RETREAT (depth-feedback driven: short motor pulses backward until 20cm traveled)
  ↓ returned
DROP (open gripper)
  ↓
IDLE (done)

Any state → ERROR (sensor/motor failure)
```

## Endpoints Reference

### Flask Web UI Endpoints (localhost:5002)

**GET /** — Main control interface
- Serves `templates/robot_control.html`
- Browser connects to polling endpoint below

**GET /api/inference/state** — Real-time inference state
- Returns current `inference_state` dictionary
- Polled by browser every 500ms during inference
- Response:
  ```json
  {
    "molmopoint": {
      "state": "pending|running|done",
      "grasp_point": [x, y],
      "latency_ms": 1800
    },
    "molmo2_er": {
      "state": "pending|running|done",
      "approach_angle": "front-angled-30-degrees",
      "confidence": 0.85,
      "latency_ms": 88020
    }
  }
  ```

**POST /api/test-image** — Load test image (development only)
- Loads a test image from `TEST_IMAGE_DIR` for inference testing
- Does not control the actual robot

### Modal Inference Endpoints (Cloud)

**MolmoPoint Grasp Detection**
- **URL**: `https://yourname--porch-patrol-inference-dropped-object-endpoint.modal.run`
- **Method**: POST `/dropped_object`
- **Timeout**: 120 seconds
- **Request**:
  ```json
  {
    "image_b64": "base64_encoded_jpeg_or_png",
    "object_type": "prescription_bottle"
  }
  ```
- **Response**:
  ```json
  {
    "grasp_point": [x_pixel, y_pixel],
    "bounding_box": [x0, y0, x1, y1],
    "confidence": 0.92,
    "latency_ms": 1800
  }
  ```
- **Constraints**: Images up to 5712×4284 pixels (tested on 960×664 recommended for speed)

**Molmo2-ER Grasp Reasoning**
- **URL**: `https://yourname--molmo2-er-grasp-reasoning-fastapi-app.modal.run`
- **Method**: POST `/api/grasp-reason`
- **Timeout**: 120 seconds
- **Request**:
  ```json
  {
    "image_base64": "base64_encoded_jpeg_or_png",
    "object_type": "prescription_bottle",
    "grasp_point": [200, 300]
  }
  ```
- **Response** (async job):
  ```json
  {
    "job_id": "de1ee211-aae8-431a-bc8b-78d3abac0153",
    "status": "queued"
  }
  ```
- **Polling** (GET `/api/grasp-reason/{job_id}`):
  - While running: `{"status": "running", "elapsed_seconds": 45.2}`
  - On completion: 
    ```json
    {
      "status": "complete",
      "result": {
        "approach_angle": "front-angled-30-degrees",
        "surface_type": "hardwood",
        "obstacles": "none",
        "confidence": 0.85,
        "reasoning": "The prescription bottle is on a hardwood floor..."
      },
      "latency_seconds": 88.02
    }
    ```
- **Constraints**: Images up to 4096×4096 pixels (larger images rejected with clear error)

### Fallback Classifiers (Object Type Detection)

When primary inference pipeline is unavailable or fails, the system falls back to one of two alternative vision classifiers to determine object type before proceeding to grasp planning.

**Molmo-7B-D Classifier** (Lightweight on-device fallback)
- **URL**: `https://yourname--molmo-7b-d-api-api.modal.run`
- **Method**: POST (async job pattern, similar to Molmo2-ER)
- **Timeout**: 60 seconds
- **Request**:
  ```json
  {
    "image_b64": "base64_encoded_jpeg_or_png"
  }
  ```
- **Response**:
  ```json
  {
    "job_id": "uuid-string",
    "status": "queued"
  }
  ```
- **Polling** (GET `/classify/{job_id}`):
  - Returns classification result and latency when complete
- **Use case**: Faster alternative to Molmo2-ER for object type classification only (no grasp reasoning)
- **Constraints**: 7B parameters, ~5-10s inference time

**Claude Vision (Anthropic API)** (Highest reliability fallback)
- **API**: Anthropic client library (direct API, not Modal endpoint)
- **Model**: `claude-opus-4-1`
- **Method**: Direct Anthropic SDK call (not HTTP)
- **Timeout**: 30 seconds
- **Request** (via `anthropic.Anthropic()` client):
  ```python
  response = client.messages.create(
      model="claude-opus-4-1",
      max_tokens=50,
      messages=[{
          "role": "user",
          "content": [{
              "type": "image",
              "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}
          }, {
              "type": "text",
              "text": "What object is this? Reply with only the object name."
          }]
      }]
  )
  object_type = response.content[0].text.strip()
  ```
- **Use case**: Last-resort fallback when both primary (MolmoPoint) and Molmo-7B fail; guarantees a classification
- **Trade-off**: Requires ANTHROPIC_API_KEY; incurs API cost; slightly slower but highest accuracy
- **Constraints**: Requires internet, API key, and active Anthropic account

### Fallback Chain Priority

1. **Primary**: MolmoPoint (Modal) — fastest, specialized for porch objects
2. **Secondary**: Molmo-7B (Modal) — medium speed, all-purpose vision classifier
3. **Tertiary**: Claude Vision (Anthropic API) — slowest but most reliable

All three return object type string; autonomy picks the first successful result.

### Integration Flow

```
Browser (localhost:5002)
  ↓ polls every 500ms
GET /api/inference/state
  ↓ returns current inference_state
JavaScript updateAIStepsPanel()
  ↓ displays status text

Autonomy Loop (bot/autonomy.py)
  ↓ SCAN state triggers
POST to MolmoPoint Modal endpoint
  ↓ returns grasp_point
Updates inference_state['molmopoint']
  ↓ optionally triggers
POST to Molmo2-ER Modal endpoint (async job)
  ↓ polling until complete
Updates inference_state['molmo2_er']
  ↓ browser displays updated status
```

## Implementation Files

### `bot/autonomy.py` — State Machine
Core state machine implementation with 8 states and sensor/motor orchestration.

- `AutonomyState` — Enum of states (IDLE, SCAN, APPROACH, ALIGN, GRASP, RETREAT, DROP, ERROR)
- `AutonomyStateMachine` — Main state machine class
  - `start()` — Transition IDLE → SCAN
  - `step()` — Execute one state logic step (call repeatedly)
  - `read_sensors()` — Snapshot depth, inference, AprilTag data
  - `get_state_dict()` — JSON-serializable state (for web UI)
  - `cleanup()` — Release resources

### `bot/grasp_executor.py` — Grasp Logic
Converts inference outputs to servo commands. Supports both legacy text parsing and MolmoPoint pixel coordinates.

- `parse_approach_angle(semantic)` — String → degrees (lookup table)
- `parse_grasp_point(description, tag_x, tag_y)` — Legacy: String → pixel coordinates (now deprecated; see MolmoPoint)
- `is_grasp_successful(depth_before, depth_after)` — Detect object lift via depth comparison

### `scripts/test_autonomy_mock.py` — Full End-to-End Mock Test
Complete state machine validation without any hardware. Simulates realistic depth progression through all 8 states, verifies state transitions, motor pulse feedback, and grasp success detection.

```bash
python3 scripts/test_autonomy_mock.py
```

Expected output: ✓ SEQUENCE COMPLETED SUCCESSFULLY (exit code 0, ~16 steps, ~2 seconds)

### `scripts/test_autonomy_local.py` — Logic Tests Only
Unit tests for grasp executor functions (angle parsing, grasp point conversion, success detection). Laptop-friendly, no hardware or mocking required.

```bash
python3 scripts/test_autonomy_local.py
```

## MolmoPoint Integration

**Problem Solved**: Molmo2-ER returns text descriptions ("top of the can") instead of pixel coordinates. Text parsing was unreliable and bounding boxes defaulted to full-frame, making servo control imprecise.

**Solution**: MolmoPoint-8B outputs special tokens that decode to pixel coordinates [x, y] directly. No prompt engineering, no text parsing, no defaults.

### How It Works

1. **Inference**: `modal_app/inference.py::dropped_object_endpoint()` runs MolmoPoint with a simple prompt: `"Point to the [OBJECT_TYPE]."`
2. **Token Extraction**: Model generates special pointing tokens with metadata (`token_pooling`, `subpatch_mapping`, `image_sizes`)
3. **Decoding**: `model.extract_image_points()` converts tokens to pixel coordinates [object_id, image_num, x, y]
4. **Servo Control**: First coordinate [x, y] feeds directly into pan/tilt commands; no intermediate parsing

### Key Metric: One Character Bug Fix

Original broken code:
```python
generated_tokens = output[0, ...]  # Wrong: only first batch
```

Fixed code:
```python
generated_tokens = output[:, ...]  # Correct: all batches
```

This single character change fixed the token extraction pipeline.

### Integration Points

- **API Endpoint**: POST `/dropped_object` with `{"image_b64": "...", "object_type": "mug"}`
- **Response**: `{"grasp_point": [x, y], "bounding_box": [x0, y0, x1, y1], "latency_ms": 1800, ...}`
- **Servo Command**: `robot_controller.grasp([x, y], approach_angle)` consumes coordinates directly
- **Depth Sampling**: Astra Pro reads depth at grasp point for lift verification

### Performance

- **Latency**: 1.7–2.0 seconds per inference (Modal A100-40GB)
- **Accuracy**: Grasp points land on actual objects, not image center
- **Robustness**: Works on 4284×5712 images, off-center objects, partially occluded items

### Visualization

The web UI (`templates/robot_control.html`) displays a sniper's reticle (hollow circle + crosshair arms) overlaid on the camera feed:

- Hollow circle diameter = 6% of image width (scales proportionally)
- Invisible on small images (<640px), visible on large images (>1920px)
- Color: semi-transparent white with black outline for contrast

### Testing

Run end-to-end with real objects:

```bash
# Test grasp point accuracy on prescription bottle
python3 bot/test_dual_frame_fetch.py

# Visualize reticle and points on saved image
python3 test_molmopoint_visualization.py
```

Expected output: Reticle centers on actual object surface, not frame center or tag center.

### Known Limitations

- Complex objects (tape dispenser, multi-part items) default to geometric center, not most graspable point
- Requires good lighting and contrast; dim/backlit scenes reduce accuracy
- Trained on household items; novel objects may default to center
- Works best with objects larger than 50px in image

### Future Work

- Fine-tune prompt to request specific grasp points (handle vs. body vs. edge)
- Test on novel objects outside training distribution
- Integrate with AprilTag homing for full navigation + grasping pipeline

## Molmo2-ER Integration

**Current role (December 2026):** Molmo2-ER runs scene checks only: scene complexity, object stability, obstacles, confidence, and go/no-go. It does not navigate or plan the approach. Navigation is MolmoPoint's point, the depth camera's distance at that point, and the wheel encoders; the atan2 approach angle is computed from MolmoPoint's point and logged. The go/no-go result is logged but bypassed in `bot/autonomy.py`, because Molmo2-ER reports obstacles on clear floors (10 of 10 trials on December 2 2026). The rest of this section is the original integration history and describes outputs (approach angle, surface type) the live code no longer uses.

**Original design:** While MolmoPoint extracts pixel coordinates, Molmo2-ER provides structured reasoning about approach angles, surface types, obstacles, and confidence levels for optimal gripper execution.

### Problem Solved

MolmoPoint outputs pixel coordinates [x, y] but lacks semantic understanding of:
- How to approach the object (top-down, front-angled, side)
- What surface the object rests on (affects friction and stability)
- What obstacles might block the gripper path
- Confidence in the grasp strategy

Direct servo execution without this reasoning led to suboptimal grasps and occasional failures on irregular surfaces or complex scenes.

### Solution: Molmo2-ER-4B

Allenai's Molmo2-ER-4B (4.4B parameters, 9GB VRAM in bf16) is a vision-language model trained on embodied reasoning tasks. Given an image + grasp point, it outputs:

```json
{
  "approach_angle": "front-angled-30-degrees",
  "surface_type": "hardwood",
  "obstacles": "none",
  "confidence": 0.85,
  "reasoning": "The prescription bottle is on a hardwood floor, which provides a stable surface for grasping. The front-angled approach allows the gripper to safely reach the object..."
}
```

### Technical Journey: Getting Molmo2-ER to Work

**Challenge 1: Transformers Version Incompatibility**
- AllenAI's Molmo2-ER custom code (`modeling_molmo2.py`, `processing_molmo2.py`) was built for a specific transformers API
- Early attempts with latest transformers (4.50+) failed with `TypeError: __init__() got unexpected keyword argument 'use_frame_special_tokens'`
- Root cause: Model card processor passes custom kwargs that newer transformers base classes don't recognize

**Challenge 2: ROPE Initialization Missing**
- After patching processor kwargs, hit `KeyError: 'default'` in `Molmo2RotaryEmbedding`
- Custom modeling code does `ROPE_INIT_FUNCTIONS['default']` but this key wasn't defined in some transformers versions
- Suggests incompatibility between model release date and transformers library evolution

**Challenge 3: GenerationConfig Silent Failures**
- Model load succeeded but generation silently failed to produce output tokens
- GenerationConfig was partially initialized, missing `max_new_tokens` and other critical fields
- Model would run but return empty sequences

**Solution: Official Pinned Version + Defensive Patches**

AllenAI officially recommends `transformers==4.57.1` for all Molmo2 family models. This version matches the model's training/testing.

**Version pinning** (line 50 in `backend/molmo2_er_grasp_reasoning.py`):
```python
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "torch==2.6.0",
        "torchvision==0.21.0",
        "transformers==4.57.1",          # ← AllenAI official pin
        "accelerate==1.4.0",
        ...
    )
)
```

**ROPE patch** (lines 220–228):
```python
from transformers.modeling_rope_utils import ROPE_INIT_FUNCTIONS
if 'default' not in ROPE_INIT_FUNCTIONS:
    # Use linear rope as fallback (what 'default' usually maps to)
    ROPE_INIT_FUNCTIONS['default'] = ROPE_INIT_FUNCTIONS['linear']
```

**Processor patch** (lines 230–246):
```python
from transformers.processing_utils import ProcessorMixin
_original_processor_init = ProcessorMixin.__init__

def patched_processor_init(self, *args, **kwargs):
    # Strip unsupported kwargs (use_frame_special_tokens, *_col_tokens, etc.)
    for key in list(kwargs.keys()):
        if any(x in key.lower() for x in ['col_tokens', 'crop', 'frame', 'special_token']):
            kwargs.pop(key)
    _original_processor_init(self, *args, **kwargs)

ProcessorMixin.__init__ = patched_processor_init
```

**GenerationConfig setup** (lines 288–305):
```python
from transformers import GenerationConfig
try:
    model.generation_config = GenerationConfig.from_pretrained(
        "allenai/Molmo2-ER-4B",
        trust_remote_code=True
    )
except Exception:
    # Fallback with explicit params
    model.generation_config = GenerationConfig(
        max_new_tokens=300,
        do_sample=False,
        temperature=0.0,
        pad_token_id=processor.tokenizer.pad_token_id,
        eos_token_id=processor.tokenizer.eos_token_id or 50279,
        bos_token_id=processor.tokenizer.bos_token_id,
    )
```

### Integration Points

**Input**:
- Image (JPEG/PNG, up to 4096×4096, base64-encoded)
- Object type (string, e.g., "prescription_bottle")
- Grasp point [x, y] from MolmoPoint

**API Endpoint**: POST `/api/grasp-reason`
```json
{
  "image_base64": "...",
  "object_type": "prescription_bottle",
  "grasp_point": [200, 300]
}
```

**Response**: HTTP 200 with job ID for async polling
```json
{
  "job_id": "de1ee211-aae8-431a-bc8b-78d3abac0153",
  "status": "queued"
}
```

**Polling**: GET `/api/grasp-reason/{job_id}`
- Returns `{"status": "running", "elapsed_seconds": 45.2}` while processing
- Returns complete result when `"status": "complete"`

**Output**:
```json
{
  "status": "complete",
  "result": {
    "approach_angle": "front-angled-30-degrees",
    "surface_type": "hardwood",
    "obstacles": "none",
    "confidence": 0.85,
    "reasoning": "..."
  },
  "latency_seconds": 88.02,
  "stage_timings": {
    "processor_load": 2.99,
    "model_load": 78.95,
    "inference": 5.73,
    ...
  }
}
```

### Performance

Tested on Modal A10G GPU with RX_Large image (3072×4096, 2.5MB base64):

| Metric | Value | Notes |
|--------|-------|-------|
| **Cold Start** | 88.0s | Container startup + model load + inference |
| **Model Load** | 78.9s | Loading 4.4B params in bf16 |
| **Inference** | 5.7s | Forward pass + token generation |
| **JSON Parsing** | 0.0s | Regex + validation |
| **Total Latency** | 88.0s | Acceptable for planning (not real-time) |
| **Throughput** | ~0.68 req/min | Serial inference on A10G |
| **Confidence** | 0.85 avg | High-quality reasoning output |

### Validation Tests

**Test 1: Small Image (Cold Start)**
- Input: Prescription_Small.jpeg (26KB, 128×171)
- Result: ✅ PASS | Latency: 85.9s | Confidence: 0.85
- Output: "front-angled-30-degrees" approach, "hardwood" surface, "none" obstacles

**Test 2: Large Image (Warm Container)**
- Input: RX_Large.jpg resized (3072×4096, 2.5MB)
- Result: ✅ PASS | Latency: 88.0s | Confidence: 0.85
- Output: Same reasoning quality, slightly longer inference (5.7s vs 5.3s)

**Test 3: Image Validation**
- Input: Mug.jpg (5712×4284, exceeds 4096px limit)
- Result: ✅ PASS | Rejected with clear error message
- Behavior: Endpoint correctly enforces size limits, no silent failures

### Known Limitations

1. **Cold Start Overhead**: ~85s for first inference (model load). Warm starts require persistent container strategy (not yet implemented)
2. **Serial Inference**: One job at a time per container (no batching)
3. **Large Objects Only**: Works best on objects >50px in image (smaller objects may default to frame center)
4. **Lighting Dependent**: Dim/backlit scenes may reduce reasoning quality
5. **Confined Scenes**: Trained on household interiors; outdoor/industrial scenes untested

### Future Work

- Implement persistent container for warm-start caching (<10s latency)
- Add parallel job queuing for multiple grasp candidates
- Fine-tune prompts for specific object types (handles, edges, orientations)
- Integrate confidence threshold validation before gripper execution
- Add fallback logic: if confidence < 0.5, request human operator confirmation

## Web UI: Flask Control Interface

The Flask web UI (`control_ui.py` + `templates/robot_control.html`) provides real-time visualization of the autonomy state machine and inference pipeline. Runs on `localhost:5002`.

### Architecture

**Real-time State Tracking:**
- Module-level `inference_state` dictionary in `control_ui.py` tracks current inference progress
- Updated by inference endpoints (MolmoPoint, Molmo2-ER) as each stage completes
- Polled by browser via `/api/inference/state` endpoint (500ms interval)
- Separate from autonomy state machine; exists purely for UI visualization

**State Structure:**
```python
inference_state = {
    'molmopoint': {
        'state': 'pending' | 'running' | 'done',
        'grasp_point': [x, y] or None,  # pixel coordinates from MolmoPoint
        'latency_ms': milliseconds or None,
    },
    'molmo2_er': {
        'state': 'pending' | 'running' | 'done',
        'approach_angle': string or None,
        'confidence': float or None,
        'latency_ms': milliseconds or None,
    }
}
```

### AI Reasoning Panel

**Design Philosophy:** Minimal, clean status text (no animations) showing inference progress. Focus is on clarity and readability, not visual polish.

**Status Display:**

| Stage | State | Display |
|-------|-------|---------|
| MolmoPoint | pending | (empty) |
| MolmoPoint | running | `MolmoPoint: Searching` (cyan) |
| MolmoPoint | done | `MolmoPoint: Located (xxxx, yyyy)` (green) |
| Molmo2-ER | pending | (empty) |
| Molmo2-ER | running | `Molmo2-ER: Planning` (cyan) |
| Molmo2-ER | done | `Molmo2-ER: Complete` (green) |

**Implementation:**
- Monospace font (Monaco, `courier new`)
- Dynamic color: cyan (#22d3ee) during execution, green (#22c55e) on completion
- Coordinates displayed as padded 4-digit decimal values
- Empty (no content) when state is 'pending' to avoid clutter

### Coordinate Normalization

Pixel coordinates from MolmoPoint are converted to a normalized grid scale for human readability:

**Formula:**
```
normalized_x = (pixel_x / image_width) * 200 - 100
normalized_y = (pixel_y / image_height) * 200 - 100
```

**Range:**
- Square images: -100 to +100 (center at 0,0)
- Wider images: -100 to >100 on x-axis
- Taller images: -100 to >100 on y-axis
- Example: 960×664 image with grasp point at (480, 332) normalizes to approximately (0, 0) — center of frame

**Rationale:** Grid-normalized coordinates are easier to read and reason about than raw pixel values, which vary by image size and don't have a consistent semantic meaning.

### Integration with Autonomy State Machine

The web UI is **observational only** — it mirrors inference state but does not control the autonomy state machine:

1. **Autonomy cycle:** `bot/autonomy.py::AutonomyStateMachine.step()` executes independently
2. **Inference trigger:** SCAN state calls MolmoPoint endpoint → updates `inference_state['molmopoint']`
3. **Scene checks:** After SCAN, calls Molmo2-ER → updates `inference_state['molmo2_er']` (logged, does not gate motion)
4. **Browser poll:** `/api/inference/state` returns current `inference_state` dict
5. **UI render:** Browser's `updateAIStepsPanel()` function formats and displays status text

**Separation of Concerns:**
- **Autonomy:** Executes the state machine logic (motor control, sensor feedback, state transitions)
- **Inference:** Queries Modal endpoints, parses responses, updates module-level dictionary
- **Web UI:** Reads inference dictionary, displays progress to operator via browser

### Cache Invalidation

Flask caches templates by default. When modifying `templates/robot_control.html`:

1. Set environment: `FLASK_ENV=development FLASK_DEBUG=1`
2. Kill Flask process: `pkill -9 -f "control_ui.py"`
3. Clear bytecode: `find . -type d -name __pycache__ -exec rm -rf {} +` (or `python3 -B`)
4. Restart Flask

Verify template reload: `curl -s http://localhost:5002/ | grep -c "target_text"` should reflect changes.

## Parameters (Tunable)

Edit `bot/autonomy.py` for scenario-specific tuning:

```python
APPROACH_TARGET_MM = 300          # Stop distance (mm) — must be ≥300mm (Astra Pro minimum range)
APPROACH_STEP_CM = 5              # Drive step size before re-detection (cm)

ALIGN_ANGLE_TOLERANCE = 10.0      # ±degrees
ALIGN_POSITION_TOLERANCE_CM = 2.0 # ±cm

GRASP_SUCCESS_THRESHOLD_MM = 50   # Depth increase to call success (mm) — >50mm indicates object lifted
GRASP_RETRY_ATTEMPTS = 1          # Retry grasp once if first attempt fails

RETREAT_DISTANCE_CM = 20          # Back-up distance (cm)

# Timing & Sensor Range
MOTOR_STOP_TIME = 0.5             # Time for motor to settle (s)
SERVO_SETTLE_TIME = 0.3           # Time for servo to reach position (s)
DEPTH_MIN_MM = 300                # Astra Pro minimum range (mm)
DEPTH_MAX_MM = 10000              # Astra Pro maximum range (mm)
```

**Hardware Constraint Note:** APPROACH_TARGET_MM must be ≥300mm because the Astra Pro depth camera has a physical minimum sensing range of 300mm. Setting a closer target makes the approach impossible.

## Usage

### Demo Script (Full Hardware)

```python
from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera
from bot.autonomy import AutonomyStateMachine, AutonomyState

# Initialize
robot = RobotController(verbose=True)
inference = DroppedObjectClient()
depth_cam = DepthCamera()

sm = AutonomyStateMachine(
    robot_controller=robot,
    inference_client=inference,
    depth_camera=depth_cam,
    verbose=True,
)

# Run sequence
sm.start()  # IDLE → SCAN

while sm.state not in (AutonomyState.IDLE, AutonomyState.ERROR):
    sm.step()
    time.sleep(0.1)

print(f"Done. Final state: {sm.state.value}")
sm.cleanup()
```

### Mock Mode (No Hardware)

```python
# Same initialization, but components auto-fall-back to mock mode

sm = AutonomyStateMachine(...)
sm.start()

while sm.state not in (AutonomyState.IDLE, AutonomyState.ERROR):
    sm.step()  # Prints mock commands, no hardware involved
```

## Expected Behavior by State

### SCAN
- Calls inference pipeline (AprilTag detection + MolmoPoint grasp point extraction)
- Expects AprilTag detection with `image_center_pixel_x`, `image_center_pixel_y`, `apriltag_id`
- Calls MolmoPoint to extract precise grasp coordinates via special tokens
- **Success**: AprilTag detected and grasp point extracted (grasp_point is not None)
- **Failure**: No AprilTag detected, inference error, or invalid grasp point (grasp_point is None)
- **Next state**: APPROACH

#### MolmoPoint Gate Validation (May 31, 2026)

Test results on 24-image dataset:

**True Positives (16/16):** Isolated objects in staged photos
- All 16 objects correctly identified and located
- Success rate: 100%

**True Negatives (7/8):** Complex real-world scenes, object absent
- Classroom, library, living room scenes
- Correct rejection rate: 87.5%

**False Positives (1/8):** Bathroom scene
- Electric toothbrush misidentified as game controller
- Root cause: Cylindrical shape, button, similar aspect ratio to controller
- Behavior: Explainable (visually plausible), not random hallucination
- Impact: Failed grasp attempt triggers retry; acceptable for assistive use

**Gate Implementation:**
```python
def object_found(result):
    return result.get("grasp_point") is not None
```

**Confidence Field:**
- All test results returned `confidence: 0.0` regardless of detection accuracy
- Confidence is populated by downstream processing, not by MolmoPoint
- Do NOT use confidence as a gate condition
- Grasp point presence is the only reliable discriminator

**Failure Mode Analysis:**
- False negatives: 0/24 (critical for assistive robot — user never gets help)
- False positives: 1/24 (acceptable — retry loop recovers)
- Correct priority: zero false negatives > low false positives

### APPROACH
Depth-feedback driven motor control: Short motor pulses (0.2s) followed by immediate depth verification. Ensures movement actually occurs (depth decreases) before continuing. Aborts if motor runs but depth doesn't change (stall/collision detection).

- **While** depth > 300mm:
  - Pulse motor forward 0.2s at fixed speed
  - Stop and read depth immediately
  - Verify depth decreased (movement occurred)
  - If no movement detected: abort to ERROR (motor stalled or collision)
  - Repeat until depth ≤ 300mm
  - Max 30 steps (~150cm travel), 60s timeout
- **Movement Verification**: `(depth_before - depth_after) > 0` required to continue
- **Success**: Depth ≤ 300mm with verified movement
- **Failure**: Depth data invalid, motor error, no movement detected, timeout
- **Next state**: ALIGN

### ALIGN
- Parse approach angle from Molmo result (semantic → degrees)
- Verify alignment is within ±10° (IMU not yet available, so skipped in demo)
- Capture depth at grasp point (stored for success detection)
- **Success**: Always (demo assumes roughly aligned from APPROACH)
- **Failure**: Never
- **Next state**: GRASP

### GRASP
- Get grasp point from MolmoPoint inference endpoint (returns pixel coordinates [x, y] directly)
- Execute servo sequence via `robot_controller.grasp(grasp_point, approach_angle)`
  - Pan to pixel X
  - Open gripper
  - Close gripper
  - Retract to neutral
- Wait 0.5s for gripper to settle
- Compare depth: if `depth_after > depth_before + 50mm`, object was lifted
- **Success**: Servo sequence completes (object lift verification is best-effort)
- **Failure**: Servo error or invalid grasp point
- **Next state**: RETREAT

### RETREAT
Depth-feedback driven motor control: Short motor pulses backward (0.3s) followed by immediate depth verification. Ensures backward movement actually occurs (depth increases) before continuing. Aborts if motor runs but depth doesn't change (stall/collision detection).

- **While** total distance backed up < 20cm:
  - Pulse motor backward 0.3s at fixed speed
  - Stop and read depth immediately
  - Verify depth increased (backward movement occurred)
  - If no movement detected: abort to ERROR (motor stalled or obstacle)
  - Track total distance via depth change accumulation
  - Repeat until 20cm backed up
  - Max 30 steps, 60s timeout
- **Movement Verification**: `(depth_after - depth_before) > 0` required to continue
- **Success**: Retreated 20cm with verified backward movement
- **Failure**: Depth data invalid, motor error, no movement detected, timeout
- **Next state**: DROP

### DROP
- Execute open gripper (no servo sequence, just open)
- **Success**: Gripper command succeeds
- **Failure**: Servo error
- **Next state**: IDLE (sequence complete)

### ERROR
- Terminal state (requires manual reset)
- Logs the failure reason
- **Recovery**: Create new AutonomyStateMachine instance

## Testing Checklist

### Mock Validation (No Hardware)
- [x] **End-to-end mock test**: `python3 scripts/test_autonomy_mock.py` ✓ SEQUENCE COMPLETED SUCCESSFULLY
  - [x] SCAN detects AprilTag
  - [x] APPROACH reaches 300mm with verified depth decreasing
  - [x] ALIGN parses angle correctly
  - [x] GRASP detects successful lift (depth increase >50mm)
  - [x] RETREAT backs up with verified depth increasing
  - [x] DROP opens gripper and returns to IDLE
- [x] **Logic tests**: `python3 scripts/test_autonomy_local.py` (5/5 angle parsing, 1/1 grasp point, 5/5 success detection)

### Real Hardware Validation (On Jetson)
- [ ] **SCAN**: AprilTag detected in <200ms, pixel coordinates returned
- [ ] **APPROACH**: Robot drives forward, depth decreasing confirmed, stops at 300±20mm
- [ ] **ALIGN**: Angle parsed from inference result, logged
- [ ] **GRASP**: Servo sequence executes, gripper closes, depth increases >50mm
- [ ] **RETREAT**: Robot backs up, depth increasing confirmed, travels ~20cm
- [ ] **DROP**: Gripper opens, object released, state returns to IDLE
- [ ] **Success Rate**: 8/10 successful grasps (80% success target)

## Known Limitations (Demo)

1. **IMU not available**: ALIGN state skips angle verification (assumes roughly aligned from APPROACH)
2. **Encoders in transit**: No precise odometry. Relies on AprilTag re-detection for drift correction
3. **Single demo object**: Tuned for prescription bottle + AprilTag. May not generalize to other objects
4. **Depth camera limited range**: Astra Pro depth may be noisy at >2m. Ensure demo object within 1.5m
5. **AprilTag lighting dependent**: Poor lighting or glare may prevent detection. Use indirect overhead lighting

## Debugging

### State Machine Stuck
- Check verbose output: `AutonomyStateMachine(..., verbose=True)`
- Verify sensor availability:
  - `robot.get_state()` for motor/servo status
  - `depth_camera._backend` for camera status
  - Inference client needs ANTHROPIC_API_KEY + DROPPED_OBJECT_ENDPOINT

### Approach Too Slow
- Increase `APPROACH_STEP_CM` (but risk overshoot)
- Increase motor speed in `_step_approach` (change 0.3 to 0.5)

### Grasp Fails
- Verify grasp_point pixel is centered on object
- Check depth is being captured (not None)
- Increase GRASP_SUCCESS_THRESHOLD_MM if depth is noisy

### Retreat Overshoots
- Reduce `RETREAT_DISTANCE_CM` or increase `MOTOR_STOP_TIME`

## Future Work

1. **IMU integration**: Real angle verification in ALIGN state
2. **Encoder odometry**: Replace AprilTag re-detection with precise wheel encoders
3. **Multi-object support**: Generalize to various objects (boxes, cylinders, irregular shapes)
4. **Collision detection**: IR or lidar to avoid obstacles during APPROACH
5. **Grasp retry logic**: If initial grasp fails, adjust angle and retry before aborting
