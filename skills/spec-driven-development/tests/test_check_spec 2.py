"""Tests for check_spec.py (Spec 01 TC-001..TC-010)."""

from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_spec  # noqa: E402


def make_spec(
    number: int = 1,
    title: str = "Widget Cache",
    status: str = "Draft (Pending Approval)",
    footprint: str | None = "~4 files · ~300 changed lines",
    body_lines: int = 100,
    extra: str = "",
    supersedes: str | None = None,
) -> str:
    rows = [
        "| Field | Value |",
        "| :--- | :--- |",
        f"| **Status** | `{status}` |",
        "| **Archetype / Tier** | Library · Mini-Spec (`5 TCs`) |",
    ]
    if footprint:
        rows.append(f"| **Footprint (est.)** | {footprint} |")
    if supersedes:
        rows.append(f"| **Supersedes** | {supersedes} |")
    head = [f"# Spec {number:02d}: {title}", "", *rows, "", "## 1. Overview", ""]
    pad = [f"Line {i}." for i in range(body_lines)]
    return "\n".join(head + pad) + "\n" + extra + "\n"


class CheckSpecTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, name: str, text: str) -> Path:
        p = self.dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def run_cli(self, *args: str) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = check_spec.main([str(a) for a in args])
        return code, buf.getvalue()

    def test_tc001_length(self) -> None:
        p = self.write("01_a.md", make_spec(body_lines=300))
        code, out = self.run_cli(p)
        self.assertEqual(code, 1)
        self.assertIn("length", out)

    def test_tc002_title_conjunctions(self) -> None:
        p = self.write("01_a.md", make_spec(title="Manifest, Promotion & Storage and Audit"))
        code, out = self.run_cli(p)
        self.assertEqual(code, 1)
        self.assertIn("title", out)

    def test_tc003_footprint_over_budget(self) -> None:
        p = self.write("01_a.md", make_spec(footprint="~36 files · ~2300 lines"))
        code, out = self.run_cli(p)
        self.assertEqual(code, 1)
        self.assertIn("footprint", out)

    def test_tc004_footprint_missing(self) -> None:
        p = self.write("01_a.md", make_spec(footprint=None))
        code, out = self.run_cli(p)
        self.assertEqual(code, 1)
        self.assertIn("missing 'Footprint", out)

    def test_tc005_forward_reference(self) -> None:
        p = self.write("04_a.md", make_spec(number=4, extra="See Spec 05 for details."))
        code, out = self.run_cli(p)
        self.assertEqual(code, 1)
        self.assertIn("forward-ref", out)

    def test_tc006_section_citation(self) -> None:
        p = self.write("02_a.md", make_spec(number=2, extra="- Not doing Spec 01 §4.1 again."))
        code, out = self.run_cli(p)
        self.assertEqual(code, 1)
        self.assertIn("section-cite", out)

    def test_tc007_supersedes_must_be_backward(self) -> None:
        p = self.write("05_a.md", make_spec(number=5, supersedes="06 §4"))
        code, out = self.run_cli(p)
        self.assertEqual(code, 1)
        self.assertIn("backward-ref", out)

    def test_tc008_frozen_edit(self) -> None:
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.dir)], check=True)
        subprocess.run(["git", "-C", str(self.dir), "config", "user.email", "t@example.com"], check=True)
        subprocess.run(["git", "-C", str(self.dir), "config", "user.name", "t"], check=True)
        p = self.write("01_a.md", make_spec(status="Implemented", footprint=None))
        subprocess.run(["git", "-C", str(self.dir), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.dir), "commit", "-qm", "init"], check=True)
        p.write_text(p.read_text().replace("Line 5.", "Line five, edited."), encoding="utf-8")
        code, out = self.run_cli(p, "--base", "main")
        self.assertEqual(code, 1)
        self.assertIn("frozen-edit", out)

    def test_frozen_status_only_edit_allowed(self) -> None:
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.dir)], check=True)
        subprocess.run(["git", "-C", str(self.dir), "config", "user.email", "t@example.com"], check=True)
        subprocess.run(["git", "-C", str(self.dir), "config", "user.name", "t"], check=True)
        p = self.write("01_a.md", make_spec(status="Implemented", footprint=None))
        subprocess.run(["git", "-C", str(self.dir), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.dir), "commit", "-qm", "init"], check=True)
        p.write_text(p.read_text().replace("`Implemented`", "`Implemented · Superseded by 02`"), encoding="utf-8")
        code, _ = self.run_cli(p, "--base", "main")
        self.assertEqual(code, 0)

    def test_tc009_index_idempotent_and_superseded(self) -> None:
        self.write("01_a.md", make_spec(number=1, status="Implemented", footprint=None))
        self.write("02_b.md", make_spec(number=2, title="Newer", supersedes="01 §3"))
        (self.dir / "README.md").write_text("# Specs\n\nHand roadmap.\n", encoding="utf-8")
        self.run_cli(self.dir, "--index")
        first = (self.dir / "README.md").read_text()
        self.run_cli(self.dir, "--index")
        second = (self.dir / "README.md").read_text()
        self.assertEqual(first, second)
        self.assertIn("Superseded by 02", first)
        self.assertIn("Hand roadmap.", first)

    def test_tc010_clean_spec_passes(self) -> None:
        p = self.write("01_a.md", make_spec())
        code, out = self.run_cli(p)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "check_spec: PASS (1 spec(s))")

    def test_code_fence_and_table_width_and_diagrams(self) -> None:
        extra = "```python\nx = 1\n```\n| a | b | c | d | e |\n| - | - | - | - | - |\n```mermaid\nflowchart LR\n```\n```mermaid\nflowchart LR\n```"
        p = self.write("01_a.md", make_spec(extra=extra))
        _, out = self.run_cli(p)
        for check in ("code-fence", "table-width", "diagrams"):
            self.assertIn(check, out)

    def test_warn_only_and_usage_error(self) -> None:
        p = self.write("01_a.md", make_spec(footprint=None))
        self.assertEqual(self.run_cli(p, "--warn-only")[0], 0)
        self.assertEqual(self.run_cli(self.dir / "missing.md")[0], 2)


if __name__ == "__main__":
    unittest.main()
