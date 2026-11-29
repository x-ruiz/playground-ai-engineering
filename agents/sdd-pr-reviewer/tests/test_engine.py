"""Unit tests for core engine orchestration, zero-token missing-spec gate, and severity gating."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from sdd_pr_reviewer.engine import review_pull_request_context, run_local_review
from sdd_pr_reviewer.models import (
    STICKY_COMMENT_MARKER,
    EvaluatorPayload,
    ExitCode,
    FilteredDiff,
    Finding,
    PullRequestContext,
    ReviewRequest,
    Severity,
    SpecDiscoveryResult,
    SpecDocument,
    TokenUsage,
    Verdict,
)


class _CountingEvaluator:
    def __init__(self, payload: EvaluatorPayload) -> None:
        self.payload = payload
        self.call_count = 0

    def evaluate(
        self,
        *,
        specs: Sequence[SpecDocument],
        filtered_diff: FilteredDiff,
        rubrics: Mapping[str, str],
        precheck_findings: Sequence[Finding],
        model: str = "gemini-2.5-flash",
    ) -> tuple[EvaluatorPayload, TokenUsage]:
        self.call_count += 1
        return self.payload, TokenUsage(
            prompt_tokens=200,
            output_tokens=50,
            total_tokens=250,
            llm_calls=1,
        )


def test_tc002_missing_specs_dir_blocks_at_zero_llm_tokens(tmp_path: Path) -> None:
    """TC-002 (REQ-02): Missing specs/ returns Critical blocker, lists checked paths, 0 LLM calls, exit 1."""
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
    assert result.exit_code == ExitCode.BLOCKED
    assert result.verdict == Verdict.REQUEST_CHANGES
    assert result.checked_spec_paths == ["specs"]
    assert result.findings[0].severity == Severity.CRITICAL
    assert "specs" in result.sticky_comment
    assert STICKY_COMMENT_MARKER in result.sticky_comment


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
    assert result.exit_code == ExitCode.BLOCKED
    assert result.findings[0].severity == Severity.CRITICAL
    assert result.checked_spec_paths == ["specs"]


def test_tc008_critical_finding_cannot_be_overridden_by_override_high() -> None:
    """TC-008 (REQ-07): Critical + override-high exits 1 and states Critical cannot be overridden."""
    evaluator = _CountingEvaluator(
        EvaluatorPayload(
            verdict=Verdict.REQUEST_CHANGES,
            findings=[
                Finding(
                    severity=Severity.CRITICAL,
                    location="src/auth.py:L10",
                    spec_ref="Invariant #5",
                    issue="Prints GEMINI_API_KEY to stdout",
                    expected="Never print credentials",
                )
            ],
        )
    )
    result = review_pull_request_context(
        ReviewRequest(dry_run=True),
        pr_context=PullRequestContext(
            repo="x-ruiz/demo",
            pr_number=1,
            labels=["sdd-review", "override-high"],
            diff="diff --git a/src/auth.py b/src/auth.py\n+print(key)\n",
            changed_files=["src/auth.py", "README.md"],
            readme_content="# Demo\n## Changelog\n",
        ),
        spec_discovery=SpecDiscoveryResult(
            checked_paths=["specs"],
            spec_files=[SpecDocument(path="specs/01_demo.md", content="# Spec 01")],
        ),
        evaluator=evaluator,
    )

    assert evaluator.call_count == 1
    assert result.exit_code == ExitCode.BLOCKED
    assert result.verdict == Verdict.REQUEST_CHANGES
    assert result.critical_blocked_override is True
    assert result.override_high_applied is False
    assert "cannot be overridden" in result.sticky_comment


def test_tc009_high_finding_blocks_without_override_and_passes_with_override_high() -> None:
    """TC-009 (REQ-07): High exits 1 without override-high; exits 0 with override-high and logs it."""
    high_payload = EvaluatorPayload(
        verdict=Verdict.REQUEST_CHANGES,
        findings=[
            Finding(
                severity=Severity.HIGH,
                location="infra/iam.tf:L42",
                spec_ref="REQ-04",
                issue="Overly broad IAM role",
                expected="Scope to least-privilege role",
            )
        ],
    )
    specs = SpecDiscoveryResult(
        checked_paths=["specs"],
        spec_files=[SpecDocument(path="specs/01_demo.md", content="# Spec 01")],
    )
    base_pr = PullRequestContext(
        repo="x-ruiz/demo",
        pr_number=2,
        diff="diff --git a/infra/iam.tf b/infra/iam.tf\n+resource \"a\" \"b\" {}\n",
        changed_files=["infra/iam.tf", "README.md"],
        readme_content="# Demo\n## Changelog\n",
    )

    blocked = review_pull_request_context(
        ReviewRequest(dry_run=True),
        pr_context=base_pr.model_copy(update={"labels": ["sdd-review"]}),
        spec_discovery=specs,
        evaluator=_CountingEvaluator(high_payload),
    )
    assert blocked.exit_code == ExitCode.BLOCKED
    assert blocked.verdict == Verdict.REQUEST_CHANGES
    assert blocked.override_high_applied is False

    overridden = review_pull_request_context(
        ReviewRequest(dry_run=True),
        pr_context=base_pr.model_copy(update={"labels": ["sdd-review", "override-high"]}),
        spec_discovery=specs,
        evaluator=_CountingEvaluator(high_payload),
    )
    assert overridden.exit_code == ExitCode.PASS
    assert overridden.verdict == Verdict.APPROVE
    assert overridden.override_high_applied is True
    assert "override-high" in overridden.sticky_comment
    assert "Override Active" in overridden.sticky_comment


def test_tc010_minor_and_nit_findings_pass_and_post_summary() -> None:
    """TC-010 (REQ-07): Minor/Nit findings exit 0 and post non-blocking findings summary."""
    posted_bodies: list[str] = []

    def fake_post(body: str) -> tuple[int, str]:
        posted_bodies.append(body)
        return 77, "created"

    payload = EvaluatorPayload(
        verdict=Verdict.APPROVE,
        findings=[
            Finding(
                severity=Severity.MINOR,
                location="src/util.py:L5",
                spec_ref="REQ-01",
                issue="Could use clearer variable name",
                expected="Rename x to spec_path",
            ),
            Finding(
                severity=Severity.NIT,
                location="src/util.py:L9",
                spec_ref="REQ-01",
                issue="Redundant docstring punctuation",
                expected="Keep style consistent",
            ),
        ],
    )
    result = review_pull_request_context(
        ReviewRequest(dry_run=False),
        pr_context=PullRequestContext(
            repo="x-ruiz/demo",
            pr_number=3,
            labels=["sdd-review"],
            diff="diff --git a/src/util.py b/src/util.py\n+x = 1\n",
            changed_files=["src/util.py", "README.md"],
            readme_content="# Demo\n## Changelog\n",
        ),
        spec_discovery=SpecDiscoveryResult(
            checked_paths=["specs"],
            spec_files=[SpecDocument(path="specs/01_demo.md", content="# Spec 01")],
        ),
        evaluator=_CountingEvaluator(payload),
        post_comment_fn=fake_post,
    )

    assert result.exit_code == ExitCode.PASS
    assert result.verdict == Verdict.APPROVE
    assert result.comment_id == 77
    assert result.comment_action == "created"
    assert len(posted_bodies) == 1
    assert "**Minor**" in posted_bodies[0]
    assert "**Nit**" in posted_bodies[0]
