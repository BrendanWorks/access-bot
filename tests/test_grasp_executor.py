"""Tests for the Molmo2-ER answer parsing and decision tree in bot/grasp_executor.py.

No network: call_molmopoint, post_vqa_question and poll_vqa_job are replaced
with fakes, so these run on the Mac without Modal.
"""

import pytest

import bot.grasp_executor as ge


@pytest.mark.parametrize(
    "text, value, rationale",
    [
        ("No. The floor is clear.", "no", "The floor is clear."),
        ("Stable, it is lying flat.", "stable", "it is lying flat."),
        ("Very Low because it is mostly hidden.", "very low", "because it is mostly hidden."),
        ("Very high. Clear view.", "very high", "Clear view."),
        ("Very", "very", ""),
        ("Very clear scene.", "very", "clear scene."),
        ("", "", ""),
    ],
)
def test_extract_vqa_response(text, value, rationale):
    assert ge.extract_vqa_response(text) == (value, rationale)


def _run(monkeypatch, answers):
    """Run GraspExecutor.execute with fake endpoints.

    answers maps VQA question index -> reasoning text, or None for a failed call.
    """
    monkeypatch.setattr(
        ge, "call_molmopoint",
        lambda image_b64, object_type, w=1280, h=720: (True, 640.0, 600.0, {}, 1280, 720),
    )
    questions = {q["index"]: q["prompt_template"] for q in ge.get_vqa_questions()}
    pending = {}

    def fake_post(image_b64, prompt, object_type):
        index = next(
            i for i, tmpl in questions.items()
            if tmpl.replace("[OBJECT]", object_type).replace("[X]", "640").replace("[Y]", "600") == prompt
        )
        if answers.get(index) is None:
            return {"error": "401", "status": "error"}
        job_id = f"job{index}"
        pending[job_id] = answers[index]
        return {"status": "queued", "job_id": job_id}

    monkeypatch.setattr(ge, "post_vqa_question", fake_post)
    monkeypatch.setattr(
        ge, "poll_vqa_job",
        lambda job_id, max_wait=300: {"status": "complete", "result": {"reasoning": pending[job_id]}},
    )
    return ge.GraspExecutor().execute("aGVsbG8=", "bottle")


ALL_CLEAR = {
    1: "Low. Simple floor.",
    2: "Stable. Lying flat.",
    3: "No. Nothing in the way.",
    5: "High. Clear view.",
    6: "Go. Looks easy.",
}


def test_all_clear_is_go(monkeypatch):
    result = _run(monkeypatch, ALL_CLEAR)
    assert (result["decision"], result["reason"]) == ("GO", "all_checks_passed")


def test_very_low_confidence_is_no_go(monkeypatch):
    result = _run(monkeypatch, {**ALL_CLEAR, 5: "Very Low. Mostly hidden."})
    assert (result["decision"], result["reason"]) == ("NO_GO", "low_confidence")


def test_obstacle_is_no_go(monkeypatch):
    result = _run(monkeypatch, {**ALL_CLEAR, 3: "Yes. A shoe is in the way."})
    assert (result["decision"], result["reason"]) == ("NO_GO", "path_blocked")


def test_molmo2er_unreachable_is_no_go(monkeypatch):
    result = _run(monkeypatch, {1: None, 2: None, 3: None, 5: None, 6: None})
    assert (result["decision"], result["reason"]) == ("NO_GO", "molmo2er_unavailable")


def test_partial_answers_still_use_the_tree(monkeypatch):
    result = _run(monkeypatch, {**ALL_CLEAR, 1: None, 2: None})
    assert (result["decision"], result["reason"]) == ("GO", "all_checks_passed")
