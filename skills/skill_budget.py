#!/usr/bin/env python3
"""Report and enforce per-skill size budgets (a proxy for per-session token cost).

For each skill under skills/ it measures:
  - description : frontmatter `description` characters (listed in EVERY session)
  - SKILL.md    : bytes loaded whenever the skill triggers
  - references  : bytes of the largest single reference file (loaded on demand)

Exit 1 when any budget is exceeded. Stdlib only.
  python3 skills/skill_budget.py [--skills-dir DIR] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

MAX_DESCRIPTION_CHARS = 400
MAX_SKILL_MD_BYTES = 9_000
MAX_REFERENCE_BYTES = 16_000
APPROX_BYTES_PER_TOKEN = 4
# Known debt: skills allowed to exceed the default SKILL.md budget until trimmed.
SKILL_MD_ALLOWANCE = {"graduate-playground-project": 13_100}


def description_of(text: str) -> str:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return ""
    fm = m.group(1)
    d = re.search(r"^description:\s*(>-?|\|-?)?\s*\n?(.*?)(?=^\w[\w-]*:|\Z)", fm, re.S | re.M)
    return " ".join(d.group(2).split()) if d else ""


def measure(skill_md: Path) -> dict:
    text = skill_md.read_text(encoding="utf-8")
    refs = [f.stat().st_size for f in (skill_md.parent / "references").glob("*") if f.is_file()]
    return {
        "skill": skill_md.parent.name,
        "description_chars": len(description_of(text)),
        "skill_md_bytes": len(text.encode()),
        "max_reference_bytes": max(refs, default=0),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skills-dir", type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    rows = [measure(p) for p in sorted(args.skills_dir.glob("*/SKILL.md"))]
    over: list[str] = []
    for r in rows:
        if r["description_chars"] > MAX_DESCRIPTION_CHARS:
            over.append(f"{r['skill']}: description {r['description_chars']} > {MAX_DESCRIPTION_CHARS} chars")
        limit = SKILL_MD_ALLOWANCE.get(r["skill"], MAX_SKILL_MD_BYTES)
        if r["skill_md_bytes"] > limit:
            over.append(f"{r['skill']}: SKILL.md {r['skill_md_bytes']} > {limit} bytes")
        if r["max_reference_bytes"] > MAX_REFERENCE_BYTES:
            over.append(f"{r['skill']}: largest reference {r['max_reference_bytes']} > {MAX_REFERENCE_BYTES} bytes")

    if args.json:
        print(json.dumps({"skills": rows, "violations": over}, indent=2))
    else:
        print(f"{'skill':32} {'desc':>6} {'SKILL.md':>9} {'~tokens':>8} {'max ref':>8}")
        for r in rows:
            toks = r["skill_md_bytes"] // APPROX_BYTES_PER_TOKEN
            print(f"{r['skill']:32} {r['description_chars']:>6} {r['skill_md_bytes']:>9} {toks:>8} {r['max_reference_bytes']:>8}")
        for o in over:
            print(f"OVER BUDGET: {o}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
