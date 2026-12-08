"""Unit tests for engine orchestration: zero-token spec gate, advisory verdict, inline review, incremental re-review."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from sdd_pr_reviewer.engine import review_pull_request_context, run_local_review
from sdd_pr_reviewer.models import (
    REVIEW_STATE_MARKER_PREFIX,
    EvaluatorPayload,
    ExitCode,
    FilteredDiff,
    Finding,
    PullRequestContext,
    ReviewEvent,
    ReviewRequest,
    Severity,
    SpecDiscoveryResult,
    SpecDocument,
    TokenUsage,
    Verdict,
)
from sdd_pr_reviewer.review import ReviewAttempt, decode_state_marker


class _CountingEvaluator:
    def __init__(self, payload: EvaluatorPayload) -> None:
        self.payload = payload
        self.call_count = 0
        self.last_diff: FilteredDiff | None = None
        self.last_prior: list[Finding] = []
        self.last_incremental: bool | None = None

    def evaluate(
        self,
        *,
        specs: Sequence[SpecDocument],
        filtered_diff: FilteredDiff,
        rubrics: Mapping[str, str],
        precheck_findings: Sequence[Finding],
        model: str = "gemini-3.8-flash",
        prior_findings: Sequence[Finding] = (),
        incremental: bool = False,
    ) -> tuple[EvaluatorPayload, TokenUsage]:
        self.call_count += 1
        self.last_diff = filtered_diff
        self.last_prior = list(prior_findings)
        self.last_incremental = incremental
        return self.payload, TokenUsage(
            prompt_tokens=200,
            output_tokens=50,
            total_tokens=250,
            llm_calls=1,
        )


class _RecordingSubmit:
    def __init__(self) -> None:
        self.attempts: list[ReviewAttempt] = []

    def __call__(self, attempts: list[ReviewAttempt]) -> tuple[int, ReviewEvent]:
        self.attempts = attempts
        return 77, attempts[0].event


_SPECS = SpecDiscoveryResult(
    checked_paths=["specs"],
    spec_files=[SpecDocument(path="specs/01_demo.md", content="# Spec 01")],
)
_APP_DIFF = (
    "diff --git a/src/app.py b/src/app.py\n"
    "--- a/src/app.py\n"
    "+++ b/src/app.py\n"
    "@@ -0,0 +1,3 @@\n"
    "+a = 1\n"
    "+b = 2\n"
    "+c = 3\n"
)


def _finding(severity: Severity, location: str, issue: str = "issue") -> Finding:
    return Finding(severity=severity, location=location, spec_ref="REQ-01", issue=issue, expected="fix")


def _pr(diff: str = _APP_DIFF, files: Sequence[str] = ("src/app.py", "README.md")) -> PullRequestContext:
    return PullRequestContext(
        repo="x-ruiz/demo",
        pr_number=3,
        head_sha="c0ffee1234567",
        diff=diff,
        changed_files=list(files),
        readme_content="# Demo\n## Changelog\n",
    )


def test_tc002_missing_specs_dir_blocks_at_zero_llm_tokens(tmp_path: Path) -> None:
    """TC-002 (REQ-02): Missing specs/ -> Critical finding, REQUEST_CHANGES, 0 LLM calls, exit 0."""
    evaluator = _CountingEvaluator(EvaluatorPayload(verdict=Verdict.APPROVE))
    request = ReviewRequest(spec_dirs=("specs",), dry_run=True)

    result = run_local_review(
        request,
        repo_root=tmp_path,
        diff="diff --git a/app.py b/app.py\n+x = 1\n",
        evaluator=evaluator,
    )

    assert evaluator.call_count == 0
    assert result.token_usage.llm_calls == 0
    assert result.exit_code == ExitCode.PASS
    assert result.verdict == Verdict.REQUEST_CHANGES
    assert result.checked_spec_paths == ["specs"]
    assert result.findings[0].severity == Severity.CRITICAL
    assert "specs" in result.review_body
    assert REVIEW_STATE_MARKER_PREFIX in result.review_body
    assert "### Rationale" not in result.review_body  # TC-004 (REQ-03): zero-token reviews have none


def test_tc003_empty_or_non_matching_specs_dir_blocks_at_zero_llm_tokens(tmp_path: Path) -> None:
    """TC-003 (REQ-02): Empty specs/ or non-matching filenames treated identically to missing specs."""
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    (specs_dir / "README.md").write_text("# Not a numbered spec\n", encoding="utf-8")
    (specs_dir / "architecture.md").write_text("# Also not NN_*.md\n", encoding="utf-8")

    evaluator = _CountingEvaluator(EvaluatorPayload(verdict=Verdict.APPROVE))
    request = ReviewRequest(spec_dirs=("specs",), dry_run=True)

    result = run_local_review(
        request,
        repo_root=tmp_path,
        diff="diff --git a/app.py b/app.py\n+x = 1\n",
        evaluator=evaluator,
    )

    assert evaluator.call_count == 0
    assert result.token_usage.llm_calls == 0
    assert result.exit_code == ExitCode.PASS
    assert result.verdict == Verdict.REQUEST_CHANGES
    assert result.findings[0].severity == Severity.CRITICAL
    assert result.checked_spec_paths == ["specs"]


@pytest.mark.parametrize("severity", [Severity.CRITICAL, Severity.HIGH])
def test_tc008_critical_or_high_requests_changes_but_exits_zero(severity: Severity) -> None:
    """TC-008 (REQ-07): Critical/High findings -> REQUEST_CHANGES verdict; CLI exit stays 0 (advisory)."""
    submit = _RecordingSubmit()
    result = review_pull_request_context(
        ReviewRequest(),
        pr_context=_pr(),
        spec_discovery=_SPECS,
        evaluator=_CountingEvaluator(
            EvaluatorPayload(verdict=Verdict.REQUEST_CHANGES, findings=[_finding(severity, "src/app.py:L2")])
        ),
        submit_fn=submit,
    )

    assert result.verdict == Verdict.REQUEST_CHANGES
    assert result.exit_code == ExitCode.PASS
    assert result.review_event == ReviewEvent.REQUEST_CHANGES
    assert submit.attempts[0].event == ReviewEvent.REQUEST_CHANGES


def test_tc009_on_diff_findings_go_inline_and_off_diff_findings_go_in_body() -> None:
    """TC-009 (REQ-08): Finding on a changed line becomes an inline comment; others stay in the body."""
    submit = _RecordingSubmit()
    payload = EvaluatorPayload(
        verdict=Verdict.APPROVE,
        findings=[
            _finding(Severity.MINOR, "src/app.py:L2", "inline me"),
            _finding(Severity.MINOR, "src/other.py:L99", "body me"),
        ],
    )
    result = review_pull_request_context(
        ReviewRequest(),
        pr_context=_pr(),
        spec_discovery=_SPECS,
        evaluator=_CountingEvaluator(payload),
        submit_fn=submit,
    )

    first = submit.attempts[0]
    assert [(c.path, c.line) for c in first.comments] == [("src/app.py", 2)]
    assert "inline me" in first.comments[0].body
    assert "body me" in first.body
    assert "inline me" not in first.body
    assert "1 finding(s) posted as inline comments" in first.body
    assert [(c.path, c.line) for c in result.inline_comments] == [("src/app.py", 2)]
    # Fallback attempts carry every finding in the body
    assert "inline me" in submit.attempts[1].body
    assert submit.attempts[1].comments == ()


def test_tc010_minor_and_nit_findings_approve_and_summarize() -> None:
    """TC-010 (REQ-07): Minor/Nit findings only -> APPROVE review with findings summarized; exit 0."""
    submit = _RecordingSubmit()
    payload = EvaluatorPayload(
        verdict=Verdict.APPROVE,
        findings=[
            _finding(Severity.MINOR, "src/util.py:L5", "Could use clearer variable name"),
            _finding(Severity.NIT, "src/util.py:L9", "Redundant docstring punctuation"),
        ],
    )
    result = review_pull_request_context(
        ReviewRequest(),
        pr_context=_pr(),
        spec_discovery=_SPECS,
        evaluator=_CountingEvaluator(payload),
        submit_fn=submit,
    )

    assert result.exit_code == ExitCode.PASS
    assert result.verdict == Verdict.APPROVE
    assert result.review_id == 77
    assert result.review_event == ReviewEvent.APPROVE
    body = submit.attempts[0].body
    assert "**Minor**" in body
    assert "**Nit**" in body
    assert "Reviewed `c0ffee1` (full PR diff)" in body


def test_tc013_incremental_review_sends_delta_and_carries_forward_untouched_findings() -> None:
    """TC-013 (REQ-11): Only the delta is evaluated; earlier findings in untouched files carry forward."""
    touched = _finding(Severity.HIGH, "src/app.py:L1", "old issue in touched file")
    untouched = _finding(Severity.HIGH, "src/legacy.py:L3", "old issue in untouched file")
    evaluator = _CountingEvaluator(EvaluatorPayload(verdict=Verdict.APPROVE))
    submit = _RecordingSubmit()

    result = review_pull_request_context(
        ReviewRequest(),
        pr_context=_pr(files=("src/app.py", "src/legacy.py", "README.md")),
        spec_discovery=_SPECS,
        evaluator=evaluator,
        submit_fn=submit,
        incremental_base_sha="abc1234999",
        delta_diff=_APP_DIFF,
        prior_findings=[touched, untouched],
    )

    assert evaluator.call_count == 1
    assert evaluator.last_incremental is True
    assert evaluator.last_diff is not None
    assert evaluator.last_diff.changed_files == ["src/app.py"]
    assert evaluator.last_prior == [touched]
    assert result.carried_forward == [untouched]
    assert result.incremental_base_sha == "abc1234999"
    assert result.verdict == Verdict.REQUEST_CHANGES
    body = submit.attempts[0].body
    assert "incremental since `abc1234`" in body
    assert "Still Open From Earlier Reviews" in body
    state = decode_state_marker(body)
    assert state is not None
    assert state.sha == "c0ffee1234567"
    assert state.llm_findings == [untouched]


def test_incremental_review_with_empty_delta_skips_llm_and_carries_everything() -> None:
    prior = [_finding(Severity.MINOR, "src/app.py:L1")]
    evaluator = _CountingEvaluator(EvaluatorPayload(verdict=Verdict.APPROVE))

    result = review_pull_request_context(
        ReviewRequest(dry_run=True),
        pr_context=_pr(),
        spec_discovery=_SPECS,
        evaluator=evaluator,
        incremental_base_sha="abc1234999",
        delta_diff="",
        prior_findings=prior,
    )

    assert evaluator.call_count == 0
    assert result.token_usage.llm_calls == 0
    assert result.carried_forward == prior
    assert result.review_id is None


def test_tc001_tc003_rationale_reaches_result_and_precedes_findings() -> None:
    """TC-001/TC-003 (REQ-01, REQ-03): The rationale lands in the result and the body before Findings."""
    submit = _RecordingSubmit()
    payload = EvaluatorPayload(verdict=Verdict.APPROVE, rationale="Compared the diff to REQ-01 and TC-001; both hold.")

    result = review_pull_request_context(
        ReviewRequest(),
        pr_context=_pr(),
        spec_discovery=_SPECS,
        evaluator=_CountingEvaluator(payload),
        submit_fn=submit,
    )

    body = submit.attempts[0].body
    assert result.rationale == "Compared the diff to REQ-01 and TC-001; both hold."
    assert "### Rationale" in body
    assert body.index("### Rationale") < body.index("### Findings")


def test_tc005_blank_rationale_omits_section_and_still_posts() -> None:
    """TC-005 (REQ-04): A blank rationale hides the section; the review is still submitted."""
    submit = _RecordingSubmit()
    result = review_pull_request_context(
        ReviewRequest(),
        pr_context=_pr(),
        spec_discovery=_SPECS,
        evaluator=_CountingEvaluator(EvaluatorPayload(verdict=Verdict.APPROVE, rationale="   ")),
        submit_fn=submit,
    )

    assert result.review_id == 77
    assert "### Rationale" not in submit.attempts[0].body
