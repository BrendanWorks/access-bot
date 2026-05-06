"""Tests for the response parser and action mapping."""

from modal_app.classifier import (
    Action,
    Classification,
    Confidence,
    parse_response,
)


def test_parse_high_confidence_theft():
    response = """CLASSIFICATION: THEFT
CONFIDENCE: HIGH
REASONING: Person is grabbing a package while looking around evasively."""
    decision = parse_response(response)
    assert decision.classification == Classification.THEFT
    assert decision.confidence == Confidence.HIGH
    assert Action.AUDIO_ALARM in decision.actions
    assert Action.STROBE_LIGHTS in decision.actions
    assert Action.ALERT_OWNER in decision.actions


def test_parse_normal_no_alarm():
    response = """CLASSIFICATION: NORMAL
CONFIDENCE: HIGH
REASONING: Empty porch, no people visible."""
    decision = parse_response(response)
    assert decision.classification == Classification.NORMAL
    assert decision.actions == [Action.OBSERVE]


def test_parse_delivery_no_alarm():
    response = """CLASSIFICATION: DELIVERY
CONFIDENCE: HIGH
REASONING: Person in uniform placing a package on the porch."""
    decision = parse_response(response)
    assert decision.classification == Classification.DELIVERY
    assert decision.actions == [Action.OBSERVE]


def test_parse_low_confidence_suspicious():
    response = """CLASSIFICATION: SUSPICIOUS
CONFIDENCE: LOW
REASONING: Person walking near porch but not clearly interacting."""
    decision = parse_response(response)
    assert decision.classification == Classification.SUSPICIOUS
    assert Action.OBSERVE in decision.actions
    assert Action.AUDIO_ALARM not in decision.actions


def test_parse_malformed_falls_back_to_normal():
    response = "I cannot determine what is happening in this image."
    decision = parse_response(response)
    assert decision.classification == Classification.NORMAL
    assert decision.confidence == Confidence.LOW
