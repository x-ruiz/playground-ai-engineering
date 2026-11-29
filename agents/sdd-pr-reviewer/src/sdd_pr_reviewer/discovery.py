"""Shallow spec discovery, deterministic diff filtering, and composable rubric profile loading."""

from __future__ import annotations

import fnmatch
import importlib.resources
import os
import re
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from sdd_pr_reviewer.models import (
    CORE_PROFILE,
    DEFAULT_MAX_DIFF_CHARS,
    DEFAULT_SPEC_DIRS,
    SUPPORTED_STACK_PROFILES,
    ConfigurationError,
    FilteredDiff,
    SpecDiscoveryResult,
    SpecDocument,
)

SPEC_FILENAME_RE = re.compile(r"^[0-9]{2}_.+\.md$")

_IGNORED_WALK_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "target",
        "build",
        "dist",
        ".terraform",
        ".terragrunt-cache",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        ".idea",
        ".vscode",
    }
)

_EXCLUDED_FILENAMES = frozenset(
    {
        "uv.lock",
        "poetry.lock",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "Cargo.lock",
        "go.sum",
        "Gemfile.lock",
        "Pipfile.lock",
        "composer.lock",
        "bun.lockb",
        "bun.lock",
        "flake.lock",
        "Podfile.lock",
    }
)

_EXCLUDED_GLOBS: tuple[str, ...] = (
    "*.lock",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.pb.go",
    "*_pb2.py",
    "*_pb2.pyi",
    "*.generated.*",
    "*.snap",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.ico",
    "*.pdf",
    "*.woff",
    "*.woff2",
    "*.ttf",
    "*.eot",
    "*.zip",
    "*.tar",
    "*.gz",
    "*.jar",
    "*.class",
    "*.pyc",
    "*.so",
    "*.dylib",
    "*.dll",
    "*.exe",
)

_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+?)$")


def is_spec_filename(filename: str) -> bool:
    """Return True if filename matches the canonical SDD naming contract `NN_*.md`."""
    return bool(SPEC_FILENAME_RE.match(filename))


def _normalize_rel_dir(raw_dir: str) -> str:
    return raw_dir.strip().strip("/")


def _iter_shallow_glob_spec_dirs(repo_root: Path, pattern: str) -> list[Path]:
    """Find matching spec directories (e.g. `**/specs`) without reading unrelated files."""
    target_name = Path(pattern).name or "specs"
    matched_dirs: list[Path] = []
    for current_root, dirnames, _filenames in os.walk(repo_root, topdown=True):
        dirnames[:] = sorted(d for d in dirnames if d not in _IGNORED_WALK_DIRS)
        current_path = Path(current_root)
        if current_path != repo_root and current_path.name == target_name:
            matched_dirs.append(current_path)
            dirnames[:] = []
    return matched_dirs


def discover_specs_local(
    repo_root: Path,
    spec_dirs: Sequence[str] = DEFAULT_SPEC_DIRS,
) -> SpecDiscoveryResult:
    """Shallowly discover `NN_*.md` specs inside configured directories only (REQ-01)."""
    root = repo_root.resolve()
    checked_paths: list[str] = []
    spec_docs: dict[str, SpecDocument] = {}

    for raw_dir in spec_dirs:
        rel_dir = _normalize_rel_dir(raw_dir)
        if not rel_dir:
            continue

        candidate_dirs: list[tuple[str, Path]] = []
        if "**" in rel_dir:
            found_dirs = _iter_shallow_glob_spec_dirs(root, rel_dir)
            if not found_dirs:
                checked_paths.append(rel_dir)
            for directory in found_dirs:
                rel = directory.relative_to(root).as_posix()
                candidate_dirs.append((rel, directory))
        else:
            candidate_dirs.append((rel_dir, root / rel_dir))

        for rel, directory in candidate_dirs:
            if rel not in checked_paths:
                checked_paths.append(rel)
            if not directory.is_dir():
                continue
            for entry in sorted(directory.iterdir(), key=lambda p: p.name):
                if entry.is_file() and is_spec_filename(entry.name):
                    spec_rel_path = entry.relative_to(root).as_posix()
                    spec_docs[spec_rel_path] = SpecDocument(
                        path=spec_rel_path,
                        content=entry.read_text(encoding="utf-8"),
                    )

    return SpecDiscoveryResult(
        checked_paths=checked_paths,
        spec_files=[spec_docs[p] for p in sorted(spec_docs)],
    )


def discover_specs_remote(
    list_dir_entries: Callable[[str], Sequence[str]],
    read_file: Callable[[str], str],
    spec_dirs: Sequence[str] = DEFAULT_SPEC_DIRS,
) -> SpecDiscoveryResult:
    """Shallowly discover `NN_*.md` specs via remote directory listing callbacks (REQ-01)."""
    checked_paths: list[str] = []
    spec_docs: dict[str, SpecDocument] = {}

    for raw_dir in spec_dirs:
        rel_dir = _normalize_rel_dir(raw_dir)
        if not rel_dir:
            continue
        if rel_dir not in checked_paths:
            checked_paths.append(rel_dir)

        entries = sorted(list_dir_entries(rel_dir))
        for entry_name in entries:
            basename = Path(entry_name).name
            if not is_spec_filename(basename):
                continue
            spec_path = f"{rel_dir}/{basename}"
            spec_docs[spec_path] = SpecDocument(path=spec_path, content=read_file(spec_path))

    return SpecDiscoveryResult(
        checked_paths=checked_paths,
        spec_files=[spec_docs[p] for p in sorted(spec_docs)],
    )


