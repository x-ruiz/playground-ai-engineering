#!/usr/bin/env python3
"""Deterministic SDD spec linter and living-index generator (stdlib only, zero model tokens).

Usage:
  check_spec.py <spec-file-or-specs-dir> [--index] [--base <git-ref>] [--warn-only]

Exit codes: 0 pass, 1 violations, 2 usage error.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

APP_FENCES = frozenset(
    "java python py ts typescript js javascript go rust hcl terraform tf kotlin scala c cpp csharp cs ruby php swift".split()
)
TIER_LIMITS = {"mini": (80, 180), "full": (160, 260)}
HARD_MAX_LINES = 260
MAX_IDS = 15
MAX_SCOPE_BULLETS = 6
MAX_CROSS_MENTIONS = 6
MAX_FILES, MAX_CHANGED_LINES = 15, 800
INDEX_START, INDEX_END = "<!-- spec-index:start -->", "<!-- spec-index:end -->"

SPEC_NAME = re.compile(r"^(\d{2})_.+\.md$")
HEADER_ROW = re.compile(r"^\|\s*\*\*(.+?)\*\*\s*\|\s*(.*?)\s*\|\s*$")
FOOTPRINT = re.compile(r"~\s*(\d+)\s*files?\s*·\s*~\s*([\d,]+)\s*(?:changed\s*)?lines?", re.I)
SPEC_MENTION = re.compile(r"\bSpecs?\s+(\d{2})\b")
FILE_MENTION = re.compile(r"\./(\d{2})_[\w-]+\.md")
SECTION_CITE = re.compile(r"\bSpec\s+\d{2}\s*§")


@dataclass
class Violation:
    path: Path
    line: int
    severity: str  # "error" | "warning"
    check: str
    message: str

    def render(self) -> str:
        tag = "E" if self.severity == "error" else "W"
        return f"{self.path}:{self.line}: [{tag}] {self.check}: {self.message}"


@dataclass
class Spec:
    path: Path
    number: int
    lines: list[str]
    header: dict[str, tuple[int, str]]  # field -> (line_no, value)

    @property
    def status(self) -> str:
        return self.header.get("Status", (0, ""))[1].strip("` ")

    @property
    def implemented(self) -> bool:
        return self.status.lower().startswith("implemented")

    @property
    def title(self) -> str:
        for line in self.lines:
            if line.startswith("# "):
                return line[2:].strip()
        return self.path.stem


def load_spec(path: Path) -> Spec:
    m = SPEC_NAME.match(path.name)
    number = int(m.group(1)) if m else -1
    lines = path.read_text(encoding="utf-8").splitlines()
    header: dict[str, tuple[int, str]] = {}
    for i, line in enumerate(lines, 1):
        hm = HEADER_ROW.match(line)
        if hm and hm.group(1).strip().lower() != "field":
            header.setdefault(hm.group(1).strip(), (i, hm.group(2).strip()))
        if line.startswith("## "):
            break
    return Spec(path, number, lines, header)


def body_lines(lines: list[str]):
    """Yield (line_no, text, fence_lang) for every line; fence_lang is set inside a fenced block."""
    lang: str | None = None
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            lang = None if lang is not None else (stripped[3:].strip().lower() or "text")
            yield i, line, "__fence__"
            continue
        yield i, line, lang


def numbers_in(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"\b(\d{2})\b", text)]


def check_spec(spec: Spec, base: str | None) -> list[Violation]:
    v: list[Violation] = []
    p, lines = spec.path, spec.lines

    def add(line: int, sev: str, check: str, msg: str) -> None:
        v.append(Violation(p, line, sev, check, msg))

    for row in ("Status", "Archetype / Tier"):
        if row not in spec.header:
            add(1, "error", "header", f"missing header row '{row}'")

    # Length / tier
    tier_text = spec.header.get("Archetype / Tier", (0, ""))[1].lower()
    tier = "full" if "full" in tier_text else "mini" if "mini" in tier_text else None
    n = len(lines)
    if n > HARD_MAX_LINES:
        add(1, "warning" if spec.implemented else "error", "length", f"{n} lines exceeds {HARD_MAX_LINES}")
    elif tier and n > TIER_LIMITS[tier][1]:
        add(1, "error", "length", f"{n} lines exceeds the {tier} tier maximum {TIER_LIMITS[tier][1]}")
    elif tier and n < TIER_LIMITS[tier][0]:
        add(1, "warning", "length", f"{n} lines is under the {tier} tier minimum {TIER_LIMITS[tier][0]}")

    # REQ / TC counts (IDs defined in table rows)
    for prefix in ("REQ", "TC"):
        ids = {m for line in lines for m in re.findall(rf"^\|\s*`({prefix}-\d+)`", line)}
        if len(ids) > MAX_IDS:
            add(1, "error", "id-count", f"{len(ids)} {prefix}-* IDs exceeds {MAX_IDS}")

    # Title conjunctions
    conj = len(re.findall(r"\band\b|&", spec.title, re.I))
    if conj > 1:
        add(1, "error", "title", f"{conj} conjunctions in title; one feature per spec")

    # Footprint
    fp = spec.header.get("Footprint (est.)")
    if fp is None:
        if not spec.implemented:
            add(1, "error", "footprint", "missing 'Footprint (est.)' header row")
    else:
        fm = FOOTPRINT.search(fp[1])
        if not fm:
            add(fp[0], "error", "footprint", "unparseable; use '~N files · ~M changed lines'")
        else:
            files, changed = int(fm.group(1)), int(fm.group(2).replace(",", ""))
            if files > MAX_FILES or changed > MAX_CHANGED_LINES:
                add(fp[0], "error", "footprint", f"{files} files / {changed} lines exceeds {MAX_FILES} / {MAX_CHANGED_LINES}")

    # Supersedes / Depends On must point backward
    for row in ("Supersedes", "Depends On"):
        if row in spec.header:
            ln, val = spec.header[row]
            if any(num >= spec.number for num in numbers_in(re.sub(r"\(.*?\)", "", val))):
                add(ln, "error", "backward-ref", f"'{row}' must reference lower-numbered specs only")

    # Body scans
    in_scope = False
    scope_bullets = 0
    diagrams = 0
    cross = 0
    for i, line, lang in body_lines(lines):
        if lang == "__fence__":
            stripped = line.strip()
            if stripped.startswith("```mermaid"):
                diagrams += 1
            fence_lang = stripped[3:].strip().lower()
            if fence_lang in APP_FENCES:
                add(i, "error", "code-fence", f"application-language fence '{fence_lang}'")
            continue
        if lang is not None:
            continue
        is_header_row = bool(HEADER_ROW.match(line))
        if line.startswith("### In Scope"):
            in_scope = True
        elif line.startswith("#"):
            in_scope = False
        elif in_scope and line.lstrip().startswith(("- ", "* ")):
            scope_bullets += 1
        if not is_header_row:
            for mm in list(SPEC_MENTION.finditer(line)) + list(FILE_MENTION.finditer(line)):
                num = int(mm.group(1))
                cross += 1 if mm.re is SPEC_MENTION else 0
                if num > spec.number >= 0:
                    add(i, "error", "forward-ref", f"references newer spec {num:02d}")
            if SECTION_CITE.search(line):
                add(i, "error", "section-cite", "'Spec NN §x' citation outside the header table")
        if line.startswith("|"):
            cells = re.sub(r"`[^`]*`", "", line).replace("\\|", "").strip().strip("|").split("|")
            if len(cells) > 4:
                add(i, "error", "table-width", f"{len(cells)} columns exceeds 4")
    if scope_bullets > MAX_SCOPE_BULLETS:
        add(1, "warning", "scope-size", f"{scope_bullets} In Scope bullets exceeds {MAX_SCOPE_BULLETS}")
    if cross > MAX_CROSS_MENTIONS:
        add(1, "warning", "cross-refs", f"{cross} cross-spec mentions exceeds {MAX_CROSS_MENTIONS}")
    if diagrams > 1:
        add(1, "error", "diagrams", f"{diagrams} mermaid diagrams; max 1")

    if base:
        v.extend(check_frozen(spec, base))
    return v


def check_frozen(spec: Spec, base: str) -> list[Violation]:
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=spec.path.parent, capture_output=True, text=True, check=True).stdout.strip()
        rel = spec.path.resolve().relative_to(Path(top).resolve())
        old = subprocess.run(["git", "show", f"{base}:{rel}"], cwd=top, capture_output=True, text=True, check=True).stdout.splitlines()
    except (subprocess.CalledProcessError, ValueError):
        return []  # new file or not in git: nothing to freeze
    old_status = next((HEADER_ROW.match(x).group(2) for x in old if HEADER_ROW.match(x) and "**Status**" in x), "")
    if not old_status.strip("` ").lower().startswith("implemented"):
        return []
    import difflib

    out: list[Violation] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, spec.lines).get_opcodes():
        if tag == "equal":
            continue
        changed = old[i1:i2] + spec.lines[j1:j2]
        if all("**Status**" in x or x.lstrip().startswith("> **Superseded") or not x.strip() for x in changed):
            continue
        out.append(Violation(spec.path, j1 + 1, "error", "frozen-edit", "Implemented spec edited beyond the Status row / Superseded banner"))
    return out


def build_index(specs: list[Spec], specs_dir: Path) -> None:
    superseded_by: dict[int, int] = {}
    for s in specs:
        for num in numbers_in(s.header.get("Supersedes", (0, ""))[1]):
            superseded_by[num] = s.number
    rows = ["| Spec | Status | Depends On / Supersedes |", "| :--- | :--- | :--- |"]
    for s in sorted(specs, key=lambda x: x.number):
        status = s.status or "?"
        if s.number in superseded_by:
            status += f" · Superseded by {superseded_by[s.number]:02d}"
        rel = []
        for row in ("Depends On", "Supersedes"):
            nums = numbers_in(re.sub(r"\(.*?\)", "", s.header.get(row, (0, ""))[1]))
            if nums:
                rel.append(f"{row}: " + ", ".join(f"{x:02d}" for x in nums))
        rows.append(f"| [{s.path.name}](./{s.path.name}) — {s.title} | {status} | {'; '.join(rel) or '—'} |")
    block = "\n".join([INDEX_START, *rows, INDEX_END])
    target = specs_dir / "README.md"
    text = target.read_text(encoding="utf-8") if target.exists() else "# Specs Index\n\n"
    if INDEX_START in text and INDEX_END in text:
        head, rest = text.split(INDEX_START, 1)
        tail = rest.split(INDEX_END, 1)[1]
        text = head + block + tail
    else:
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    target.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", type=Path)
    ap.add_argument("--index", action="store_true", help="write specs/README.md index block")
    ap.add_argument("--base", help="git ref for the frozen-spec edit check")
    ap.add_argument("--warn-only", action="store_true", help="report but exit 0")
    args = ap.parse_args(argv)

    t = args.target
    if t.is_dir():
        files = sorted(f for f in t.glob("*.md") if SPEC_NAME.match(f.name))
        specs_dir = t
    elif t.is_file():
        files, specs_dir = [t], t.parent
    else:
        print(f"check_spec: not found: {t}", file=sys.stderr)
        return 2
    if not files:
        print(f"check_spec: no NN_*.md specs in {t}", file=sys.stderr)
        return 2

    specs = [load_spec(f) for f in files]
    violations = [x for s in specs for x in check_spec(s, args.base)]
    errors = [x for x in violations if x.severity == "error"]
    for x in violations:
        print(x.render())
    if args.index:
        build_index(specs, specs_dir)
    if not violations:
        print(f"check_spec: PASS ({len(specs)} spec(s))")
    return 0 if (not errors or args.warn_only) else 1


if __name__ == "__main__":
    sys.exit(main())
