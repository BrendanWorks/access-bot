"""Parse Molmo2-ER's structured response into a classification + action plan.

The current prompt asks the model to return JSON with fields:
  - description (what it sees)
  - classification (NORMAL / DELIVERY / PICKUP / SUSPICIOUS)
  - confidence (0.0–1.0 float)
  - reasoning (why it picked that class)

The model intentionally cannot output THEFT — the prompt teaches it that
theft-like behavior should map to SUSPICIOUS. THEFT/THEFT_EXTERNAL stay as
ground-truth labels (humans know the actual outcome); the matching layer
treats SUSPICIOUS predictions as a hit on those.

We try JSON first and fall back to regex on the older CLASSIFICATION/CONFIDENCE/
REASONING text format, since old cached responses may still be in that shape.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import json
import re


class Classification(str, Enum):
    NORMAL = "NORMAL"
    DELIVERY = "DELIVERY"
    PICKUP = "PICKUP"
    SUSPICIOUS = "SUSPICIOUS"
    THEFT = "THEFT"  # Kept for backward compatibility with older cached results


class Confidence(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class Action(str, Enum):
    IDLE = "idle"
    OBSERVE = "observe"
    ALERT_OWNER = "alert_owner"
    AUDIO_WARNING = "audio_warning"
    AUDIO_ALARM = "audio_alarm"
    STROBE_LIGHTS = "strobe_lights"
    LOG_EVIDENCE = "log_evidence"


@dataclass
class Decision:
    classification: Classification
    confidence: Confidence
    reasoning: str
    actions: list[Action]
    raw_response: str
    description: str = ""
    confidence_score: float = 0.0  # raw float 0.0–1.0


@dataclass
class DroppedObjectDetection:
    object_type: str  # prescription_bottle|keys|phone|pen|glasses|wallet|other
    object_description: str
    location: str
    surface_type: str  # tile|carpet|hardwood|concrete|other
    obstacles: str
    grasp_point: str
    confidence: float  # 0.0–1.0
    reasoning: str
    raw_response: str


def parse_response(response: str) -> Decision:
    """Parse a model response into a Decision. Tries JSON first, falls back to regex."""
    parsed = _try_parse_json(response) or _try_parse_text(response)
    if parsed is None:
        parsed = {"classification": "NORMAL", "confidence": "LOW", "reasoning": "", "description": "", "confidence_score": 0.0}

    classification = _coerce_enum(Classification, parsed["classification"])
    confidence = _coerce_enum(Confidence, parsed["confidence"])
    return Decision(
        classification=classification,
        confidence=confidence,
        confidence_score=parsed.get("confidence_score", 0.0),
        reasoning=parsed.get("reasoning", ""),
        description=parsed.get("description", ""),
        actions=_actions_for(classification, confidence),
        raw_response=response,
    )


def _try_parse_json(response: str) -> dict | None:
    """Look for a JSON object in the response and parse it."""
    # Greedy match a {...} block; tolerate code fences or surrounding text
    match = re.search(r"\{.*\}", response, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    classification = str(data.get("classification", "NORMAL")).upper().strip()
    raw_conf = data.get("confidence", 0.0)
    confidence_str, confidence_score = _normalize_confidence(raw_conf)

    return {
        "classification": classification,
        "confidence": confidence_str,
        "confidence_score": confidence_score,
        "reasoning": str(data.get("reasoning", "")).strip(),
        "description": str(data.get("description", "")).strip(),
    }


def _try_parse_text(response: str) -> dict | None:
    """Parse the older `CLASSIFICATION: X / CONFIDENCE: Y / REASONING: Z` format."""
    cls_match = re.search(r"CLASSIFICATION:\s*(\w+)", response, re.IGNORECASE)
    conf_match = re.search(r"CONFIDENCE:\s*(\w+)", response, re.IGNORECASE)
    reason_match = re.search(r"REASONING:\s*(.+?)(?:\n|$)", response, re.IGNORECASE | re.DOTALL)
    if not cls_match:
        return None
    confidence_str = (conf_match.group(1).upper() if conf_match else "LOW")
    return {
        "classification": cls_match.group(1).upper(),
        "confidence": confidence_str,
        "confidence_score": _categorical_to_score(confidence_str),
        "reasoning": (reason_match.group(1).strip() if reason_match else ""),
        "description": "",
    }


def _normalize_confidence(value) -> tuple[str, float]:
    """Accept either a 0–1 float or a HIGH/MEDIUM/LOW string and return both forms."""
    if isinstance(value, (int, float)):
        score = max(0.0, min(1.0, float(value)))
        if score >= 0.8:
            return ("HIGH", score)
        if score >= 0.5:
            return ("MEDIUM", score)
        return ("LOW", score)
    text = str(value).upper().strip()
    return (text, _categorical_to_score(text))


def _categorical_to_score(text: str) -> float:
    return {"HIGH": 0.9, "MEDIUM": 0.65, "LOW": 0.3}.get(text, 0.3)


def _coerce_enum(enum_cls, value: str):
    try:
        return enum_cls[str(value).upper()]
    except KeyError:
        return list(enum_cls)[0]


def _actions_for(classification: Classification, confidence: Confidence) -> list[Action]:
    """Map classification + confidence to actions.

    Note: THEFT is no longer emitted by the model under the current prompt; SUSPICIOUS
    is now the high-end alert category. Bumped SUSPICIOUS+HIGH to trigger alarm + strobe
    to compensate.
    """
    if classification in (Classification.NORMAL, Classification.DELIVERY, Classification.PICKUP):
        return [Action.OBSERVE]

    if classification == Classification.SUSPICIOUS:
        if confidence == Confidence.HIGH:
            return [Action.ALERT_OWNER, Action.AUDIO_ALARM, Action.STROBE_LIGHTS, Action.LOG_EVIDENCE]
        if confidence == Confidence.MEDIUM:
            return [Action.ALERT_OWNER, Action.AUDIO_WARNING, Action.LOG_EVIDENCE]
        return [Action.OBSERVE, Action.LOG_EVIDENCE]

    if classification == Classification.THEFT:
        # Legacy: should not occur under the current prompt, but handle gracefully.
        if confidence == Confidence.HIGH:
            return [Action.ALERT_OWNER, Action.AUDIO_ALARM, Action.STROBE_LIGHTS, Action.LOG_EVIDENCE]
        return [Action.ALERT_OWNER, Action.AUDIO_WARNING, Action.LOG_EVIDENCE]

    return [Action.IDLE]


def parse_dropped_object_response(response: str) -> DroppedObjectDetection:
    """Parse a dropped object detection response into structured data."""
    # Extract raw JSON without the normalization used for porch security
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