def _is_excluded_path(path: str) -> bool:
    name = Path(path).name
    if name in _EXCLUDED_FILENAMES:
        return True
    lower_path = path.lower()
    lower_name = name.lower()
    return any(
        fnmatch.fnmatch(lower_name, pattern) or fnmatch.fnmatch(lower_path, pattern)
        for pattern in _EXCLUDED_GLOBS
    )


def _is_binary_section(section_text: str) -> bool:
    for line in section_text.splitlines()[:12]:
        if line.startswith("Binary files ") and line.endswith(" differ"):
            return True
        if line.startswith("GIT binary patch"):
            return True
    return False


def _split_diff_sections(raw_diff: str) -> list[tuple[str, str]]:
    """Split a unified git diff into `(file_path, section_text)` pairs."""
    if not raw_diff:
        return []

    sections: list[tuple[str, list[str]]] = []
    current_path: str | None = None
    current_lines: list[str] = []

    for line in raw_diff.splitlines(keepends=True):
        match = _DIFF_HEADER_RE.match(line.rstrip("\r\n"))
        if match:
            if current_path is not None:
                sections.append((current_path, current_lines))
            current_path = match.group(2)
            current_lines = [line]
        else:
            if current_path is None:
                current_path = "<unattributed>"
            current_lines.append(line)

    if current_path is not None:
        sections.append((current_path, current_lines))

    return [(path, "".join(lines)) for path, lines in sections]


def filter_and_budget_diff(
    raw_diff: str,
    *,
    max_diff_chars: int = DEFAULT_MAX_DIFF_CHARS,
    extra_changed_files: Iterable[str] = (),
) -> FilteredDiff:
    """Exclude lockfiles/binaries/generated files and cap payload at `max_diff_chars` (REQ-03)."""
    if max_diff_chars <= 0:
        raise ConfigurationError(f"max_diff_chars must be positive, got {max_diff_chars}.")

    sections = _split_diff_sections(raw_diff)
    kept_sections: list[str] = []
    changed_files: list[str] = []
    excluded_files: list[str] = []

    for path, section_text in sections:
        if path != "<unattributed>" and path not in changed_files:
            changed_files.append(path)
        if path != "<unattributed>" and (_is_excluded_path(path) or _is_binary_section(section_text)):
            if path not in excluded_files:
                excluded_files.append(path)
            continue
        kept_sections.append(section_text)

    for extra_path in extra_changed_files:
        if extra_path not in changed_files:
            changed_files.append(extra_path)
            if _is_excluded_path(extra_path) and extra_path not in excluded_files:
                excluded_files.append(extra_path)

    filtered_text = "".join(kept_sections)
    original_chars = len(filtered_text)
    truncated = False

    if len(filtered_text) > max_diff_chars:
        truncated = True
        notice = f"\n... [diff truncated to {max_diff_chars} chars]"
        if len(notice) >= max_diff_chars:
            filtered_text = filtered_text[:max_diff_chars]
        else:
            budget = max_diff_chars - len(notice)
            filtered_text = filtered_text[:budget] + notice

    return FilteredDiff(
        diff_text=filtered_text,
        changed_files=changed_files,
        excluded_files=excluded_files,
        truncated=truncated,
        original_chars=original_chars,
        final_chars=len(filtered_text),
    )


def detect_stack_profiles(changed_files: Iterable[str]) -> list[str]:
    """Auto-detect stack rubric overlays from changed file paths (REQ-05 §4.4)."""
    detected: set[str] = set()
    for path in changed_files:
        name = Path(path).name
        lower_name = name.lower()
        if lower_name.endswith((".tf", ".hcl", ".tfvars")):
            detected.add("terraform-terragrunt")
        if (
            lower_name.endswith(".java")
            or lower_name == "pom.xml"
            or lower_name.startswith("build.gradle")
        ):
            detected.add("java")
        if lower_name.endswith(".py") or lower_name == "pyproject.toml":
            detected.add("python")

    ordered_stacks = [profile for profile in SUPPORTED_STACK_PROFILES if profile in detected]
    return [CORE_PROFILE, *ordered_stacks]


def resolve_profiles(profiles_spec: str, changed_files: Iterable[str]) -> list[str]:
    """Resolve active profiles from `"auto"` or an explicit comma-separated list (REQ-05)."""
    cleaned = profiles_spec.strip()
    if not cleaned or cleaned.lower() == "auto":
        return detect_stack_profiles(changed_files)

    valid_names = {CORE_PROFILE, *SUPPORTED_STACK_PROFILES}
    requested: list[str] = []
    for raw_item in cleaned.split(","):
        item = raw_item.strip().lower()
        if not item:
            continue
        if item not in valid_names:
            allowed = ", ".join(SUPPORTED_STACK_PROFILES)
            raise ConfigurationError(
                f"Unknown rubric profile '{item}'. Supported stack profiles: {allowed} (or 'auto')."
            )
        if item != CORE_PROFILE and item not in requested:
            requested.append(item)

    return [CORE_PROFILE, *requested]


def load_profile_rubrics(profile_names: Sequence[str]) -> dict[str, str]:
    """Load bundled Markdown rubric text for each requested profile name."""
    rubrics: dict[str, str] = {}
    profiles_pkg = importlib.resources.files("sdd_pr_reviewer").joinpath("profiles")
    for name in profile_names:
        resource = profiles_pkg.joinpath(f"{name}.md")
        if not resource.is_file():
            raise ConfigurationError(f"Bundled rubric profile '{name}.md' not found.")
        rubrics[name] = resource.read_text(encoding="utf-8")
    return rubrics
