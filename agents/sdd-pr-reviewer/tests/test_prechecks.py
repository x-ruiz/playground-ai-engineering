"""Unit tests for deterministic zero-token SDD pre-checks (REQ-04)."""

from __future__ import annotations

from sdd_pr_reviewer.models import Severity
from sdd_pr_reviewer.prechecks import run_deterministic_prechecks


def test_tc005_flags_banned_python_code_block_in_modified_spec() -> None:
    """TC-005 (REQ-04): Modified spec with fenced python block emits High finding without LLM."""
    spec_content = (
        "# Spec 01: Example\n\n"
        "```yaml\n"
        "profiles: auto\n"
        "```\n\n"
        "```python\n"
        "def bad_spec_code():\n"
        "    return 42\n"
        "```\n"
    )
    findings = run_deterministic_prechecks(
        changed_files=["specs/01_example.md"],
        modified_spec_contents={"specs/01_example.md": spec_content},
    )

    assert len(findings) == 1
    finding = findings[0]
    assert finding.severity == Severity.HIGH
    assert finding.spec_ref == "REQ-04"
    assert finding.location == "specs/01_example.md:L7"
    assert "python" in finding.issue


def test_allows_mermaid_yaml_json_and_text_fences_in_specs() -> None:
    spec_content = (
        "# Spec 01\n\n"
        "```mermaid\nflowchart LR\n  A --> B\n```\n\n"
        "```json\n{\"ok\": true}\n```\n\n"
        "```text\nspecs/\n```\n"
    )
    findings = run_deterministic_prechecks(
        changed_files=["specs/01_example.md"],
        modified_spec_contents={"specs/01_example.md": spec_content},
    )
    assert findings == []


def test_detects_banned_code_block_from_unified_diff_when_content_not_passed() -> None:
    raw_diff = (
        "diff --git a/specs/02_api.md b/specs/02_api.md\n"
        "@@ -10,2 +10,5 @@\n"
        " ## Contract\n"
        "+```java\n"
        "+public class Leak {}\n"
        "+```\n"
    )
    findings = run_deterministic_prechecks(
        changed_files=["specs/02_api.md"],
        raw_diff=raw_diff,
    )
    assert len(findings) == 1
    assert findings[0].severity == Severity.HIGH
    assert findings[0].location == "specs/02_api.md:L11"
    assert "java" in findings[0].issue


def test_flags_missing_readme_changelog_as_minor_when_code_changes() -> None:
    findings = run_deterministic_prechecks(changed_files=["src/app.py"])
    assert len(findings) == 1
    assert findings[0].severity == Severity.MINOR
    assert findings[0].location == "README.md"
    assert findings[0].spec_ref == "REQ-04"

    no_findings = run_deterministic_prechecks(
        changed_files=["src/app.py", "README.md"],
        readme_content="# App\n\n## Changelog\n",
    )
    assert no_findings == []
