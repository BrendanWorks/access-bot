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
