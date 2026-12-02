#!/usr/bin/env python3
"""SDD-shaped GitHub issues: find-dupes, create, pickup, link-spec (Spec 01).

Reads use plain `gh`; every write goes through `gh-bot <bot>` and never falls
back to the user's identity. Stdlib only. Exit codes: 0 ok, 1 usage, 2 GitHub/gh-bot failure.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TYPES = {"enhancement", "bug", "documentation"}
REQUIRED = ["title", "type", "goal", "context", "non_goals", "spec_impact"]
SDD_LABEL = "sdd"
MARKER = "<!-- sdd-spec-pr: {url} -->"
MARKER_RE = re.compile(r"<!-- sdd-spec-pr: (\S+) -->")


class UsageError(Exception):
    pass


class GhError(Exception):
    pass


def run(cmd: list[str], stdin: str | None = None) -> str:
    """Run a command, returning stdout; raise GhError on failure or missing binary."""
    if shutil.which(cmd[0]) is None:
        raise GhError(f"{cmd[0]} not found on PATH")
    p = subprocess.run(cmd, input=stdin, capture_output=True, text=True)
    if p.returncode != 0:
        raise GhError((p.stderr or p.stdout).strip() or f"{cmd[0]} failed")
    return p.stdout


def load_brief(path: str) -> dict:
    try:
        brief = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise UsageError(f"cannot read brief {path}: {e}")
    for field in REQUIRED:
        if not brief.get(field):
            raise UsageError(f"brief is missing required field: {field}")
    if brief["type"] not in TYPES:
        raise UsageError(f"brief type must be one of {sorted(TYPES)}")
    return brief


def bullets(items) -> str:
    return "\n".join(f"- {i}" for i in items)


def render_body(brief: dict) -> str:
    parts = [
        ("Goal", brief["goal"]),
        ("Context", brief["context"]),
        ("Non-Goals", bullets(brief["non_goals"])),
        ("Spec Impact", brief["spec_impact"]),
    ]
    if brief.get("requirement_hints"):
        parts.append(("Requirement Hints", bullets(brief["requirement_hints"])))
    if brief.get("acceptance_hints"):
        parts.append(("Acceptance Hints", bullets(brief["acceptance_hints"])))
    if brief.get("related"):
        parts.append(("Related", bullets(brief["related"])))
    return "\n\n".join(f"## {h}\n{b}" for h, b in parts) + "\n"


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def score(brief: dict, issue: dict) -> float:
    a = tokens(brief["title"] + " " + brief.get("goal", ""))
    b = tokens(issue["title"] + " " + (issue.get("body") or ""))
    return len(a & b) / len(a) if a else 0.0


def find_dupes(repo: str, brief: dict, limit: int = 5) -> list[dict]:
    out = run(["gh", "issue", "list", "--repo", repo, "--state", "open", "--limit", "100",
               "--json", "number,title,url,body"])
    ranked = [
        {"number": i["number"], "title": i["title"], "url": i["url"], "score": round(score(brief, i), 2)}
        for i in json.loads(out)
    ]
    ranked = [r for r in ranked if r["score"] > 0]
    return sorted(ranked, key=lambda r: -r["score"])[:limit]


def ensure_label(repo: str, bot: str) -> bool:
    try:
        run(["gh-bot", bot, "label", "create", SDD_LABEL, "--repo", repo, "--force",
             "--description", "Tracked through spec-driven development", "--color", "7C3AED"])
        return True
    except GhError:
        return False


def create(repo: str, bot: str, brief: dict) -> str:
    labeled = ensure_label(repo, bot)
    cmd = ["gh-bot", bot, "issue", "create", "--repo", repo, "--title", brief["title"],
           "--body-file", "-", "--label", brief["type"]]
    if labeled:
        cmd += ["--label", SDD_LABEL]
    else:
        print(f"warning: could not create the '{SDD_LABEL}' label; issue created without it", file=sys.stderr)
    return run(cmd, stdin=render_body(brief)).strip().splitlines()[-1]


def view(repo: str, number: int) -> dict:
    return json.loads(run(["gh", "issue", "view", str(number), "--repo", repo,
                           "--json", "number,title,body,state,url,comments"]))


def linked_spec_prs(issue: dict) -> list[str]:
    return [m for c in issue.get("comments", []) for m in MARKER_RE.findall(c.get("body", ""))]


def open_linked_pr(urls: list[str]) -> str | None:
    for url in urls:
        try:
            state = json.loads(run(["gh", "pr", "view", url, "--json", "state"]))["state"]
        except GhError:
            continue
        if state == "OPEN":
            return url
    return None


def pickup(repo: str, number: int, confirm_closed: bool) -> str:
    issue = view(repo, number)
    existing = open_linked_pr(linked_spec_prs(issue))
    if existing:
        return f"Issue #{number} already has an open spec PR: {existing}\nReview that instead of starting a new spec.\n"
    if issue["state"] != "OPEN" and not confirm_closed:
        raise UsageError(f"issue #{number} is closed; re-run with --confirm-closed to proceed")
    body = issue.get("body") or ""
    return (f"# Spec brief from issue #{number}: {issue['title']}\n\n{body.strip()}\n\n"
            f"Tracking Issue: #{number} ({issue['url']})\n"
            f"Spec PR body must include `Refs #{number}`; the implementation PR uses `Closes #{number}`.\n")


def link_spec(repo: str, bot: str, number: int, pr: str) -> str:
    if pr in linked_spec_prs(view(repo, number)):
        return f"already linked: {pr}"
    body = f"Spec PR: {pr}\n{MARKER.format(url=pr)}"
    run(["gh-bot", bot, "issue", "comment", str(number), "--repo", repo, "--body", body])
    return f"linked: {pr}"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("find-dupes", "create", "pickup", "link-spec"):
        sp = sub.add_parser(name)
        sp.add_argument("--repo", required=True, help="owner/name; never inferred")
        if name in ("create", "link-spec"):
            sp.add_argument("--bot", required=True, help="gh-bot identity key")
        if name in ("find-dupes", "create"):
            sp.add_argument("--brief", required=True, help="path to JSON brief")
        if name in ("pickup", "link-spec"):
            sp.add_argument("--issue", required=True, type=int)
        if name == "link-spec":
            sp.add_argument("--pr", required=True)
        if name == "pickup":
            sp.add_argument("--confirm-closed", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as e:
        return 1 if e.code else 0
    try:
        if args.cmd == "find-dupes":
            print(json.dumps(find_dupes(args.repo, load_brief(args.brief)), indent=2))
        elif args.cmd == "create":
            print(create(args.repo, args.bot, load_brief(args.brief)))
        elif args.cmd == "pickup":
            print(pickup(args.repo, args.issue, args.confirm_closed), end="")
        else:
            print(link_spec(args.repo, args.bot, args.issue, args.pr))
    except UsageError as e:
        print(f"issues.py: {e}", file=sys.stderr)
        return 1
    except GhError as e:
        print(f"issues.py: {e}. Check the gh-bot setup (skills/github-bot-identity/README.md).", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
