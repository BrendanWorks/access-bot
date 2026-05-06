"""Prompt templates for porch security scenarios.

Designed for Molmo2-ER's embodied/spatial reasoning. We ask structured questions
about the scene and parse the response into a threat classification.
"""

SCENE_DESCRIPTION_PROMPT = """You are observing a residential porch. Describe what you see in this image:
1. Are there any people visible? If so, what are they doing and where are they?
2. Are there any packages, deliveries, or objects of interest on the porch?
3. What is each person carrying, if anything?
4. What is the apparent intent of the activity (delivery, pickup, theft, normal passage)?

Be specific about positions, movements, and observable behaviors. Do not speculate beyond what is visible."""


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


VISUAL_TRACE_PROMPT = """Based on this porch scene, plot the path you would recommend the security bot follow to investigate, ending at a vantage point with a clear view of the suspect activity. Output the path as a series of (x, y) image coordinates."""
