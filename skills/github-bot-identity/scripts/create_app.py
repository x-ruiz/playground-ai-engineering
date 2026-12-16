#!/usr/bin/env python3
"""Create a GitHub App bot identity via GitHub's App Manifest flow (one browser click).

Usage:
    python3 create_app.py --bot claude --name x-ruiz-claude --preset ai-agent [--owner x-ruiz]
    python3 create_app.py --bot sdd-reviewer --name x-ruiz-sdd-reviewer --preset sdd-reviewer
    python3 create_app.py --bot promotion --name x-ruiz-promotion --preset promotion

What happens:
  1. A throwaway server starts on 127.0.0.1 and opens your browser to a page that
     auto-submits the App manifest to github.com/settings/apps/new.
  2. You click "Create GitHub App for <owner>" on GitHub.
  3. GitHub redirects back with a one-time code; this script exchanges it for the
     App's id + private key and stores them in ~/.config/gh-bot/<bot>/ (chmod 600).
  4. Your browser is sent to the App's install page: pick the repos it may act on.

Afterwards: `gh-bot <bot> whoami`.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import secrets
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

CONFIG_ROOT = Path(os.environ.get("GH_BOT_CONFIG", Path.home() / ".config" / "gh-bot"))

AGENT_PERMISSIONS = {
    "metadata": "read",
    "contents": "write",        # create branches/files via API when needed
    "pull_requests": "write",   # open/edit PRs, review comments & replies
    "issues": "write",          # PR timeline comments (`gh pr comment`)
    "checks": "read",
    "actions": "write",         # read CI runs/logs and dispatch workflows (`gh run view`, `gh workflow run`)
}

# Minimal permissions for the SDD PR Reviewer CI bot (Spec 01 §4.5): read code, submit PR reviews.
SDD_REVIEWER_PERMISSIONS = {
    "metadata": "read",
    "contents": "read",
    "pull_requests": "write",
}

# CI promotion bot: workflows mint its token (actions/create-github-app-token) to push release
# branches/tags and open Promotion PRs that, unlike GITHUB_TOKEN PRs, trigger pull_request CI.
PROMOTION_PERMISSIONS = {
    "metadata": "read",
    "contents": "write",
    "pull_requests": "write",
}

PRESETS = {
    "ai-agent": (AGENT_PERMISSIONS, "AI agent bot identity ({name}) used by local coding agents to act on PRs."),
    "sdd-reviewer": (SDD_REVIEWER_PERMISSIONS, "SDD PR Reviewer bot ({name}) that submits advisory PR reviews from CI."),
    "promotion": (PROMOTION_PERMISSIONS, "CI promotion bot ({name}) that opens release Promotion PRs from GitHub Actions."),
}


def build_manifest(name: str, owner: str, redirect: str, preset: str) -> dict:
    permissions, description = PRESETS[preset]
    return {
        "name": name,
        "url": f"https://github.com/{owner}",
        "description": description.format(name=name),
        "redirect_url": redirect,
        "public": False,
        "hook_attributes": {"url": "https://example.com/unused", "active": False},
        "default_permissions": permissions,
        "default_events": [],
    }


def exchange(code: str) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com/app-manifests/{urllib.parse.quote(code)}/conversions",
        method="POST",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "gh-bot-create-app"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def save(bot: str, owner: str, app: dict) -> Path:
    bot_dir = CONFIG_ROOT / bot
    bot_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(bot_dir, 0o700)
    key = bot_dir / "private-key.pem"
    fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(app["pem"])
    cfg = {"app_id": app["id"], "slug": app["slug"], "client_id": app.get("client_id"),
           "owner": owner, "html_url": app.get("html_url")}
    (bot_dir / "app.json").write_text(json.dumps(cfg, indent=2) + "\n")
    return bot_dir


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bot", required=True, help="short local name, e.g. claude or agy")
    ap.add_argument("--name", required=True, help="GitHub App name, e.g. x-ruiz-claude")
    ap.add_argument("--owner", default="x-ruiz", help="GitHub user that owns the App")
    ap.add_argument("--preset", choices=sorted(PRESETS), required=True,
                    help="permission set: 'ai-agent' (Claude/agy-style coding bots), minimal 'sdd-reviewer' (CI reviewer), or 'promotion' (CI Promotion PRs)")
    ap.add_argument("--no-browser", action="store_true", help="print the URL instead of opening it")
    args = ap.parse_args()

    if (CONFIG_ROOT / args.bot / "app.json").exists():
        sys.exit(f"bot '{args.bot}' already configured at {CONFIG_ROOT / args.bot}; remove it first to recreate.")

    state = secrets.token_urlsafe(16)
    result: dict = {}
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # keep the terminal quiet
            pass

        def _send(self, body: str, status: int = 200) -> None:
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            url = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(url.query)
            if url.path == "/":
                manifest = json.dumps(build_manifest(args.name, args.owner, f"{base}/callback", args.preset))
                self._send(
                    "<!doctype html><title>Create GitHub App</title>"
                    f"<form id=f method=post action='https://github.com/settings/apps/new?state={state}'>"
                    f"<input type=hidden name=manifest value='{html.escape(manifest, quote=True)}'>"
                    f"<p>Redirecting to GitHub to create <b>{html.escape(args.name)}</b>…</p>"
                    "<button>Continue</button></form><script>document.getElementById('f').submit()</script>"
                )
            elif url.path == "/callback":
                if q.get("state", [""])[0] != state or "code" not in q:
                    self._send("<p>State mismatch or missing code.</p>", 400)
                    return
                try:
                    app = exchange(q["code"][0])
                except urllib.error.HTTPError as e:
                    self._send(f"<p>Exchange failed: HTTP {e.code}</p>", 500)
                    result["error"] = f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
                    done.set()
                    return
                result["dir"] = save(args.bot, args.owner, app)
                result["install"] = f"https://github.com/apps/{app['slug']}/installations/new"
                result["slug"] = app["slug"]
                self.send_response(302)
                self.send_header("Location", result["install"])
                self.end_headers()
                done.set()
            else:
                self._send("not found", 404)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    base = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Open {base}/ to create the '{args.name}' GitHub App (waiting up to 10 min)…", flush=True)
    if not args.no_browser:
        webbrowser.open(f"{base}/")
    if not done.wait(timeout=600):
        server.shutdown()
        sys.exit("timed out waiting for GitHub redirect")
    server.shutdown()
    if "error" in result:
        sys.exit(f"manifest exchange failed: {result['error']}")
    print(f"Created {result['slug']}[bot]; credentials saved to {result['dir']}")
    print(f"Install it on your repos: {result['install']}")


if __name__ == "__main__":
    main()
