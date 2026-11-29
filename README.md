# AI Engineering Agents & Skills Repository

Monorepo housing Google ADK agents under `agents/` and reusable Antigravity / ADK skills under `skills/`.

## Repository Layout

```text
<repo-root>/
├── .github/workflows/
│   └── sdd-pr-review.yml                      # Reusable workflow_call for SDD PR Reviewer
├── agents/                                    # Incubating Google ADK agents
│   └── sdd-pr-reviewer/                       # Single-shot SDD Staff PR Reviewer + ADK agent
│       ├── pyproject.toml
│       ├── README.md
│       ├── scripts/sync_secrets.sh            # Sync reviewer secrets into personal repos
│       ├── specs/01_sdd_pr_reviewer.md
│       ├── src/sdd_pr_reviewer/
│       └── tests/
├── skills/
│   ├── install_skills.py                      # Cross-platform symlink installer for all skills under skills/
│   ├── github-bot-identity/                   # Per-agent GitHub App bots + `gh-bot` token wrapper
│   │   ├── SKILL.md
│   │   └── scripts/                           # create_app.py (manifest flow), gh-bot
│   ├── graduate-playground-project/           # Graduate a playground subdirectory into a standalone repo
│   │   ├── SKILL.md
│   │   └── references/
│   ├── mermaid-diagrams/                      # Obsidian Violet (purple/black/grey) Staff-grade Mermaid diagrams
│   │   ├── SKILL.md
│   │   ├── references/
│   │   └── scripts/validate_mermaid.py
│   ├── spec-driven-development/               # Language-agnostic SDD coach & Staff diff review
│   │   ├── SKILL.md
│   │   └── references/
│   └── spec-driven-implementation/            # Staff-style chunked implementation of Approved SDD specs
│       ├── SKILL.md
│       └── references/chunk_playbook.md
└── README.md
```

## Available Agents & Skills

