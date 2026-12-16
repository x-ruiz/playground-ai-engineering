"""Deterministic zero-token SDD pre-checks (REQ-04)."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from sdd_pr_reviewer.discovery import is_spec_filename
from sdd_pr_reviewer.models import Finding, Severity

_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$")
_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")
_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

# Allowed code block languages inside SDD specs (external wire/config payloads, CLI flags, ASCII trees, Mermaid).
_ALLOWED_SPEC_FENCE_LANGS = frozenset(
    {
        "",
        "mermaid",
        "yaml",
        "yml",
        "json",
        "jsonc",
        "text",
        "txt",
        "plaintext",
        "textproto",
        "properties",
        "http",
        "sh",
        "bash",
        "shell",
        "zsh",
        "console",
        "cli",
        "ini",
        "toml",
        "csv",
        "diff",
        "markdown",
        "md",
        "xml",
    }
)


def _is_spec_path(path: str) -> bool:
    p = Path(path)
    return is_spec_filename(p.name) and "specs" in p.parts


def _check_spec_text_for_banned_fences(spec_path: str, content: str) -> list[Finding]:
    """Flag fenced application code blocks inside an SDD specification (REQ-04, TC-005)."""
    findings: list[Finding] = []
    open_fence_char: str | None = None
    open_fence_len = 0

    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        match = _FENCE_RE.match(raw_line)
        if not match:
            continue

        marker, lang = match.group(1), match.group(2).lower()
        if open_fence_char is None:
            open_fence_char = marker[0]
            open_fence_len = len(marker)
            if lang not in _ALLOWED_SPEC_FENCE_LANGS:
                findings.append(
                    Finding(
                        severity=Severity.HIGH,
                        location=f"{spec_path}:L{line_no}",
                        spec_ref="REQ-04",
                        issue=(
                            f"Spec contains banned application code block (`{lang}`). "
                            "SDD specs must stay implementation-free."
                        ),
                        expected=(
                            "Replace application code blocks with Markdown tables/prose "
                            "(only YAML/JSON/CLI/text/Mermaid fences are allowed in specs)."
                        ),
                    )
                )
        elif marker[0] == open_fence_char and len(marker) >= open_fence_len and not lang:
            open_fence_char = None
            open_fence_len = 0

    return findings


def _check_diff_added_spec_lines(raw_diff: str, already_checked_paths: set[str]) -> list[Finding]:
    """Inspect added lines inside modified spec files from a unified diff when full content is unavailable."""
    findings: list[Finding] = []
    current_path: str | None = None
    current_line = 0
    in_fence = False

    for raw_line in raw_diff.splitlines():
        header_match = _DIFF_HEADER_RE.match(raw_line)
        if header_match:
            current_path = header_match.group(2)
            current_line = 0
            in_fence = False
            continue

        if current_path is None or not _is_spec_path(current_path) or current_path in already_checked_paths:
            continue

        hunk_match = _HUNK_HEADER_RE.match(raw_line)
        if hunk_match:
            current_line = int(hunk_match.group(1))
            in_fence = False
            continue

        if raw_line.startswith("+++") or raw_line.startswith("---"):
            continue
        if raw_line.startswith("-"):
            continue

        is_added = raw_line.startswith("+")
        text = raw_line[1:] if is_added or raw_line.startswith(" ") else raw_line
        match = _FENCE_RE.match(text)
        if match:
            lang = match.group(2).lower()
            if not in_fence:
                in_fence = True
                if is_added and lang not in _ALLOWED_SPEC_FENCE_LANGS:
                    findings.append(
                        Finding(
                            severity=Severity.HIGH,
                            location=f"{current_path}:L{max(current_line, 1)}",
                            spec_ref="REQ-04",
                            issue=(
                                f"Modified spec introduces banned application code block (`{lang}`). "
                                "SDD specs must stay implementation-free."
                            ),
                            expected=(
                                "Replace application code blocks with Markdown tables/prose "
                                "(only YAML/JSON/CLI/text/Mermaid fences are allowed in specs)."
                            ),
                        )
                    )
            elif not lang:
                in_fence = False

        if current_line > 0:
            current_line += 1

    return findings


def _has_non_doc_changes(changed_files: Iterable[str]) -> bool:
    for path in changed_files:
        p = Path(path)
        if p.name.lower() == "readme.md" or _is_spec_path(path):
            continue
        return True
    return False


def _has_readme_change(changed_files: Iterable[str]) -> bool:
    return any(Path(path).name.lower() == "readme.md" for path in changed_files)


def run_deterministic_prechecks(
    *,
    changed_files: Iterable[str],
    raw_diff: str = "",
    modified_spec_contents: Mapping[str, str] | None = None,
    readme_content: str | None = None,
) -> list[Finding]:
    """Run zero-token deterministic SDD pre-checks (REQ-04)."""
    findings: list[Finding] = []
    changed_list = list(changed_files)
    checked_spec_paths: set[str] = set()

    if modified_spec_contents:
        for spec_path in sorted(modified_spec_contents):
            if _is_spec_path(spec_path):
                checked_spec_paths.add(spec_path)
                findings.extend(
                    _check_spec_text_for_banned_fences(spec_path, modified_spec_contents[spec_path])
                )

    if raw_diff:
        findings.extend(_check_diff_added_spec_lines(raw_diff, checked_spec_paths))

    if _has_non_doc_changes(changed_list):
        if not _has_readme_change(changed_list):
            findings.append(
                Finding(
                    severity=Severity.MINOR,
                    location="README.md",
                    spec_ref="REQ-04",
                    issue="Code or configuration changed without updating README.md changelog.",
                    expected="Update README.md features and prepend a concise entry under `## Changelog` if behavior changed.",
                )
            )
        elif readme_content is not None and "## Changelog" not in readme_content:
            findings.append(
                Finding(
                    severity=Severity.MINOR,
                    location="README.md",
                    spec_ref="REQ-04",
                    issue="Modified README.md does not contain a `## Changelog` section.",
                    expected="Include a `## Changelog` table summarizing user-visible changes.",
                )
            )

    return findings
