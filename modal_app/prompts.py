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

THREAT_ASSESSMENT_PROMPT = """You are a porch security system. Analyze this scene and classify the activity.

Categories:
- NORMAL: No people present, or people clearly passing by without interacting with the porch.
- DELIVERY: A person (often in uniform, with a vehicle, carrying items TO the porch) is delivering a package.
- PICKUP: The homeowner or expected recipient is retrieving a package they own.
- SUSPICIOUS: A person is approaching the porch with unclear intent, lingering, or behaving in a way inconsistent with delivery or normal pickup.
- THEFT: A person is taking a package that does not appear to belong to them, behaving evasively, or displaying clear theft indicators.

Respond in this exact format:
CLASSIFICATION: <one of NORMAL/DELIVERY/PICKUP/SUSPICIOUS/THEFT>
CONFIDENCE: <LOW/MEDIUM/HIGH>
REASONING: <one sentence explaining the visible evidence>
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
