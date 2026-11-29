---
name: github-bot-identity
description: >-
  Act on GitHub pull requests, issues, and comments as the agent's own GitHub App bot
  (`x-ruiz-claude[bot]` for Claude Code, `x-ruiz-agy[bot]` for Antigravity/agy) instead of
  as the human user, via the `gh-bot` wrapper around `gh`. Use whenever an agent opens or
  edits a PR, posts PR/issue comments, replies to review threads, or otherwise writes to
  GitHub through `gh`/`gh api`; also use to create or repair a bot identity.
---

# GitHub Bot Identity

Agents write to GitHub as their **own bot**, so the user can tell agent activity apart from
their own and can approve agent-authored PRs.

| Agent | Bot key | Shows on GitHub as |
|---|---|---|
| Claude Code | `claude` | `x-ruiz-claude[bot]` |
| Antigravity (`agy`) | `agy` | `x-ruiz-agy[bot]` |

Use **your own** bot key. Never post as another agent's bot.

## Rules

1. **GitHub writes go through `gh-bot <key>`.** Prefix any `gh` command that creates or changes something on GitHub:
   ```bash
   gh-bot claude pr create --base main --head feat/x --title "..." --body-file body.md
   gh-bot claude pr edit 12 --body-file body.md
   gh-bot claude pr comment 12 --body "..."
   gh-bot claude api repos/<owner>/<repo>/pulls/12/comments/<id>/replies -f body="..."
   ```
2. **Reads can stay on plain `gh`.** `gh pr view`, `gh api` GETs, `gh run view`, and `gh event listen` may keep using the user's login (the bot works too).
3. **`git push` stays as the user** over their existing SSH remote. Commits keep the user's author plus the agent's `Co-Authored-By` trailer. Don't rewrite remotes to use the bot token.
4. **If `gh-bot` fails** (bot not configured, app not installed on the repo, or `gh-bot` not on PATH), don't silently fall back to the user's identity for writes. Report the one-line error and ask whether to post as the user this once or fix the bot first (see Setup).
5. **Never print, log, or commit tokens or keys.** `gh-bot <key> token` is only for piping into another command.

## How it works

`gh-bot` (`scripts/gh-bot`, symlinked onto PATH) signs a 9-minute JWT with the App's private key (via `openssl`), exchanges it for a 1-hour installation token, caches that token in `~/.config/gh-bot/<key>/token.json` (mode 600), and `exec`s `gh` with `GH_TOKEN` set. It uses only the Python standard library and `openssl`.

```text
gh-bot <key> <gh args…>   run gh as the bot
gh-bot <key> whoami       verify key + installation, print bot login
gh-bot <key> token        print a fresh installation token
gh-bot list               list configured bots
```

## Setup / repair (one-time, per bot)

```bash
# 1. Put gh-bot on PATH (both agents' shells see /opt/homebrew/bin)
ln -sf "$(pwd)/skills/github-bot-identity/scripts/gh-bot" /opt/homebrew/bin/gh-bot

# 2. Create the App (opens the browser; the user clicks "Create GitHub App")
python3 skills/github-bot-identity/scripts/create_app.py --bot claude --name x-ruiz-claude --preset ai-agent
python3 skills/github-bot-identity/scripts/create_app.py --bot agy    --name x-ruiz-agy    --preset ai-agent
# CI-only SDD PR Reviewer bot (minimal perms: metadata/contents read, pull requests write)
python3 skills/github-bot-identity/scripts/create_app.py --bot sdd-reviewer --name x-ruiz-sdd-reviewer --preset sdd-reviewer
# CI promotion bot (metadata read, contents + pull requests write); credentials are synced to CI repos by platform_gcp_org_bootstrap
python3 skills/github-bot-identity/scripts/create_app.py --bot promotion --name x-ruiz-promotion --preset promotion

# 3. On the install page that opens, choose the repos the bot may act on, then verify
gh-bot claude whoami && gh-bot agy whoami
```

App permissions: Metadata (read), Contents, Pull requests, Issues, and Actions (write: Actions write lets agents dispatch workflows with `gh-bot <key> workflow run`), Checks (read). Webhooks are off. Credentials are stored only in `~/.config/gh-bot/<key>/` and are never committed.
