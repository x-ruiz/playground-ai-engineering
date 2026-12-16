"""Core domain models, exit codes, constants, and error hierarchy for SDD PR Reviewer."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from enum import IntEnum, StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

CORE_PROFILE = "sdd-core"
SUPPORTED_STACK_PROFILES: tuple[str, ...] = ("terraform-terragrunt", "java", "python")
DEFAULT_SPEC_DIRS: tuple[str, ...] = ("specs",)
DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_MAX_DIFF_CHARS = 60_000
SDD_REVIEW_LABEL = "sdd-review"
REVIEW_STATE_MARKER_PREFIX = "<!-- sdd-pr-reviewer:review state="
DEFAULT_REVIEWER_LOGIN = "github-actions[bot]"

_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class ExitCode(IntEnum):
    """CLI exit codes defined in Spec 01 §4.3."""

    PASS = 0
    OPERATIONAL_ERROR = 2


class Severity(StrEnum):
    """Finding severity tiers in descending order of merge impact."""

    CRITICAL = "Critical"
    HIGH = "High"
    MINOR = "Minor"
    NIT = "Nit"


class Verdict(StrEnum):
    """Overall PR review verdict (advisory; maps to the GitHub review event)."""

    APPROVE = "APPROVE"
    REQUEST_CHANGES = "REQUEST_CHANGES"


class ReviewEvent(StrEnum):
    """GitHub pull request review event actually submitted."""

    APPROVE = "APPROVE"
    REQUEST_CHANGES = "REQUEST_CHANGES"
    COMMENT = "COMMENT"


class CoverageStatus(StrEnum):
    """Traceability gap status for a REQ-* or TC-* identifier."""

    PASS = "PASS"
    PARTIAL = "PARTIAL"
    MISSING = "MISSING"
    FAIL = "FAIL"


class SddReviewerError(Exception):
    """Base exception for all sdd-pr-reviewer errors."""


class OperationalError(SddReviewerError):
    """Operational or configuration error mapped to CLI ExitCode.OPERATIONAL_ERROR (2)."""


class ConfigurationError(OperationalError):
    """Raised when required environment variables or inputs are missing or invalid."""


class EvaluatorError(OperationalError):
    """Raised when Gemini evaluation fails or returns malformed structured output."""


class GitHubApiError(OperationalError):
    """Raised when GitHub REST API interactions fail."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Scrub known credential values from error messages and diagnostics."""
    redacted = text
    candidates: list[str] = []
    for env_name in ("GEMINI_API_KEY", "GITHUB_TOKEN", "SDD_REVIEWER_APP_PRIVATE_KEY"):
        value = os.environ.get(env_name, "")
        if value:
            candidates.append(value)
    for secret in extra_secrets:
        if secret:
            candidates.append(secret)
    for secret in sorted(set(candidates), key=len, reverse=True):
        redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


