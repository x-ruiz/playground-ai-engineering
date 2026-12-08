"""Unit tests for the single-shot Gemini Developer API evaluator (REQ-06, TC-007)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from sdd_pr_reviewer.evaluator import _SYSTEM_INSTRUCTION, GeminiSingleShotEvaluator
from sdd_pr_reviewer.models import (
    ConfigurationError,
    EvaluatorError,
    FilteredDiff,
    Severity,
    SpecDocument,
    Verdict,
)


class _FakeModels:
    def __init__(self, response: Any = None, exc: Exception | None = None) -> None:
        self._response = response
        self._exc = exc
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._exc is not None:
            raise self._exc
        return self._response


class _FakeClient:
    def __init__(self, models: _FakeModels) -> None:
        self.models = models


def test_tc007_single_shot_gemini_evaluation_parses_json_and_tracks_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """TC-007 (REQ-06): Issues exactly 1 google-genai call, parses JSON findings, reports tokens."""
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeKeyForUnitTest")

    response_json = (
        '{"verdict": "REQUEST_CHANGES", '
        '"coverage_gaps": [{"id": "TC-003", "status": "MISSING", "reason": "Missing empty spec test"}], '
        '"findings": [{"severity": "High", "location": "src/app.py:L12", "spec_ref": "REQ-02", '
        '"issue": "Missing fast-fail gate", "expected": "Exit 1 on 0 specs"}]}'
    )
    fake_response = SimpleNamespace(
        text=response_json,
        parsed=None,
        usage_metadata=SimpleNamespace(
            prompt_token_count=410,
            candidates_token_count=95,
            total_token_count=505,
        ),
    )
    fake_models = _FakeModels(response=fake_response)
    seen_keys: list[str] = []

    def factory(api_key: str) -> _FakeClient:
        seen_keys.append(api_key)
        return _FakeClient(fake_models)

    evaluator = GeminiSingleShotEvaluator(client_factory=factory)
    payload, usage = evaluator.evaluate(
        specs=[SpecDocument(path="specs/01_demo.md", content="# Spec 01")],
        filtered_diff=FilteredDiff(diff_text="diff --git a/src/app.py b/src/app.py\n+pass\n"),
        rubrics={"sdd-core": "# Core Rubric"},
        precheck_findings=[],
        model="gemini-3.8-flash",
    )

    assert seen_keys == ["AIzaFakeKeyForUnitTest"]
    assert len(fake_models.calls) == 1
    assert fake_models.calls[0]["model"] == "gemini-3.8-flash"
    assert payload.verdict == Verdict.REQUEST_CHANGES
    assert len(payload.findings) == 1
    assert payload.findings[0].severity == Severity.HIGH
    assert len(payload.coverage_gaps) == 1
    assert usage.llm_calls == 1
    assert usage.prompt_tokens == 410
    assert usage.output_tokens == 95
    assert usage.total_tokens == 505


def test_missing_gemini_api_key_raises_configuration_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    evaluator = GeminiSingleShotEvaluator()
    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY"):
        evaluator.evaluate(
            specs=[SpecDocument(path="specs/01_demo.md", content="# Spec")],
            filtered_diff=FilteredDiff(diff_text=""),
            rubrics={"sdd-core": "core"},
            precheck_findings=[],
        )


def test_malformed_json_raises_evaluator_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeKeySecret999")
    fake_models = _FakeModels(response=SimpleNamespace(text="not valid json {", parsed=None))
    evaluator = GeminiSingleShotEvaluator(client_factory=lambda _k: _FakeClient(fake_models))
    with pytest.raises(EvaluatorError, match="malformed structured JSON"):
        evaluator.evaluate(
            specs=[SpecDocument(path="specs/01_demo.md", content="# Spec")],
            filtered_diff=FilteredDiff(diff_text=""),
            rubrics={"sdd-core": "core"},
            precheck_findings=[],
        )


def test_api_error_redacts_gemini_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "AIzaSuperSecretLeakedKey"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    fake_models = _FakeModels(exc=RuntimeError(f"upstream rejected key {secret}"))
    evaluator = GeminiSingleShotEvaluator(client_factory=lambda _k: _FakeClient(fake_models))
    with pytest.raises(EvaluatorError) as exc_info:
        evaluator.evaluate(
            specs=[SpecDocument(path="specs/01_demo.md", content="# Spec")],
            filtered_diff=FilteredDiff(diff_text=""),
            rubrics={"sdd-core": "core"},
            precheck_findings=[],
        )
    assert secret not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_tc002_system_instruction_asks_for_short_grounded_rationale() -> None:
    """TC-002 (REQ-02): The evaluator is told to return a short rationale naming specs and IDs."""
    assert "rationale" in _SYSTEM_INSTRUCTION
    assert "REQ-*/TC-*" in _SYSTEM_INSTRUCTION
    assert "exceptions-only" in _SYSTEM_INSTRUCTION
