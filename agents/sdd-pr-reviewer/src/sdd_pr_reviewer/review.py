"""PR review rendering, inline anchoring, hidden review state, and delta helpers (REQ-08, REQ-11)."""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from sdd_pr_reviewer.discovery import split_diff_sections
from sdd_pr_reviewer.models import (
    REVIEW_STATE_MARKER_PREFIX,
    Finding,
    InlineComment,
    PriorReviewState,
    ReviewEvent,
    ReviewResult,
    Severity,
    Verdict,
)

_SEVERITY_ORDER = {
    Severity.CRITICAL: 0,
    Severity.HIGH: 1,
    Severity.MINOR: 2,
    Severity.NIT: 3,
}
_MARKER_SUFFIX = " -->"
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_LOCATION_RE = re.compile(r"^(?P<path>[^\s:]+):L?(?P<line>\d+)(?:-L?\d+)?$")


@dataclass(frozen=True)
class ReviewAttempt:
    """One review submission attempt; the client tries attempts in order on `422`."""

    event: ReviewEvent
    body: str
    comments: tuple[InlineComment, ...] = ()


def sort_findings(findings: Iterable[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (_SEVERITY_ORDER.get(f.severity, 99), f.location, f.spec_ref))


def finding_path(finding: Finding) -> str:
    """Return the file path portion of a finding location (`path:L42` -> `path`)."""
    return finding.location.split(":", 1)[0].strip()


# --- Hidden review state marker -------------------------------------------------------------


def encode_state_marker(sha: str, verdict: Verdict, llm_findings: Sequence[Finding]) -> str:
    payload = {
        "sha": sha,
        "verdict": verdict.value,
        "llm_findings": [f.model_dump(mode="json") for f in llm_findings],
    }
    encoded = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    return f"{REVIEW_STATE_MARKER_PREFIX}{encoded}{_MARKER_SUFFIX}"


def decode_state_marker(body: str) -> PriorReviewState | None:
    start = body.find(REVIEW_STATE_MARKER_PREFIX)
    if start < 0:
        return None
    start += len(REVIEW_STATE_MARKER_PREFIX)
    end = body.find(_MARKER_SUFFIX, start)
    if end < 0:
        return None
    try:
        payload = json.loads(base64.b64decode(body[start:end], validate=True))
        return PriorReviewState.model_validate(payload)
    except (binascii.Error, ValueError, ValidationError):
        return None


# --- Diff helpers ---------------------------------------------------------------------------


def commentable_lines(diff: str) -> dict[str, set[int]]:
    """Map each file to the head-side line numbers GitHub accepts for inline review comments."""
    result: dict[str, set[int]] = {}
    for path, section in split_diff_sections(diff):
        lines = result.setdefault(path, set())
        current: int | None = None
        for raw in section.splitlines():
            hunk = _HUNK_RE.match(raw)
            if hunk:
                current = int(hunk.group(1))
                continue
            if current is None or raw.startswith(("\\", "---", "+++")):
                continue
            if raw.startswith("+") or raw.startswith(" "):
                lines.add(current)
                current += 1
    return result


def diff_files(diff: str) -> set[str]:
    return {path for path, _ in split_diff_sections(diff) if path != "<unattributed>"}


def restrict_diff_to_files(diff: str, files: Iterable[str]) -> str:
    """Keep only diff sections for `files` (drops base-branch changes merged into the PR)."""
    allowed = set(files)
    return "".join(section for path, section in split_diff_sections(diff) if path in allowed)


def anchor_finding(finding: Finding, anchors: dict[str, set[int]]) -> tuple[str, int] | None:
    match = _LOCATION_RE.match(finding.location.strip())
    if not match:
        return None
    path, line = match.group("path"), int(match.group("line"))
    return (path, line) if line in anchors.get(path, set()) else None


# --- Rendering ------------------------------------------------------------------------------


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _findings_table(findings: Sequence[Finding]) -> list[str]:
    lines = [
        "| Severity | Location | Spec Ref | Issue | Expected |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for f in findings:
        lines.append(
            f"| **{f.severity.value}** | `{_cell(f.location)}` | `{_cell(f.spec_ref)}` | "
            f"{_cell(f.issue)} | {_cell(f.expected)} |"
        )
    return lines


def inline_comment_body(finding: Finding) -> str:
    return f"**{finding.severity.value}** · `{finding.spec_ref}` — {finding.issue}\n\n**Expected:** {finding.expected}"


def render_review_body(
    result: ReviewResult,
    *,
    inlined: Sequence[Finding] = (),
    event_note: str | None = None,
) -> str:
    """Render the Markdown review body; findings in `inlined` are summarized instead of tabled."""
    short_sha = result.reviewed_sha[:7] or "unknown"
    scope = (
        f"incremental since `{result.incremental_base_sha[:7]}`"
        if result.incremental_base_sha
        else "full PR diff"
    )
    lines: list[str] = [
        f"## SDD Staff PR Review — `{result.verdict.value}`",
        "",
        f"Reviewed `{short_sha}` ({scope}). Advisory review: dismiss it to override.",
        "",
    ]
    if event_note:
        lines.extend([f"> {event_note}", ""])

    checked = ", ".join(f"`{p}`" for p in result.checked_spec_paths) or "_none_"
    discovered = (
        ", ".join(f"`{p}`" for p in result.discovered_specs)
        if result.discovered_specs
        else "_none (0 `NN_*.md` specs found)_"
    )
    profiles = ", ".join(f"`{p}`" for p in result.profiles_applied) or "_none (zero-token fast-fail)_"
    usage = result.token_usage
    lines.extend(
        [
            "| Metadata | Value |",
            "| :--- | :--- |",
            f"| **Checked Spec Paths** | {checked} |",
            f"| **Discovered Specs** | {discovered} |",
            f"| **Profiles Applied** | {profiles} |",
            f"| **Token Usage** | `{usage.llm_calls}` LLM call(s) · `{usage.prompt_tokens}` in / "
            f"`{usage.output_tokens}` out / `{usage.total_tokens}` total tokens |",
            "",
        ]
    )

    if result.diff_truncated or result.excluded_files:
        notices: list[str] = []
        if result.diff_truncated:
            notices.append("Diff exceeded `--max-diff-chars` and was deterministically truncated.")
        if result.excluded_files:
            shown = ", ".join(f"`{f}`" for f in result.excluded_files[:10])
            extra = len(result.excluded_files) - 10
            notices.append(f"Excluded lockfiles/binaries: {shown}{f' (+{extra} more)' if extra > 0 else ''}.")
        lines.extend([f"> **Diff Budget Notice:** {' '.join(notices)}", ""])

    skip = set(inlined) | set(result.carried_forward)
    body_findings = [f for f in sort_findings(result.findings) if f not in skip]

    if result.rationale:
        lines.extend(["### Rationale", "", result.rationale, ""])

    lines.extend(["### Findings", ""])
    if body_findings:
        lines.extend([*_findings_table(body_findings), ""])
    if inlined:
        lines.extend([f"{len(inlined)} finding(s) posted as inline comments on the changed lines.", ""])
    if not body_findings and not inlined:
        lines.extend(["No new findings in the reviewed changes.", ""])

    if result.carried_forward:
        lines.extend(
            [
                "### Still Open From Earlier Reviews",
                "",
                "_Files below were not touched since the last review, so these findings carry forward._",
                "",
                *_findings_table(sort_findings(result.carried_forward)),
                "",
            ]
        )

    if result.coverage_gaps:
        lines.extend(["### Spec Coverage Gaps", "", "| ID | Status | Reason |", "| :--- | :--- | :--- |"])
        for gap in result.coverage_gaps:
            lines.append(f"| `{gap.id}` | `{gap.status.value}` | {_cell(gap.reason)} |")
        lines.append("")

    unresolved_llm = [*result.llm_findings, *result.carried_forward]
    lines.append(encode_state_marker(result.reviewed_sha, result.verdict, unresolved_llm))
    return "\n".join(lines).rstrip() + "\n"


def build_review_attempts(result: ReviewResult, *, pr_diff: str) -> list[ReviewAttempt]:
    """Build ordered submission attempts: inline+body, body-only, then `COMMENT` fallback (TC-015)."""
    anchors = commentable_lines(pr_diff)
    carried = set(result.carried_forward)
    inlined: list[Finding] = []
    comments: list[InlineComment] = []
    for finding in sort_findings(result.findings):
        if finding in carried:
            continue
        anchor = anchor_finding(finding, anchors)
        if anchor is not None:
            inlined.append(finding)
            comments.append(InlineComment(path=anchor[0], line=anchor[1], body=inline_comment_body(finding)))

    event = ReviewEvent(result.verdict.value)
    body_only = render_review_body(result)
    attempts: list[ReviewAttempt] = []
    if comments:
        attempts.append(ReviewAttempt(event, render_review_body(result, inlined=inlined), tuple(comments)))
    attempts.append(ReviewAttempt(event, body_only))
    attempts.append(
        ReviewAttempt(
            ReviewEvent.COMMENT,
            render_review_body(
                result,
                event_note=(
                    f"**Verdict `{result.verdict.value}`** was submitted as a comment because this "
                    "token may not approve or request changes."
                ),
            ),
        )
    )
    return attempts
