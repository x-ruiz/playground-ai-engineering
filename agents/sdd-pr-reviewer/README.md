# SDD PR Reviewer

Dual-entrypoint, token-efficient Staff PR Reviewer implementing [Spec 01](./specs/01_sdd_pr_reviewer.md):

- **Low-token CI Gate (`sdd-pr-review`):** Deterministic shallow spec discovery (`NN_*.md`), zero-token missing-spec blocker, diff noise filtering/budgeting, deterministic SDD pre-checks, **1 stateless Gemini Developer API call** (`GEMINI_API_KEY`), severity gating (`Critical` unbypassable; `High` overrideable via `override-high`), and an idempotent sticky PR comment (`<!-- sdd-pr-reviewer:sticky -->`).
- **Interactive ADK Agent (`adk web` / `adk run`):** Thin Google ADK `root_agent` wrapping the exact same core engine for interactive PR walkthroughs and Q&A.

## Quick Start

```bash
cd agents/sdd-pr-reviewer
uv sync
```

Set credentials in your environment (never committed):

```bash
export GEMINI_API_KEY="<your-gemini-developer-api-key>"
export GITHUB_TOKEN="<github-token-with-pr-write-and-contents-read>"
```

### CLI Usage

```bash
# Dry-run review of a GitHub PR (prints sticky comment & exit code without posting)
uv run sdd-pr-review --repo owner/repo --pr 12 --dry-run

# Live review with explicit spec paths and stack profiles
uv run sdd-pr-review \
  --repo owner/repo \
  --pr 12 \
  --spec-dirs specs \
  --profiles auto \
  --model gemini-2.5-flash \
  --max-diff-chars 60000
```

### Exit Codes

| Exit Code | Meaning | Merge Impact |
| :--- | :--- | :--- |
| `0` | Pass (`Minor`/`Nit`/none, or `High` with `override-high` label) | Allows merge |
| `1` | Blocked (missing specs, any `Critical`, or un-overridden `High`) | Blocks merge |
| `2` | Operational / configuration error (missing `GEMINI_API_KEY`, invalid payload/API failure) | Fails diagnostics without posting garbage |

### Interactive Google ADK UI

```bash
uv run adk web src
```

## Reusable GitHub Actions Caller Workflow

Add this thin opt-in workflow to any onboarded repository (triggers only when the PR carries the `sdd-review` label or a reviewer comments `/review`):

```yaml
name: SDD PR Review

on:
  pull_request:
    types: [labeled, synchronize, reopened]
  issue_comment:
    types: [created]

jobs:
  sdd-review:
    if: >-
      (github.event_name == 'pull_request' && contains(github.event.pull_request.labels.*.name, 'sdd-review')) ||
      (github.event_name == 'issue_comment' && github.event.issue.pull_request && startsWith(github.event.comment.body, '/review'))
    uses: x-ruiz/agent-sdd-pr-reviewer/.github/workflows/sdd-pr-review.yml@main
    with:
      profiles: auto
    secrets:
      GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
```

## Composable Stack Profiles

`sdd-core` is always active. Additional overlays load automatically from changed file paths (or explicitly via `--profiles`):

- `terraform-terragrunt`: `*.tf`, `*.hcl`, `*.tfvars`
- `java`: `*.java`, `pom.xml`, `build.gradle*`
- `python`: `*.py`, `pyproject.toml`

## Development & Verification

```bash
uv run ruff check src tests
uv run pytest
uv build
```

## Changelog

| Date | Change | Scope / Details |
| :--- | :--- | :--- |
| `2026-11-28` | **Initial SDD PR Reviewer implementation** | Implemented `Spec 01` core engine, shallow spec gate, deterministic pre-checks, composable stack rubrics, single-shot Gemini evaluator, sticky PR comment client, CLI, thin ADK agent, and reusable GitHub Actions workflow. |
