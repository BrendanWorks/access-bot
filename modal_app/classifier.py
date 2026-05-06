"""Maps Molmo2-ER reasoning output to bot actions."""

from dataclasses import dataclass
from enum import Enum
import re


class Classification(str, Enum):
    NORMAL = "NORMAL"
    DELIVERY = "DELIVERY"
    PICKUP = "PICKUP"
    SUSPICIOUS = "SUSPICIOUS"
    THEFT = "THEFT"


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


def parse_response(response: str) -> Decision:
    """Parse a Molmo2-ER threat-assessment response into a Decision."""
    cls_match = re.search(r"CLASSIFICATION:\s*(\w+)", response, re.IGNORECASE)
    conf_match = re.search(r"CONFIDENCE:\s*(\w+)", response, re.IGNORECASE)
    reason_match = re.search(r"REASONING:\s*(.+?)(?:\n|$)", response, re.IGNORECASE | re.DOTALL)

    classification = _coerce_enum(Classification, cls_match.group(1) if cls_match else "NORMAL")
    confidence = _coerce_enum(Confidence, conf_match.group(1) if conf_match else "LOW")
    reasoning = reason_match.group(1).strip() if reason_match else ""

    return Decision(
        classification=classification,
        confidence=confidence,
        reasoning=reasoning,
        actions=_actions_for(classification, confidence),
        raw_response=response,
    )


def _coerce_enum(enum_cls, value: str):
    try:
        return enum_cls[value.upper()]
    except KeyError:
        return list(enum_cls)[0]


def _actions_for(classification: Classification, confidence: Confidence) -> list[Action]:
    """Map classification + confidence to a set of actions to take.

    Bias toward fewer false alarms for low-confidence calls.
    """
    if classification in (Classification.NORMAL, Classification.DELIVERY, Classification.PICKUP):
        return [Action.OBSERVE]

    if classification == Classification.SUSPICIOUS:
        if confidence == Confidence.HIGH:
            return [Action.ALERT_OWNER, Action.LOG_EVIDENCE]
        return [Action.OBSERVE, Action.LOG_EVIDENCE]

    if classification == Classification.THEFT:
        if confidence == Confidence.HIGH:
            return [Action.ALERT_OWNER, Action.AUDIO_ALARM, Action.STROBE_LIGHTS, Action.LOG_EVIDENCE]
        if confidence == Confidence.MEDIUM:
            return [Action.ALERT_OWNER, Action.AUDIO_WARNING, Action.LOG_EVIDENCE]
        return [Action.ALERT_OWNER, Action.LOG_EVIDENCE]

    return [Action.IDLE]