class ReviewRequest(BaseModel):
    """Validated input contract for the core review engine and CLI."""

    model_config = ConfigDict(frozen=True)

    repo: str | None = None
    pr_number: int | None = None
    spec_dirs: tuple[str, ...] = DEFAULT_SPEC_DIRS
    profiles: str = "auto"
    model: str = DEFAULT_MODEL
    max_diff_chars: int = DEFAULT_MAX_DIFF_CHARS
    dry_run: bool = False
    force: bool = False

    @field_validator("repo")
    @classmethod
    def _validate_repo(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not _REPO_SLUG_RE.match(cleaned):
            raise ValueError(f"Invalid repository slug '{value}': expected 'owner/name'.")
        return cleaned

    @field_validator("pr_number")
    @classmethod
    def _validate_pr_number(cls, value: int | None) -> int | None:
        if value is not None and value <= 0:
            raise ValueError(f"PR number must be positive, got {value}.")
        return value

    @field_validator("spec_dirs")
    @classmethod
    def _validate_spec_dirs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(d.strip().strip("/") for d in value if d and d.strip())
        if not cleaned:
            raise ValueError("spec_dirs must contain at least one non-empty path.")
        return cleaned

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("model must be a non-empty Gemini model ID.")
        return cleaned

    @field_validator("max_diff_chars")
    @classmethod
    def _validate_max_diff_chars(cls, value: int) -> int:
        if value <= 0:
            raise ValueError(f"max_diff_chars must be positive, got {value}.")
        return value


class SpecDocument(BaseModel):
    """A discovered SDD specification file."""

    model_config = ConfigDict(frozen=True)

    path: str
    content: str


class SpecDiscoveryResult(BaseModel):
    """Output of shallow spec discovery."""

    model_config = ConfigDict(frozen=True)

    checked_paths: list[str] = Field(default_factory=list)
    spec_files: list[SpecDocument] = Field(default_factory=list)

    @property
    def has_specs(self) -> bool:
        return len(self.spec_files) > 0


class FilteredDiff(BaseModel):
    """Deterministically filtered and bounded unified diff."""

    model_config = ConfigDict(frozen=True)

    diff_text: str
    changed_files: list[str] = Field(default_factory=list)
    excluded_files: list[str] = Field(default_factory=list)
    truncated: bool = False
    original_chars: int = 0
    final_chars: int = 0


class CoverageGap(BaseModel):
    """Missing, partial, or failing REQ-* / TC-* coverage entry."""

    model_config = ConfigDict(frozen=True)

    id: str
    status: CoverageStatus
    reason: str


class Finding(BaseModel):
    """Single actionable review finding mapped to a spec reference."""

    model_config = ConfigDict(frozen=True)

    severity: Severity
    location: str
    spec_ref: str
    issue: str
    expected: str


RATIONALE_MAX_CHARS = 600


def normalize_rationale(text: str) -> str:
    """Flatten a model rationale to one short paragraph (Spec 04 §5): no headings, bounded length."""
    lines = (line.strip().lstrip("#").strip() for line in text.splitlines())
    flat = " ".join(" ".join(line for line in lines if line).split())
    if len(flat) <= RATIONALE_MAX_CHARS:
        return flat
    return flat[: RATIONALE_MAX_CHARS - 1].rstrip() + "…"


class EvaluatorPayload(BaseModel):
    """Structured JSON schema returned by the single-shot Gemini evaluator."""

    model_config = ConfigDict(frozen=True)

    verdict: Verdict
    coverage_gaps: list[CoverageGap] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    rationale: str = ""


class TokenUsage(BaseModel):
    """LLM token accounting for a single review run."""

    model_config = ConfigDict(frozen=True)

    prompt_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    llm_calls: int = 0


class PullRequestContext(BaseModel):
    """Normalized pull request inputs fetched from GitHub or supplied locally."""

    model_config = ConfigDict(frozen=True)

    repo: str
    pr_number: int
    title: str = ""
    head_sha: str = ""
    base_ref: str = ""
    labels: list[str] = Field(default_factory=list)
    diff: str = ""
    changed_files: list[str] = Field(default_factory=list)
    modified_spec_contents: dict[str, str] = Field(default_factory=dict)
    readme_content: str | None = None


class InlineComment(BaseModel):
    """Finding anchored to a changed line on the PR head (RIGHT side)."""

    model_config = ConfigDict(frozen=True)

    path: str
    line: int
    body: str


class PriorReviewState(BaseModel):
    """State embedded in the reviewer's previous review (REQ-08, REQ-11)."""

    model_config = ConfigDict(frozen=True)

    sha: str
    verdict: Verdict = Verdict.APPROVE
    llm_findings: list[Finding] = Field(default_factory=list)


class ReviewResult(BaseModel):
    """Complete output of an SDD PR review run."""

    model_config = ConfigDict(frozen=True)

    verdict: Verdict
    exit_code: ExitCode = ExitCode.PASS
    reviewed_sha: str = ""
    incremental_base_sha: str | None = None
    skipped: bool = False
    checked_spec_paths: list[str] = Field(default_factory=list)
    discovered_specs: list[str] = Field(default_factory=list)
    profiles_applied: list[str] = Field(default_factory=list)
    coverage_gaps: list[CoverageGap] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    llm_findings: list[Finding] = Field(default_factory=list)
    rationale: str = ""
    carried_forward: list[Finding] = Field(default_factory=list)
    diff_truncated: bool = False
    excluded_files: list[str] = Field(default_factory=list)
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
    review_body: str = ""
    inline_comments: list[InlineComment] = Field(default_factory=list)
    review_id: int | None = None
    review_event: ReviewEvent | None = None

    def to_contract_json(self) -> dict[str, Any]:
        """Serialize the public Spec 01 §4.5 JSON payload."""
        return {
            "verdict": self.verdict.value,
            "checked_spec_paths": list(self.checked_spec_paths),
            "profiles_applied": list(self.profiles_applied),
            "coverage_gaps": [gap.model_dump(mode="json") for gap in self.coverage_gaps],
            "findings": [finding.model_dump(mode="json") for finding in self.findings],
        }
