#!/usr/bin/env python3
"""Daily checklist for x-ruiz: morning sync + evening close-out.

One pinned GitHub issue (label `daily-checklist`) holds a task list of every open PR
and every unchecked `- [ ]` TODO in open PR/issue bodies across the owner's repos.
You tick items during the day; the evening close-out propagates ticked TODOs back
to their source PR/issue bodies.

Subcommands (all GitHub access is REST via `gh api`; GraphQL is not used):
    sync               rebuild the checklist issue body (morning routine)
    close [--apply]    plan (default, dry run) or apply closing ticked TODOs at the source
    local [--root D]   read-only sweep of local repos for loose ends (evening skill)

Writes go through --gh-write (default: same as --gh). Locally use
`--gh-write "gh-bot claude"` so edits are made as the agent's bot.
Stdlib only; requires the `gh` CLI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

OWNER = "x-ruiz"
CHECKLIST_REPO = f"{OWNER}/playground-ai-engineering"
LABEL = "daily-checklist"
STALE_DAYS = 14
MARKER = "<!-- daily-checklist -->"

TASK_RE = re.compile(r"^(\s*[-*]\s+\[)( |x|X)(\]\s+)(.*)$")
ID_RE = re.compile(r"<!--\s*((?:pr|todo):\S+)\s*-->")

GH_READ: list[str] = ["gh"]
GH_WRITE: list[str] = ["gh"]


# ---------- GitHub REST helpers ----------

def gh_api(path: str, *, method: str = "GET", fields: dict | None = None, write: bool = False):
    cmd = [*(GH_WRITE if write else GH_READ), "api", "-X", method, path]
    stdin = None
    if fields is not None:
        cmd += ["--input", "-"]
        stdin = json.dumps(fields)
    res = subprocess.run(cmd, input=stdin, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"gh api {method} {path} failed: {res.stderr.strip()[:300]}")
    return json.loads(res.stdout) if res.stdout.strip() else None


def search(kind: str) -> list[dict]:
    items, page = [], 1
    while True:
        q = f"user:{OWNER} state:open is:{kind} archived:false"
        data = gh_api(f"search/issues?q={_q(q)}&per_page=100&page={page}")
        items += data["items"]
        if len(data["items"]) < 100 or page >= 5:
            return items
        page += 1


def _q(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="")


def repo_of(item: dict) -> str:
    return item["repository_url"].split("/repos/", 1)[1]


# ---------- parsing ----------

def norm(text: str) -> str:
    return re.sub(r"\s+", " ", ID_RE.sub("", text)).strip()


def todo_hash(text: str) -> str:
    return hashlib.sha1(norm(text).encode()).hexdigest()[:8]


def unchecked_tasks(body: str | None) -> list[str]:
    out, fenced = [], False
    for line in (body or "").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        m = TASK_RE.match(line)
        if m and not fenced and m.group(2) == " ":
            out.append(m.group(4).strip())
    return out


def checklist_state(body: str | None) -> dict[str, bool]:
    state = {}
    for line in (body or "").splitlines():
        m, i = TASK_RE.match(line), ID_RE.search(line)
        if m and i:
            state[i.group(1)] = m.group(2).lower() == "x"
    return state


def days_since(ts: str) -> int:
    t = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - t).days


# ---------- checklist issue ----------

def find_checklist(create: bool) -> dict | None:
    found = gh_api(f"repos/{CHECKLIST_REPO}/issues?labels={LABEL}&state=open&per_page=5")
    if found:
        return found[0]
    if not create:
        return None
    return gh_api(f"repos/{CHECKLIST_REPO}/issues", method="POST", write=True,
                  fields={"title": "📋 Daily checklist", "labels": [LABEL], "body": MARKER})


def review_summary(repo: str, num: int) -> str:
    try:
        reviews = gh_api(f"repos/{repo}/pulls/{num}/reviews?per_page=100")
    except RuntimeError:
        return ""
    latest: dict[str, str] = {}
    for r in reviews:
        if r["state"] in {"APPROVED", "CHANGES_REQUESTED"}:
            latest[r["user"]["login"]] = r["state"]
    if "CHANGES_REQUESTED" in latest.values():
        return "changes requested"
    if "APPROVED" in latest.values():
        return "approved"
    return "awaiting review"


def build_body(prev: dict[str, bool], checklist_num: int | None) -> tuple[str, dict]:
    prs = search("pr")
    issues = [i for i in search("issue") if i["number"] != checklist_num or repo_of(i) != CHECKLIST_REPO]
    lines_pr: dict[str, list[str]] = {}
    todo_groups: dict[str, list[str]] = {}
    n_todo = 0

    def box(item_id: str) -> str:
        return "x" if prev.get(item_id) else " "

    for p in sorted(prs, key=lambda x: x["updated_at"]):
        repo, num = repo_of(p), p["number"]
        pid = f"pr:{repo}#{num}"
        bits = [p["user"]["login"], f"{days_since(p['created_at'])}d open"]
        if p.get("draft"):
            bits.append("draft")
        status = review_summary(repo, num)
        if status:
            bits.append(status)
        stale = days_since(p["updated_at"])
        if stale > STALE_DAYS:
            bits.append(f"**stale {stale}d**")
        lines_pr.setdefault(repo, []).append(
            f"- [{box(pid)}] [#{num}]({p['html_url']}) {p['title']} · {' · '.join(bits)} <!-- {pid} -->")

    for it in sorted(prs + issues, key=lambda x: (repo_of(x), x["number"])):
        tasks = unchecked_tasks(it.get("body"))
        if not tasks:
            continue
        repo, num = repo_of(it), it["number"]
        kind = "PR" if "pull_request" in it else "issue"
        stale = days_since(it["updated_at"])
        head = f"#### {repo} · {kind} [#{num}]({it['html_url']}) {it['title']}" + (
            f" · **stale {stale}d**" if stale > STALE_DAYS else "")
        seen: set[str] = set()
        rows = []
        for t in tasks:
            tid = f"todo:{repo}#{num}:{todo_hash(t)}"
            if tid in seen:
                continue
            seen.add(tid)
            rows.append(f"- [{box(tid)}] {norm(t)} <!-- {tid} -->")
        n_todo += len(rows)
        todo_groups[head] = rows

    repos = {r for r in lines_pr} | {h.split(" ")[1] for h in todo_groups}
    today = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
    out = [MARKER, f"## 📋 Daily checklist · {today}", "",
           "_Rebuilt each morning. Tick what you finish today, then run the `good-evening` skill to close it out._", "",
           f"**{len(prs)} open PR(s) · {n_todo} open TODO(s) across {len(repos)} repo(s)**", ""]
    if lines_pr:
        out += ["### Open PRs", "_Tick a PR once you've handled it today (reviewed, merged, or unblocked)._", ""]
        for repo in sorted(lines_pr):
            out += [f"#### {repo}", *lines_pr[repo], ""]
    if todo_groups:
        out += ["### Open TODOs", "_Ticking one checks it off in its source PR/issue at close-out._", ""]
        for head, rows in todo_groups.items():
            out += [head, *rows, ""]
    if not lines_pr and not todo_groups:
        out += ["Nothing open. 🎉"]
    return "\n".join(out).rstrip() + "\n", {"prs": len(prs), "todos": n_todo, "repos": len(repos)}


def cmd_sync(_: argparse.Namespace) -> None:
    issue = find_checklist(create=True)
    body, counts = build_body(checklist_state(issue.get("body")), issue["number"])
    gh_api(f"repos/{CHECKLIST_REPO}/issues/{issue['number']}", method="PATCH", write=True, fields={"body": body})
    print(json.dumps({"issue": issue["html_url"], **counts}))


# ---------- evening close-out ----------

def cmd_close(args: argparse.Namespace) -> None:
    issue = find_checklist(create=False)
    if not issue:
        sys.exit("no open checklist issue found (label daily-checklist)")
    state = checklist_state(issue["body"])
    ticked = [i for i, done in state.items() if done]
    plan = {"issue": issue["html_url"], "todos_closed": [], "todos_missing": [], "prs_handled": [],
            "still_open_todos": sum(1 for i, d in state.items() if not d and i.startswith("todo:")),
            "still_open_prs": sum(1 for i, d in state.items() if not d and i.startswith("pr:"))}

    by_source: dict[str, list[str]] = {}
    for tid in (t for t in ticked if t.startswith("todo:")):
        src, h = tid[5:].rsplit(":", 1)
        by_source.setdefault(src, []).append(h)

    for src, hashes in by_source.items():
        repo, num = src.split("#")
        it = gh_api(f"repos/{repo}/issues/{num}")
        lines, changed = (it.get("body") or "").splitlines(), []
        for idx, line in enumerate(lines):
            m = TASK_RE.match(line)
            if m and m.group(2) == " " and todo_hash(m.group(4)) in hashes:
                lines[idx] = f"{m.group(1)}x{m.group(3)}{m.group(4)}"
                changed.append(todo_hash(m.group(4)))
                plan["todos_closed"].append({"source": it["html_url"], "text": norm(m.group(4))})
        for h in set(hashes) - set(changed):
            plan["todos_missing"].append({"source": it["html_url"], "id": h,
                                          "why": "already checked or text edited at source"})
        if changed and args.apply:
            gh_api(f"repos/{repo}/issues/{num}", method="PATCH", write=True, fields={"body": "\n".join(lines)})

    for pid in (t for t in ticked if t.startswith("pr:")):
        repo, num = pid[3:].split("#")
        pr = gh_api(f"repos/{repo}/pulls/{num}")
        plan["prs_handled"].append({"pr": pr["html_url"], "title": pr["title"],
                                    "state": "merged" if pr.get("merged") else pr["state"]})

    plan["applied"] = bool(args.apply)
    print(json.dumps(plan, indent=2))


# ---------- local sweep ----------

class GitTimeout(Exception):
    pass


def git(repo: Path, *a: str, timeout: int = 15) -> str:
    try:
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True,
                              timeout=timeout).stdout.strip()
    except subprocess.TimeoutExpired as e:
        raise GitTimeout(repo.name) from e


def cmd_local(args: argparse.Namespace) -> None:
    root = Path(args.root).expanduser()
    report = []
    for repo in sorted(p.parent for p in root.glob("*/.git")):
        try:
            entry = sweep_repo(repo)
        except GitTimeout:
            entry = {"repo": repo.name, "skipped": "git timed out (repo may be offloaded to iCloud or locked)"}
        if entry:
            report.append(entry)
    print(json.dumps(report, indent=2))


def sweep_repo(repo: Path) -> dict | None:
    dirty = [l for l in git(repo, "status", "--porcelain").splitlines() if l]
    branch = git(repo, "branch", "--show-current") or "(detached)"
    ahead = git(repo, "rev-list", "--count", "@{u}..HEAD") if git(repo, "rev-parse", "--abbrev-ref", "@{u}") else ""
    no_upstream = [b for b in git(repo, "for-each-ref", "--format=%(refname:short) %(upstream)", "refs/heads").splitlines()
                   if len(b.split()) == 1]
    stashes = [s for s in git(repo, "stash", "list").splitlines() if s]
    last = git(repo, "log", "-1", "--format=%ct")
    entry = {"repo": repo.name, "branch": branch,
             "days_since_last_commit": int((datetime.now().timestamp() - int(last)) // 86400) if last else None}
    if dirty:
        entry["uncommitted_files"] = len(dirty)
    if ahead and ahead != "0":
        entry["unpushed_commits"] = int(ahead)
    if no_upstream:
        entry["local_only_branches"] = [b.split()[0] for b in no_upstream]
    if stashes:
        entry["stashes"] = stashes
    return entry if len(entry) > 3 else None


def main() -> None:
    global GH_READ, GH_WRITE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gh", default="gh", help="command used for reads (default: gh)")
    ap.add_argument("--gh-write", default=None, help='command used for writes, e.g. "gh-bot claude"')
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync").set_defaults(fn=cmd_sync)
    c = sub.add_parser("close")
    c.add_argument("--apply", action="store_true", help="actually edit source PR/issue bodies")
    c.set_defaults(fn=cmd_close)
    loc = sub.add_parser("local")
    loc.add_argument("--root", default="~/Documents/repositories/x-ruiz")
    loc.set_defaults(fn=cmd_local)
    args = ap.parse_args()
    GH_READ = shlex.split(args.gh)
    GH_WRITE = shlex.split(args.gh_write or args.gh)
    args.fn(args)


if __name__ == "__main__":
    main()
