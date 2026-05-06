"""HTTP client for the Modal inference endpoint."""

from __future__ import annotations

import base64
from dataclasses import dataclass

import requests

from .config import CONFIG


@dataclass
class InferenceResult:
    classification: str
    confidence: str
    reasoning: str
    actions: list[str]
    latency_ms: float
    raw_response: str


class ModalClient:
    def __init__(self, endpoint_url: str | None = None, timeout: float = 30.0):
        self.endpoint_url = endpoint_url or CONFIG.modal_endpoint_url
        self.timeout = timeout
        if not self.endpoint_url:
            raise RuntimeError("PORCH_ENDPOINT_URL not set; cannot reach Modal endpoint.")

    def reason(self, jpeg_bytes: bytes) -> InferenceResult:
        image_b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        resp = requests.post(
            self.endpoint_url,
            json={"image_b64": image_b64},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise RuntimeError(f"Inference error: {data['error']}")

        return InferenceResult(
            classification=data["classification"],
            confidence=data["confidence"],
            reasoning=data["reasoning"],
            actions=data["actions"],
            latency_ms=data["latency_ms"],
            raw_response=data["raw_response"],
        )
