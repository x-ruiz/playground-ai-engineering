# SDD PR Reviewer

Dual-entrypoint, token-efficient Staff PR Reviewer implementing [Spec 01](./specs/01_sdd_pr_reviewer.md). To add it as a CI gate to another repository, see [Setup: Onboard a Repository to the CI Gate](#setup-onboard-a-repository-to-the-ci-gate).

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
| `2026-11-28` | **CI gate setup guide** | Added step-by-step onboarding (secret, labels, caller workflow with `permissions` and trusted-commenter guard, required check, verification, troubleshooting) and corrected the caller `uses:` path to the incubating `x-ruiz/playground-ai-engineering` repository. |
| `0` | Pass (`Minor`/`Nit`/none, or `High` with `override-high` label) | Allows merge |
| `1` | Blocked (missing specs, any `Critical`, or un-overridden `High`) | Blocks merge |
| `2` | Operational / configuration error (missing `GEMINI_API_KEY`, invalid payload/API failure) | Fails diagnostics without posting garbage |

### Interactive Google ADK UI

```bash
uv run adk web src
```

## Setup: Onboard a Repository to the CI Gate

Onboarding takes one secret, two labels, and one thin caller workflow. Nothing needs to be installed in the consuming repository.

### Prerequisites

- The repository keeps SDD specs named `NN_*.md` (for example `specs/01_feature.md`) in `specs/` or in the directories you pass via `spec_dirs`. A PR with zero discoverable specs is always blocked as `Critical` (at zero LLM tokens).
- A Gemini Developer API key from [Google AI Studio](https://aistudio.google.com/apikey).

### 1. Add the `GEMINI_API_KEY` secret

`gh secret set` prompts for the value, which keeps the key out of your shell history:

```bash
# Single repository
gh secret set GEMINI_API_KEY --repo <owner>/<repo>

# Or once for every repository in a GitHub organization
gh secret set GEMINI_API_KEY --org <org> --visibility all
```

### 2. Create the trigger and override labels

```bash
gh label create sdd-review   --repo <owner>/<repo> --color 5319e7 --description "Run the SDD PR Reviewer"
gh label create override-high --repo <owner>/<repo> --color d93f0b --description "Allow merge despite High SDD findings"
```

- `sdd-review` opts a PR into review and re-runs it on every push.
- `override-high` lets `High` findings pass. `Critical` findings can never be overridden.

### 3. Add the caller workflow

Commit this as `.github/workflows/sdd-pr-review.yml` in the consuming repository and merge it to the **default branch**. GitHub runs `issue_comment` workflows (the `/review` command) only from the default branch.

```yaml
name: SDD PR Review

on:
  pull_request:
    types: [labeled, synchronize, reopened]
  issue_comment:
    types: [created]

# Required: the reviewer posts a sticky PR comment. Repositories whose default
# GITHUB_TOKEN is read-only fail with 403 without this block.
permissions:
  contents: read
  pull-requests: write

jobs:
  sdd-review:
    # Runs when the PR has the `sdd-review` label, or when a repository owner,
    # member, or collaborator comments `/review` (so drive-by commenters on
    # public repos can't spend your Gemini quota).
    if: >-
      (github.event_name == 'pull_request' && contains(github.event.pull_request.labels.*.name, 'sdd-review')) ||
      (github.event_name == 'issue_comment' && github.event.issue.pull_request &&
        startsWith(github.event.comment.body, '/review') &&
        contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association))
    # Incubating location. After graduation, switch to:
    #   x-ruiz/agent-sdd-pr-reviewer/.github/workflows/sdd-pr-review.yml@main
    uses: x-ruiz/playground-ai-engineering/.github/workflows/sdd-pr-review.yml@main
    with:
      profiles: auto
    secrets:
      GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
```

The reusable workflow checks out the reviewer from whichever repository and commit your `uses:` line resolves to (`job.workflow_repository` at `job.workflow_sha`). Changing `@main` to a tag or commit SHA therefore pins the exact reviewer version.

Optional `with:` inputs:

| Input | Default | Purpose |
| :--- | :--- | :--- |
| `profiles` | `auto` | `auto`, or a comma list of `terraform-terragrunt`, `java`, `python` (`sdd-core` always loads) |
| `spec_dirs` | `specs` | Comma-separated repo-relative directories to shallow-scan for `NN_*.md` |
| `model` | `gemini-2.5-flash` | Gemini Developer API model ID |
| `max_diff_chars` | `60000` | Filtered diff budget sent to Gemini |
| `dry_run` | `false` | Render the review into the job log without posting the sticky comment |

### 4. Make it a merge gate (optional)

After the first run, add **`sdd-review / SDD Staff PR Gate`** as a required status check in the default branch's ruleset or branch protection. Exit code `1` (blocked) fails that check; exit code `2` signals a configuration error.

Only label-triggered runs report against the PR's head commit. A `/review` comment run posts the sticky comment but does not satisfy the required check, so gated PRs need the `sdd-review` label.

### 5. Verify

Add the `sdd-review` label to an open PR. Within a minute or two the **SDD Staff PR Gate** job should run and post (or update) a single comment marked `<!-- sdd-pr-reviewer:sticky -->`. To try it without posting, set `dry_run: true` first and read the job log.

### Credentials & Rate Limits

- The reviewer reads the PR and posts its comment with the caller's built-in `GITHUB_TOKEN`. No personal access token is needed.
- It checks out its own source with that same token, which works because the reviewer repository is public. An organization-level GitHub credential for the checkout and for GitHub API calls (to stay clear of rate limits) is planned but **not wired in yet**.

### Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `workflow was not found` | `uses:` points to `x-ruiz/agent-sdd-pr-reviewer` before graduation | Use `x-ruiz/playground-ai-engineering/...@main` |
| Exit `2`: missing `GEMINI_API_KEY` | Secret not set or not passed, or the PR comes from a fork (forks don't receive secrets) | Set the secret (step 1) and pass it under `secrets:` |
| `403` when posting the comment | Caller lacks `pull-requests: write` | Add the `permissions:` block from step 3 |
| `Critical`: no specs found | No `NN_*.md` under the scanned directories | Add specs, or set `spec_dirs` |
| `/review` does nothing | Caller workflow not on the default branch, or commenter is not an owner, member, or collaborator | Merge the caller workflow; comment from a trusted account |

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
