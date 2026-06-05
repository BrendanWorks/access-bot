"""Prompt templates for porch security scenarios.

Molmo2-ER-4B is trained heavily on pointing tasks — it outputs pixel-accurate
(x, y) coordinates for referenced objects. We exploit that with structured
queries: ask the model to POINT at people, packages, and hands, then reason
about the geometric relationship.

Three prompt families:
  1. THREAT_ASSESSMENT_PROMPT — single-prompt classification (baseline)
  2. POINTING_PROMPTS         — structured pointing for geometric reasoning
  3. SCENE_DESCRIPTION_PROMPT — free-form description (debugging / iteration)
"""

# --------------------------------------------------------------------------
# Baseline: single-pass classification
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# Pointing-based: structured grounding (Molmo's strength)
# --------------------------------------------------------------------------

POINT_PEOPLE = "Point to all people visible in this image."
POINT_PACKAGES = "Point to all packages, boxes, or delivery items visible on the porch."
POINT_HANDS = "Point to the hands of every person visible in this image."
POINT_VEHICLES = "Point to any delivery vehicles (trucks, vans, cars) visible."
POINT_UNIFORMS = "Point to any person wearing a delivery uniform or carrying delivery equipment."

# A composite pointing prompt — the model can return multiple labeled points.
COMPOSITE_POINTING = """Locate the following in this porch scene. Return one row per item.

For each person, output: PERSON <id> at (x, y), <description of clothing/uniform>
For each package or delivery box, output: PACKAGE <id> at (x, y)
For each hand near (within visible reach of) a package, output: REACHING_HAND <person_id>:<package_id> at (x, y)
For any visible vehicle, output: VEHICLE at (x, y), <type>

If a category has no instances, omit it entirely. Use image pixel coordinates."""


# --------------------------------------------------------------------------
# Free-form (for debugging / prompt iteration)
# --------------------------------------------------------------------------

SCENE_DESCRIPTION_PROMPT = """You are observing a residential porch. Describe what you see in this image:
1. Are there any people visible? If so, what are they doing and where are they?
2. Are there any packages, deliveries, or objects of interest on the porch?
3. What is each person carrying, if anything?
4. What is the apparent intent of the activity (delivery, pickup, theft, normal passage)?

Be specific about positions, movements, and observable behaviors. Do not speculate beyond what is visible."""


# --------------------------------------------------------------------------
# Dropped Object Detection & Retrieval (VQA with Coordinate Grounding)
# --------------------------------------------------------------------------
# All VQA prompts include [OBJECT], [X], [Y] placeholders.
# Substitute at runtime: prompt.replace("[OBJECT]", object_name).replace("[X]", x).replace("[Y]", y)

SCENE_COMPLEXITY = "The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image. Look at the entire scene. How complex is the environment for a robot trying to retrieve this object? Respond with exactly one word -- Low, Medium, or High -- followed by one sentence explaining why."

OBJECT_STABILITY = "The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image. Is the object stable enough for a robot to attempt a grasp without it rolling, sliding, or tipping? Respond with exactly one word -- Stable, Unstable, or Unknown -- followed by one sentence explaining why."

OBSTACLES = "The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image. Are there any obstacles on the floor directly between the camera and the object within one meter? Only consider objects on the floor in the immediate foreground. Respond with exactly one word -- Yes, No, or Unknown -- followed by one sentence describing what you see."

APPROACH_ANGLE = "The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image. At what angle in degrees should a robot approach to attempt a grasp? 0 degrees is directly from the front, 90 is from the right, 180 from behind, 270 from the left. Respond with a number between 0 and 359, followed by one sentence explaining your reasoning."

CONFIDENCE = "The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image. How confident are you that a grasp attempt will succeed given the object's position, stability, and accessibility? Respond with exactly two words -- Very High, High, Medium, Low, or Very Low -- followed by one sentence explaining your reasoning."

GO_NO_GO = "The target object [OBJECT] has been located at pixel coordinates ([X], [Y]) in this image. Should a robot attempt to retrieve this object? Consider visibility, accessibility, and safety. Respond with exactly one word -- Go or NoGo -- followed by one sentence explaining your reasoning."
