"""Unit tests for domain models, validators, and secret redaction."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from sdd_pr_reviewer.models import (
    CoverageGap,
    CoverageStatus,
    ExitCode,
    Finding,
    ReviewRequest,
    ReviewResult,
    Severity,
    Verdict,
    normalize_rationale,
    redact_secrets,
)


def test_review_request_defaults_and_normalization() -> None:
    req = ReviewRequest(repo="x-ruiz/demo-repo", pr_number=42, spec_dirs=("/specs/", "sub/specs/"))
    assert req.repo == "x-ruiz/demo-repo"
    assert req.pr_number == 42
    assert req.spec_dirs == ("specs", "sub/specs")
    assert req.profiles == "auto"
    assert req.model == "gemini-3.8-flash"
    assert req.max_diff_chars == 60_000
    assert req.dry_run is False


@pytest.mark.parametrize(
    "kwargs",
    [
        {"repo": "invalid-slug"},
        {"pr_number": 0},
        {"pr_number": -3},
        {"spec_dirs": ()},
        {"spec_dirs": ("   ",)},
        {"model": "   "},
        {"max_diff_chars": 0},
    ],
)
def test_review_request_rejects_invalid_inputs(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ReviewRequest(**kwargs)  # type: ignore[arg-type]


def test_review_result_contract_json_matches_spec_schema() -> None:
    result = ReviewResult(
        verdict=Verdict.REQUEST_CHANGES,
        exit_code=ExitCode.PASS,
        checked_spec_paths=["specs/01_example.md"],
        profiles_applied=["sdd-core", "terraform-terragrunt"],
        coverage_gaps=[
            CoverageGap(
                id="TC-003",
                status=CoverageStatus.MISSING,
                reason="No negative test for invalid label",
            )
        ],
        findings=[
            Finding(
                severity=Severity.HIGH,
                location="infra/iam.tf:L42",
                spec_ref="REQ-04",
                issue="Wildcard IAM role",
                expected="Scope to least-privilege role",
            )
        ],
    )
    payload = result.to_contract_json()
    assert payload == {
        "verdict": "REQUEST_CHANGES",
        "checked_spec_paths": ["specs/01_example.md"],
        "profiles_applied": ["sdd-core", "terraform-terragrunt"],
        "coverage_gaps": [
            {
                "id": "TC-003",
                "status": "MISSING",
                "reason": "No negative test for invalid label",
            }
        ],
        "findings": [
            {
                "severity": "High",
                "location": "infra/iam.tf:L42",
                "spec_ref": "REQ-04",
                "issue": "Wildcard IAM role",
                "expected": "Scope to least-privilege role",
            }
        ],
    }


def test_redact_secrets_scrubs_env_and_extra_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySecretKey12345")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secretToken98765")
    raw = "Failed calling API with AIzaSySecretKey12345 and ghp_secretToken98765 and extra-secret"
    scrubbed = redact_secrets(raw, extra_secrets=("extra-secret",))
    assert "AIzaSySecretKey12345" not in scrubbed
    assert "ghp_secretToken98765" not in scrubbed
    assert "extra-secret" not in scrubbed
    assert scrubbed.count("[REDACTED]") == 3


def test_tc006_rationale_is_truncated_and_headings_are_stripped() -> None:
    """TC-006 (REQ-04): Over-long text is cut at the limit; heading markers never reach the body."""
    text = "## Findings\n" + "word " * 300

    result = normalize_rationale(text)

    assert 590 <= len(result) <= 600
    assert result.endswith("…")
    assert "#" not in result
    assert normalize_rationale("   ") == ""
