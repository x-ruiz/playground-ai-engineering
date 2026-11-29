"""Unit tests for review rendering helpers: inline anchors, state marker, and delta restriction."""

from __future__ import annotations

from sdd_pr_reviewer.evaluator import build_review_prompt
from sdd_pr_reviewer.models import FilteredDiff, Finding, Severity, Verdict
from sdd_pr_reviewer.review import (
    anchor_finding,
    commentable_lines,
    decode_state_marker,
    encode_state_marker,
    restrict_diff_to_files,
)

_DIFF = (
    "diff --git a/src/a.py b/src/a.py\n"
    "--- a/src/a.py\n"
    "+++ b/src/a.py\n"
    "@@ -10,4 +10,4 @@ def f():\n"
    " keep = 1\n"
    "-old = 2\n"
    "+new = 2\n"
    " tail = 3\n"
    "\\ No newline at end of file\n"
    "diff --git a/src/b.py b/src/b.py\n"
    "@@ -0,0 +1 @@\n"
    "+b = 1\n"
)


def _finding(location: str) -> Finding:
    return Finding(severity=Severity.MINOR, location=location, spec_ref="REQ-01", issue="i", expected="e")


def test_commentable_lines_tracks_head_side_context_and_additions() -> None:
    assert commentable_lines(_DIFF) == {"src/a.py": {10, 11, 12}, "src/b.py": {1}}


def test_anchor_finding_accepts_common_location_formats_only_on_diff_lines() -> None:
    anchors = commentable_lines(_DIFF)
    assert anchor_finding(_finding("src/a.py:L11"), anchors) == ("src/a.py", 11)
    assert anchor_finding(_finding("src/a.py:12"), anchors) == ("src/a.py", 12)
    assert anchor_finding(_finding("src/a.py:L10-L12"), anchors) == ("src/a.py", 10)
    assert anchor_finding(_finding("src/a.py:L40"), anchors) is None
    assert anchor_finding(_finding("specs"), anchors) is None


def test_state_marker_round_trips_and_rejects_garbage() -> None:
    finding = _finding("src/a.py:L11")
    marker = encode_state_marker("abc", Verdict.REQUEST_CHANGES, [finding])
    assert "--" not in marker.removeprefix("<!--").removesuffix("-->")
    state = decode_state_marker(f"body\n{marker}\n")
    assert state is not None
    assert (state.sha, state.verdict, state.llm_findings) == ("abc", Verdict.REQUEST_CHANGES, [finding])
    assert decode_state_marker("<!-- sdd-pr-reviewer:review state=!!notbase64 -->") is None
    assert decode_state_marker("no marker") is None


def test_restrict_diff_to_files_drops_other_sections() -> None:
    restricted = restrict_diff_to_files(_DIFF, ["src/b.py"])
    assert "src/a.py" not in restricted
    assert "+b = 1" in restricted


def test_incremental_prompt_labels_delta_and_lists_prior_findings() -> None:
    prompt = build_review_prompt(
        specs=[],
        filtered_diff=FilteredDiff(diff_text="+x\n"),
        rubrics={},
        precheck_findings=[],
        prior_findings=[_finding("src/a.py:L11")],
        incremental=True,
    )
    assert "Incremental Diff Since The Last Reviewed Commit" in prompt
    assert "Findings From The Previous Review In Files Changed Below" in prompt
    assert "src/a.py:L11" in prompt
