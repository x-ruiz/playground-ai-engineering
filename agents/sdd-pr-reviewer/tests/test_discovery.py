"""Unit tests for shallow spec discovery, diff filtering, and stack profile resolution."""

from __future__ import annotations

from pathlib import Path

import pytest

from sdd_pr_reviewer.discovery import (
    detect_stack_profiles,
    discover_specs_local,
    discover_specs_remote,
    filter_and_budget_diff,
    load_profile_rubrics,
    resolve_profiles,
)
from sdd_pr_reviewer.models import ConfigurationError


def test_tc001_shallow_spec_discovery_reads_only_matching_specs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-001 (REQ-01): Returns only NN_*.md files without reading unrelated repo files."""
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    (specs_dir / "01_foo.md").write_text("# Spec 01\n", encoding="utf-8")
    (specs_dir / "02_bar.md").write_text("# Spec 02\n", encoding="utf-8")
    (specs_dir / "notes.md").write_text("not a numbered spec", encoding="utf-8")
    (specs_dir / "nested").mkdir()
    (specs_dir / "nested" / "03_nested.md").write_text("nested should not be scanned", encoding="utf-8")

    src_dir = tmp_path / "src"
    src_dir.mkdir()
    unrelated_file = src_dir / "app.py"
    unrelated_file.write_text("print('hi')\n", encoding="utf-8")

    read_paths: list[str] = []
    original_read_text = Path.read_text

    def tracking_read_text(self: Path, *args: object, **kwargs: object) -> str:
        read_paths.append(self.relative_to(tmp_path).as_posix())
        return original_read_text(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", tracking_read_text)

    result = discover_specs_local(tmp_path, spec_dirs=("specs",))

    assert result.has_specs is True
    assert result.checked_paths == ["specs"]
    assert [doc.path for doc in result.spec_files] == ["specs/01_foo.md", "specs/02_bar.md"]
    assert read_paths == ["specs/01_foo.md", "specs/02_bar.md"]


def test_shallow_remote_discovery_filters_matching_filenames() -> None:
    read_calls: list[str] = []

    def fake_list(spec_dir: str) -> list[str]:
        assert spec_dir == "specs"
        return ["README.md", "01_core.md", "draft.md", "02_api.md"]

    def fake_read(path: str) -> str:
        read_calls.append(path)
        return f"# {path}"

    result = discover_specs_remote(fake_list, fake_read, spec_dirs=("specs",))
    assert result.checked_paths == ["specs"]
    assert [doc.path for doc in result.spec_files] == ["specs/01_core.md", "specs/02_api.md"]
    assert read_calls == ["specs/01_core.md", "specs/02_api.md"]


def test_tc004_diff_filter_excludes_lockfiles_binaries_and_caps_budget() -> None:
    """TC-004 (REQ-03): Excludes lockfiles/binaries and caps payload at max_diff_chars."""
    lockfile_hunk = "diff --git a/uv.lock b/uv.lock\n+huge-lockfile-entry\n"
    binary_hunk = (
        "diff --git a/assets/logo.dat b/assets/logo.dat\n"
        "Binary files a/assets/logo.dat and b/assets/logo.dat differ\n"
    )
    source_hunk = (
        "diff --git a/src/app.py b/src/app.py\n"
        "@@ -1,2 +1,10 @@\n"
        + "+line = 'x'\n" * 40
    )
    raw_diff = lockfile_hunk + binary_hunk + source_hunk

    filtered = filter_and_budget_diff(raw_diff, max_diff_chars=120)

    assert filtered.excluded_files == ["uv.lock", "assets/logo.dat"]
    assert "uv.lock" not in filtered.diff_text
    assert "logo.dat" not in filtered.diff_text
    assert "src/app.py" in filtered.diff_text
    assert filtered.truncated is True
    assert len(filtered.diff_text) <= 120
    assert filtered.final_chars == len(filtered.diff_text)
    assert "truncated" in filtered.diff_text


def test_tc006_auto_profile_detection_and_explicit_resolution() -> None:
    """TC-006 (REQ-05): Loads sdd-core + exact matching stack profiles without duplicates."""
    detected = detect_stack_profiles(
        [
            "infra/main.tf",
            "infra/env.hcl",
            "service/App.java",
            "service/pom.xml",
            "agent/cli.py",
            "agent/pyproject.toml",
            "README.md",
        ]
    )
    assert detected == ["sdd-core", "terraform-terragrunt", "java", "python"]

    single = resolve_profiles("auto", ["infra/vars.tfvars"])
    assert single == ["sdd-core", "terraform-terragrunt"]

    explicit = resolve_profiles("python, python, sdd-core, java", ["ignored.tf"])
    assert explicit == ["sdd-core", "python", "java"]

    rubrics = load_profile_rubrics(detected)
    assert list(rubrics.keys()) == detected
    assert all(len(text.strip()) > 50 for text in rubrics.values())


def test_resolve_profiles_rejects_unknown_profile() -> None:
    with pytest.raises(ConfigurationError, match="Unknown rubric profile 'ruby'"):
        resolve_profiles("python,ruby", [])