| Type | Name | Docs | Description |
| :--- | :--- | :--- | :--- |
| `2026-11-28` | **SDD reviewer GitHub App & advisory PR reviews** | `sdd-pr-reviewer` now submits one native PR review per commit (inline comments, incremental delta re-reviews) as an optional reviewer GitHub App, with a required `--preset` (`ai-agent` for coding-agent bots, minimal `sdd-reviewer` for the CI reviewer) in `github-bot-identity/create_app.py` and a secret-sync script for personal repos. The CI exit-code gate and `override-high` were removed (advisory only). |
| `2026-11-28` | **SDD PR Reviewer setup guide** | Added onboarding instructions to `agents/sdd-pr-reviewer/README.md` and linked them from the root README; the caller example now targets the incubating repository and grants `pull-requests: write`. |
| **Agent** | [sdd-pr-reviewer](./agents/sdd-pr-reviewer/README.md) | [01_sdd_pr_reviewer.md](./agents/sdd-pr-reviewer/specs/01_sdd_pr_reviewer.md) | Dual-entrypoint SDD Staff PR Reviewer: zero-token missing-spec gate, deterministic pre-checks, composable stack profiles (`sdd-core`, `terraform-terragrunt`, `java`, `python`), single-shot Gemini Developer API evaluator, advisory native PR reviews (inline comments, one review per commit, incremental delta re-reviews) posted as the reviewer GitHub App bot, reusable GitHub Actions workflow, and thin Google ADK agent. |
| **Skill** | [graduate-playground-project](./skills/graduate-playground-project/SKILL.md) | [graduation_checklist.md](./skills/graduate-playground-project/references/graduation_checklist.md) | End-to-end runbook for graduating a playground monorepo directory into a standalone repository: coupling/secret audit, `git subtree split` (or fresh init), CI/path decoupling, standalone `README.md` & `.gitignore`, local verification, optional `gh repo create`, and gated playground cleanup. |
| **Skill** | [github-bot-identity](./skills/github-bot-identity/SKILL.md) | [gh-bot](./skills/github-bot-identity/scripts/gh-bot) | Per-agent GitHub App bot identities (`x-ruiz-claude[bot]`, `x-ruiz-agy[bot]`, CI reviewer `x-ruiz-sdd-reviewer[bot]`): one-click manifest-flow App creation with a required permission preset (`ai-agent` or minimal `sdd-reviewer`), plus a stdlib `gh-bot` wrapper that mints short-lived installation tokens so agents open PRs and comment as themselves. See [Setting Up GitHub Bot Identities](#setting-up-github-bot-identities). |
| **Skill** | [mermaid-diagrams](./skills/mermaid-diagrams/SKILL.md) | [theme_system.md](./skills/mermaid-diagrams/references/theme_system.md) | Generates high-contrast, dark-mode Mermaid diagrams in an Obsidian Violet (purple, black, graphite grey) theme tailored for Senior–Staff engineering specs, RFCs, READMEs, and Obsidian notes, backed by a deterministic stdlib validator. |
| **Skill** | [spec-driven-development](./skills/spec-driven-development/SKILL.md) | [spec_template.md](./skills/spec-driven-development/references/spec_template.md) | Language-agnostic Spec-Driven Development coach: read-only repo survey, 1–2 round interview, implementation-free spec in `specs/`, and strict Staff Engineer `git diff` review. |
| **Skill** | [spec-driven-implementation](./skills/spec-driven-implementation/SKILL.md) | [chunk_playbook.md](./skills/spec-driven-implementation/references/chunk_playbook.md) | Staff-style development workflow for any repo containing SDD specs (`**/specs/*.md`): feature-branch setup, approved Chunk Plan, contract-altitude SDD spec update decisions, Obsidian Violet Mermaid maintenance, `README.md` feature & iteration changelog, independent rubric review, and automated PR creation for user review. |

### Using the SDD PR Reviewer in Another Repository

Add the reviewer to any repository you own (no GitHub organization needed): create the reviewer GitHub App once, sync its secrets with `agents/sdd-pr-reviewer/scripts/sync_secrets.sh`, add the `sdd-review` label, and add a thin caller workflow. It posts advisory PR reviews (inline comments, incremental re-reviews) as `x-ruiz-sdd-reviewer[bot]`. Follow the step-by-step guide: [Setup: Onboard a Repository](./agents/sdd-pr-reviewer/README.md#setup-onboard-a-repository).

## Graduated Projects

| Project | Standalone Repository | Graduated | Notes |
| :--- | :--- | :--- | :--- |
| `agents/obsidian-note-generator` (+ `skills/obsidian-note-generator`) | [x-ruiz/agent-obsidian-notes](https://github.com/x-ruiz/agent-obsidian-notes) | 2026-11-28 | Google ADK URL-driven Obsidian note & update-draft agent with bundled `obsidian-note-generator` skill and deterministic validator. |

## Installing Antigravity Skill Symlinks (macOS & Linux)

```bash
# List discovered skills and install status
python3 skills/install_skills.py --list

# Install all skills under skills/ into ~/.gemini/config/skills/ (Antigravity) and ~/.claude/skills/ (Claude Code)
python3 skills/install_skills.py --force

# Verify installed symlinks
python3 skills/install_skills.py --check
```

## Setting Up GitHub Bot Identities

Agents open PRs, comment, and reply to reviews as their own GitHub App bots instead of as you (see [`github-bot-identity`](./skills/github-bot-identity/SKILL.md)). Setup is one-time per bot and needs one browser click to create each App.

```bash
# 1. Put gh-bot on PATH
ln -sf "$(pwd)/skills/github-bot-identity/scripts/gh-bot" /opt/homebrew/bin/gh-bot

# 2. Create each App (opens your browser; click "Create GitHub App", then install it on your repos)
python3 skills/github-bot-identity/scripts/create_app.py --bot claude       --name x-ruiz-claude       --preset ai-agent
python3 skills/github-bot-identity/scripts/create_app.py --bot agy          --name x-ruiz-agy          --preset ai-agent
python3 skills/github-bot-identity/scripts/create_app.py --bot sdd-reviewer --name x-ruiz-sdd-reviewer --preset sdd-reviewer

# 3. Verify each bot can mint a token
gh-bot list
gh-bot claude whoami

# Use: prefix any GitHub write with the bot key (reads and `git push` stay as you)
gh-bot claude pr comment 12 --body "..."
```

| Preset | For | Permissions |
| :--- | :--- | :--- |
| `ai-agent` | Coding-agent bots (Claude Code, agy, future AI bots) | Metadata read · Contents, Pull requests, Issues write · Checks, Actions read |
| `sdd-reviewer` | [SDD PR Reviewer](./agents/sdd-pr-reviewer/README.md#setup-onboard-a-repository) CI bot | Metadata read · Contents read · Pull requests write |

- Credentials (App ID + private key) live only in `~/.config/gh-bot/<bot>/` (key mode `600`) and are never committed. Webhooks are off.
- **Adding a new AI bot:** run `create_app.py` with a new `--bot` key and `--preset ai-agent`, install it, then have that agent prefix GitHub writes with `gh-bot <key>`.
- The reviewer bot is used from CI rather than locally: sync its secrets with `agents/sdd-pr-reviewer/scripts/sync_secrets.sh`.

## Adding a New Skill or Agent

- **New skill:** Create `skills/<skill-name>/SKILL.md` (plus optional `references/`, `scripts/`, `assets/`), then run `python3 skills/install_skills.py --force`.
- **New agent:** Create `agents/<agent-name>/` with its own `pyproject.toml` and ADK package, loading any shared skills from `skills/<skill-name>/`.

## Changelog

| Date | Change | Scope / Details |
| :--- | :--- | :--- |
| `2026-11-28` | **Document `github-bot-identity` setup** | Added the skill to the repository layout, refreshed its catalog entry (presets, reviewer bot), and added a **Setting Up GitHub Bot Identities** section with the PATH, App creation, verification steps, and preset permission table. |
| `2026-11-28` | **Add `github-bot-identity` skill** | Agents write to GitHub as their own App bots via `gh-bot <key>`; `spec-driven-development` / `spec-driven-implementation` now open PRs and reply to reviews as the bot, while `git push` stays as the user. |
| `2026-11-28` | **Dynamic reusable workflow checkout** | Updated `.github/workflows/sdd-pr-review.yml` to check out `${{ job.workflow_repository }}` at `${{ job.workflow_sha }}` so callers work during incubation and after graduation. |
| `2026-11-28` | **Add `sdd-pr-reviewer` agent & CI gate** | Implemented `agents/sdd-pr-reviewer` and reusable `.github/workflows/sdd-pr-review.yml` per `Spec 01` (shallow spec gate, composable stack profiles, single-shot Gemini evaluator, sticky PR comment, and thin ADK agent). |
