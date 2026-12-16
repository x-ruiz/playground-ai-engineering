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
│       ├── specs/01_sdd_pr_reviewer.md
│       ├── src/sdd_pr_reviewer/
│       └── tests/
├── AGENTS.md                                  # Repo conventions + commands for coding agents
├── skills/
│   ├── skill_budget.py                        # Per-skill size budget check (token proxy)
│   ├── install_skills.py                      # Cross-platform symlink installer for all skills under skills/
│   ├── github-bot-identity/                   # Per-agent GitHub App bots + `gh-bot` token wrapper
│   │   ├── README.md                          # Setup guide (PATH, App creation, presets)
│   │   ├── SKILL.md
│   │   └── scripts/                           # create_app.py (manifest flow), gh-bot
│   ├── graduate-playground-project/           # Graduate a playground subdirectory into a standalone repo
│   │   ├── SKILL.md
│   │   └── references/
│   ├── mermaid-diagrams/                      # Obsidian Violet (purple/black/grey) Staff-grade Mermaid diagrams
│   │   ├── SKILL.md
│   │   ├── references/
│   │   └── scripts/validate_mermaid.py
│   ├── gre-study-guide/                       # Root-cause analysis of missed GRE questions + test-day reference sheet
│   │   └── SKILL.md
│   ├── new-project/                           # Ask placement questions, then create a project in the x-ruiz multi-repo setup
│   │   └── SKILL.md
│   ├── sdd-reviewer-onboarding/               # Thin skill: run `sdd-pr-review onboard` plan -> confirm -> apply
│   │   └── SKILL.md
│   ├── spec-driven-development/               # Language-agnostic SDD coach & Staff diff review
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── scripts/check_spec.py              # Deterministic spec linter + living index
│   │   └── tests/
│   └── spec-driven-implementation/            # Staff-style chunked implementation of Approved SDD specs
│       ├── SKILL.md
│       ├── references/chunk_playbook.md
│       └── scripts/pr_watch.sh                # `gh event listen` watcher + macOS notify
└── README.md
```

## Available Agents & Skills

| Type | Name | Docs | Description |
| :--- | :--- | :--- | :--- |
| **Agent** | [sdd-pr-reviewer](./agents/sdd-pr-reviewer/README.md) | [01_sdd_pr_reviewer.md](./agents/sdd-pr-reviewer/specs/01_sdd_pr_reviewer.md) | Dual-entrypoint SDD Staff PR Reviewer: zero-token missing-spec gate, deterministic pre-checks, composable stack profiles (`sdd-core`, `terraform-terragrunt`, `java`, `python`), single-shot Gemini Developer API evaluator, advisory native PR reviews (inline comments, one review per commit, incremental delta re-reviews) posted as the reviewer GitHub App bot, reusable GitHub Actions workflow, and thin Google ADK agent. |
| **Skill** | [github-issues](./skills/github-issues/SKILL.md) | [01_github_issues.md](./skills/github-issues/specs/01_github_issues.md) | SDD-shaped GitHub issues created as the agent's bot after a duplicate check, plus an issue → spec brief pickup flow (`Refs #N` on the spec PR, `Closes #N` on the implementation PR). |
| **Skill** | [graduate-playground-project](./skills/graduate-playground-project/SKILL.md) | [graduation_checklist.md](./skills/graduate-playground-project/references/graduation_checklist.md) | End-to-end runbook for graduating a playground monorepo directory into a standalone repository: coupling/secret audit, `git subtree split` (or fresh init), CI/path decoupling, standalone `README.md` & `.gitignore`, local verification, optional `gh repo create`, and gated playground cleanup. |
| **Skill** | [github-bot-identity](./skills/github-bot-identity/SKILL.md) | [gh-bot](./skills/github-bot-identity/scripts/gh-bot) | Per-agent GitHub App bot identities (`x-ruiz-claude[bot]`, `x-ruiz-agy[bot]`, CI reviewer `x-ruiz-sdd-reviewer[bot]`, CI promotion `x-ruiz-promotion[bot]`): one-click manifest-flow App creation with a required permission preset (`ai-agent`, minimal `sdd-reviewer`, or CI `promotion`), plus a stdlib `gh-bot` wrapper that mints short-lived installation tokens so agents open PRs and comment as themselves. Setup: [skill README](./skills/github-bot-identity/README.md). |
| **Skill** | [mermaid-diagrams](./skills/mermaid-diagrams/SKILL.md) | [theme_system.md](./skills/mermaid-diagrams/references/theme_system.md) | Generates high-contrast, dark-mode Mermaid diagrams in an Obsidian Violet (purple, black, graphite grey) theme tailored for Senior–Staff engineering specs, RFCs, READMEs, and Obsidian notes, backed by a deterministic stdlib validator. |
| **Skill** | [gre-study-guide](./skills/gre-study-guide/SKILL.md) | [gre-study-tool Spec 18](https://github.com/x-ruiz/playground-software-engineering/blob/main/gre-study-tool/specs/18_study_guide.md) | Turns graded GRE questions and the learner's lessons into deep-cause entries and a one-page test-day sheet; the GRE tool coach tab loads it. |
| **Skill** | [new-project](./skills/new-project/SKILL.md) | [x-ruiz README](https://github.com/x-ruiz/x-ruiz#how-my-repos-are-organized) | For "create a project to do x" requests: asks stage/prefix, discipline, name, stack, remote and SDD questions, then creates the project inside the right playground or as a standalone repo, following the multi-repo setup. |
| **Skill** | [sdd-reviewer-onboarding](./skills/sdd-reviewer-onboarding/SKILL.md) | [02_repo_onboarding.md](./agents/sdd-pr-reviewer/specs/02_repo_onboarding.md) | Thin agent wrapper around `sdd-pr-review onboard`: prints the plan, confirms with the user, then applies (label, interim secrets, caller-workflow PR, `specs/` template) for one repository. |
| **Skill** | [spec-driven-development](./skills/spec-driven-development/SKILL.md) | [01_spec_scoping_and_decoupling.md](./skills/spec-driven-development/specs/01_spec_scoping_and_decoupling.md) | Language-agnostic Spec-Driven Development coach: read-only repo survey, 1–2 round interview, implementation-free spec in `specs/`, and strict Staff Engineer `git diff` review. |
| **Skill** | [spec-driven-implementation](./skills/spec-driven-implementation/SKILL.md) | [chunk_playbook.md](./skills/spec-driven-implementation/references/chunk_playbook.md) | Staff-style development workflow for any repo containing SDD specs (`**/specs/*.md`): feature-branch setup, approved Chunk Plan, contract-altitude SDD spec update decisions, Obsidian Violet Mermaid maintenance, `README.md` feature & iteration changelog, independent rubric review, and automated PR creation for user review. |

### Using the SDD PR Reviewer in Another Repository

Add the reviewer to any repository you own (no GitHub organization needed): create the reviewer GitHub App once, then run `sdd-pr-review onboard --repo <owner>/<repo> --apply` (label, secrets, and a caller-workflow PR in one idempotent command). It posts advisory PR reviews (inline comments, incremental re-reviews) as `x-ruiz-sdd-reviewer[bot]`. Follow the step-by-step guide: [Setup: Onboard a Repository](./agents/sdd-pr-reviewer/README.md#setup-onboard-a-repository).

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

## Adding a New Skill or Agent

- **New skill:** Create `skills/<skill-name>/SKILL.md` (plus optional `references/`, `scripts/`, `assets/`), then run `python3 skills/install_skills.py --force`.
- **New agent:** Create `agents/<agent-name>/` with its own `pyproject.toml` and ADK package, loading any shared skills from `skills/<skill-name>/`.

## Changelog

| Date | Change | Scope / Details |
| :--- | :--- | :--- |
| `2026-12-16` | **`gre-study-guide`: efficiency review** | Reads shown work for faster methods ranked by seconds saved against the GRE per-question time budget; adds a `faster_methods` sheet block. |
| `2026-12-16` | **Add `gre-study-guide` skill** | `skills/gre-study-guide`: root-cause taxonomy for missed GRE questions, learner lessons kept verbatim, and a rebuilt one-page test-day sheet; vendored into gre-study-tool (Spec 18). |
| `2026-12-16` | **Add `new-project` skill** | `skills/new-project`: triggers on "create a project to do …", asks placement questions (playground vs `project-*`/`platform-*`/`foundation-*`/`sdk-*`/`agent-*`/`tutorial-*`, discipline, kebab-case name, stack, remote, SDD) before creating anything. |
| `2026-12-01` | **Add `github-issues` skill** | Implemented `skills/github-issues` Spec 01: `issues.py` (`find-dupes`, `create`, `pickup`, `link-spec`; stdlib, bot-only writes, 12 unit tests), `SKILL.md`, issue-brief hooks in `spec-driven-development`, and `Closes #N` in `spec-driven-implementation`. |
| `2026-12-01` | **SDD spec scoping & decoupling rules** | Implemented `skills/spec-driven-development` Spec 01: template rule 5 (one feature per spec, `Footprint (est.)`, `Supersedes`/`Tracking Issue` rows, frozen `Implemented` specs, backward-only references), rubric spec-hygiene check, SKILL pointer, and the multi-PR rule in the chunk playbook. `check_spec.py` landed earlier. |
| `2026-12-01` | **Token discipline for SDD skills** | Added `AGENTS.md`, `check_spec.py` spec linter + index generator (with tests), `pr_watch.sh` watcher/notifier, `skill_budget.py` size check and `skills-ci.yml`. Trimmed `spec-driven-implementation` (11.7 KB → 5.4 KB) and `spec-driven-development`, shortened all skill descriptions, and moved duplicated rules to one place. |
| `2026-11-29` | **Draft `sdd-pr-reviewer` Spec 05 (zero-secret callers)** | The reviewer workflow will fetch its 3 secrets from the Secret Management Platform (SMP Spec 01 in `x-ruiz/playground-information-security`) via GitHub OIDC, so caller repos hold no secrets; Spec 02's per-repo `secrets` step stays as the interim path until then. |
| `2026-11-29` | **Graduation accepts the `foundation-*` prefix** | `graduate-playground-project` Guardrail 6 and checklist §4 regex now allow `foundation-` (org-level base, one per cloud, e.g. `foundation-google-cloud`), matching the profile repo convention. |
| `2026-11-29` | **Org bootstrap renamed to `foundation-google-cloud`** | References updated from `x-ruiz/platform-gcp-org-bootstrap` to [`x-ruiz/foundation-google-cloud`](https://github.com/x-ruiz/foundation-google-cloud) (GCF, Google Cloud Foundation): a foundation that platforms build on. Names only; synced variable/secret names and live resources are unchanged. |
| `2026-11-29` | **Graduation enforces kebab-case repo names** | `graduate-playground-project` gains Guardrail 6: target repos must match `^(playground|project|platform|sdk|agent|tutorial)-[a-z0-9]+(-[a-z0-9]+)*$` (snake_case source dirs are converted; non-conforming requests are refused with a conforming alternative), re-validated before `gh repo create` (checklist §4). Bootstrap references renamed to `platform-gcp-org-bootstrap`. |
| `2026-11-29` | **Run the SDD reviewer CLI with `uv run --no-editable`** | On macOS the editable install's `.pth` file gets the hidden flag, and Python 3.12.14 skips hidden `.pth` files, so `sdd-pr-review` failed with `ModuleNotFoundError`. The `sdd-reviewer-onboarding` skill and the agent README now use `uv run --no-editable sdd-pr-review …` and explain why. |
| `2026-11-29` | **SDD reviewer default model → `gemini-3.8-flash`** | `gemini-2.5-flash` was retired (`404 NOT_FOUND … no longer available to new users`), which failed every `sdd-review` run. Updated the default in `models.py`, the reusable workflow's `model` input, `.env.example`, the agent README, Spec 01's `--model` row, and the tests. Callers that use `@main` without a `model` input pick it up automatically. |
| `2026-11-29` | **`ai-agent` preset: Actions write** | Agent bots can now dispatch workflows (`gh-bot <bot> workflow run …`, e.g. promotion workflows) instead of falling back to the user. `create_app.py` requests `actions: write` (still reads runs and logs); the preset table is updated. Existing Apps need the permission raised in their settings and then accepted on the installation. |
| `2026-11-29` | **`promotion` preset for `github-bot-identity`** | Added a `promotion` preset to `create_app.py` (Metadata read · Contents write · Pull requests write) for the CI promotion bot `x-ruiz-promotion[bot]`. Workflows mint its token so Promotion PRs trigger CI, and `platform_gcp_org_bootstrap` syncs its credentials from `~/.config/gh-bot/promotion/`. Updated the skill docs and preset table. |
| `2026-11-28` | **SDD reviewer onboarding command (Spec 02)** | Added `sdd-pr-review onboard` and the `sdd-reviewer-onboarding` skill; retired `sync_secrets.sh`. Also moved three changelog rows that had been inserted into the wrong tables. |
| `2026-11-28` | **Document `github-bot-identity` setup** | Added the skill to the repository layout, refreshed its catalog entry (presets, reviewer bot), and added `skills/github-bot-identity/README.md` with the PATH, App creation, verification steps, and preset permission table. |
| `2026-11-28` | **SDD reviewer GitHub App & advisory PR reviews** | `sdd-pr-reviewer` now submits one native PR review per commit (inline comments, incremental delta re-reviews) as an optional reviewer GitHub App, with a required `--preset` (`ai-agent` for coding-agent bots, minimal `sdd-reviewer` for the CI reviewer) in `github-bot-identity/create_app.py` and a secret-sync script for personal repos. The CI exit-code gate and `override-high` were removed (advisory only). |
| `2026-11-28` | **SDD PR Reviewer setup guide** | Added onboarding instructions to `agents/sdd-pr-reviewer/README.md` and linked them from the root README; the caller example now targets the incubating repository and grants `pull-requests: write`. |
| `2026-11-28` | **Add `github-bot-identity` skill** | Agents write to GitHub as their own App bots via `gh-bot <key>`; `spec-driven-development` / `spec-driven-implementation` now open PRs and reply to reviews as the bot, while `git push` stays as the user. |
| `2026-11-28` | **Dynamic reusable workflow checkout** | Updated `.github/workflows/sdd-pr-review.yml` to check out `${{ job.workflow_repository }}` at `${{ job.workflow_sha }}` so callers work during incubation and after graduation. |
| `2026-11-28` | **Add `sdd-pr-reviewer` agent & CI gate** | Implemented `agents/sdd-pr-reviewer` and reusable `.github/workflows/sdd-pr-review.yml` per `Spec 01` (shallow spec gate, composable stack profiles, single-shot Gemini evaluator, sticky PR comment, and thin ADK agent). |
