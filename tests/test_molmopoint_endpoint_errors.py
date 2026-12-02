"""A failed MolmoPoint call must not be reported as "no object found".

Covers call_molmopoint's classification, GraspExecutor.execute's reason, and
SCAN's stop-or-retry behavior. No network and no hardware: requests.post,
the camera and cv2 are faked.
"""

import sys
import types

import pytest
import requests

import bot.grasp_executor as ge

URL = "https://molmopoint.example.invalid"


class _Resp:
    def __init__(self, status, body=None):
        self.status_code = status
        self.ok = 200 <= status < 400
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError("not json")
        return self._body


def _post_returning(resp):
    def fake_post(*args, **kwargs):
        if isinstance(resp, Exception):
            raise resp
        return resp
    return fake_post


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setattr(ge, "MOLMOPOINT_ENDPOINT", URL)


@pytest.mark.parametrize(
    "resp, status, retryable",
    [
        (_Resp(404), 404, False),
        (_Resp(401), 401, False),
        (_Resp(503), 503, True),
        (requests.Timeout("slow"), None, True),
        (requests.ConnectionError("down"), None, True),
        (_Resp(200, None), 200, False),  # 200 with a body that is not JSON
    ],
)
def test_call_failures_are_endpoint_errors(monkeypatch, endpoint, resp, status, retryable):
    monkeypatch.setattr(ge.requests, "post", _post_returning(resp))
    ok, x, y, data, _, _ = ge.call_molmopoint("img", "keys")
    assert (ok, x, y) == (False, None, None)
    assert data["endpoint_error"] is True
    assert data["status_code"] == status
    assert data["retryable"] is retryable
    assert "molmopoint.example.invalid" in data["error"]


def test_missing_endpoint_is_endpoint_error(monkeypatch):
    monkeypatch.setattr(ge, "MOLMOPOINT_ENDPOINT", "")
    ok, _, _, data, _, _ = ge.call_molmopoint("img", "keys")
    assert ok is False
    assert data["endpoint_error"] is True
    assert data["retryable"] is False


def test_empty_points_is_not_found(monkeypatch, endpoint):
    monkeypatch.setattr(ge.requests, "post", _post_returning(_Resp(200, {"points": []})))
    ok, _, _, data, _, _ = ge.call_molmopoint("img", "keys")
    assert ok is False
    assert not data.get("endpoint_error")


def test_execute_reports_endpoint_error(monkeypatch, endpoint):
    monkeypatch.setattr(ge.requests, "post", _post_returning(_Resp(404)))
    state = {"steps": {"molmopoint": {}, "molmo2er": {}}}
    result = ge.GraspExecutor(inference_state=state).execute("img", "keys")
    assert result["reason"] == "endpoint_error"
    assert result["status_code"] == 404
    assert result["retryable"] is False
    assert "HTTP 404" in result["error"]
    assert "HTTP 404" in state["steps"]["molmopoint"]["error"]


def test_execute_reports_not_found(monkeypatch, endpoint):
    monkeypatch.setattr(ge.requests, "post", _post_returning(_Resp(200, {"points": []})))
    result = ge.GraspExecutor(inference_state=None).execute("img", "keys")
    assert result["reason"] == "object_not_found"


# --- SCAN behavior -----------------------------------------------------------

autonomy = pytest.importorskip("bot.autonomy")


class _Camera:
    def get_frames(self):
        return object(), None


def _scan_machine(monkeypatch, executor_result):
    fake_cv2 = types.SimpleNamespace(imencode=lambda ext, img: (True, types.SimpleNamespace(tobytes=lambda: b"jpg")))
    monkeypatch.setitem(sys.modules, "cv2", fake_cv2)
    calls = []

    def callback(image_b64, object_type, frame_w=1280, frame_h=720):
        calls.append(1)
        return executor_result

    sm = autonomy.AutonomyStateMachine(
        robot_controller=types.SimpleNamespace(position_x=0.0, position_y=0.0, heading=0.0),
        inference_client=None, depth_camera=_Camera(),
        object_type="keys", inference_callback=callback, verbose=False,
    )
    sm.state = autonomy.AutonomyState.SCAN
    return sm, calls


def test_scan_stops_on_config_endpoint_error(monkeypatch):
    sm, calls = _scan_machine(monkeypatch, {
        "reason": "endpoint_error", "error": "MolmoPoint endpoint error: HTTP 404",
        "retryable": False, "grasp_point": None, "decision": "NO_GO",
    })
    sm._step_scan(None)
    assert sm.state == autonomy.AutonomyState.ERROR
    assert len(calls) == 1


def test_scan_retries_transient_endpoint_error(monkeypatch):
    sm, calls = _scan_machine(monkeypatch, {
        "reason": "endpoint_error", "error": "MolmoPoint endpoint error: HTTP 503",
        "retryable": True, "grasp_point": None, "decision": "NO_GO",
    })
    sm._step_scan(None)
    assert sm.state == autonomy.AutonomyState.ERROR
    assert len(calls) == 3


def test_scan_retries_not_found(monkeypatch):
    sm, calls = _scan_machine(monkeypatch, {
        "reason": "object_not_found", "grasp_point": None, "decision": "NO_GO",
    })
    sm._step_scan(None)
    assert sm.state == autonomy.AutonomyState.ERROR
    assert len(calls) == 3
