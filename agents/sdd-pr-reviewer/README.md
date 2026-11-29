# SDD PR Reviewer

Dual-entrypoint, token-efficient Staff PR Reviewer implementing [Spec 01](./specs/01_sdd_pr_reviewer.md). To add it to another repository, see [Setup: Onboard a Repository](#setup-onboard-a-repository).

- **Advisory PR reviewer (`sdd-pr-review`):** Shallow spec discovery (`NN_*.md`), a zero-token missing-spec finding, diff filtering and budgeting, deterministic SDD pre-checks, and **one stateless Gemini Developer API call** (`GEMINI_API_KEY`). It submits a native GitHub **pull request review**: `REQUEST_CHANGES` when any `Critical`/`High` finding exists, otherwise `APPROVE`. Findings on changed lines appear as inline comments.
- **One review per commit, incremental re-reviews:** Every review records the commit it covered. A re-run on the same commit is skipped at zero tokens. A run on a newer commit sends Gemini only the changes since the last reviewed commit and carries forward still-open findings from files that weren't touched.
- **Own bot identity:** With the reviewer GitHub App configured, reviews come from `x-ruiz-sdd-reviewer[bot]` using a short-lived App token. Without it, they fall back to `github-actions[bot]`.
- **Interactive ADK Agent (`adk web` / `adk run`):** Thin Google ADK `root_agent` wrapping the exact same core engine for interactive PR walkthroughs and Q&A.

The reviewer is **advisory**: it never fails CI because of findings. Repository CI owns syntax, build, and test gates. To override a bot review, dismiss it on the PR.

## Set Up: Local Environment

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
# Dry-run review of a GitHub PR (prints the review body, inline comments, and verdict without submitting)
uv run sdd-pr-review --repo owner/repo --pr 12 --dry-run

# Live review with explicit spec paths and stack profiles
uv run sdd-pr-review \
  --repo owner/repo \
  --pr 12 \
  --spec-dirs specs \
  --profiles auto \
  --model gemini-2.5-flash \
  --max-diff-chars 60000

# Fresh full review even if this commit was already reviewed
uv run sdd-pr-review --repo owner/repo --pr 12 --force
```

Set `SDD_REVIEWER_LOGIN` to the login whose earlier reviews count as review state (default `github-actions[bot]`; the workflow sets it to the App's `<slug>[bot]`).

### Exit Codes

| Exit Code | Meaning |
| :--- | :--- |
| `0` | Review submitted (any verdict), or skipped because the commit was already reviewed |
| `2` | Operational / configuration error (missing `GEMINI_API_KEY`, invalid payload, API failure) |

### Interactive Google ADK UI

```bash
uv run adk web src
```

## Setup: Onboard a Repository

Onboarding takes a few secrets, one label, and one thin caller workflow. Nothing needs to be installed in the consuming repository, and no GitHub organization is required.

### Prerequisites

- The repository keeps SDD specs named `NN_*.md` (for example `specs/01_feature.md`) in `specs/` or in the directories you pass via `spec_dirs`. A PR with zero discoverable specs gets a `Critical` finding and a `REQUEST_CHANGES` review (at zero LLM tokens).
- A Gemini Developer API key from [Google AI Studio](https://aistudio.google.com/apikey).

### 1. Create the reviewer GitHub App (once, optional but recommended)

The App gives reviews their own bot identity and their own API rate limit. It uses the repo's [`github-bot-identity`](../../skills/github-bot-identity/SKILL.md) tooling (setup guide: [`skills/github-bot-identity/README.md`](../../skills/github-bot-identity/README.md)). Skip this step to post as `github-actions[bot]` instead.

```bash
# From the repository root: opens your browser; click "Create GitHub App"
python3 skills/github-bot-identity/scripts/create_app.py \
  --bot sdd-reviewer --name x-ruiz-sdd-reviewer --preset sdd-reviewer
```

The `sdd-reviewer` preset requests only **Metadata: read**, **Contents: read**, and **Pull requests: write**. The App ID and private key are saved to `~/.config/gh-bot/sdd-reviewer/` (mode `600`). On the install page that opens, install the App on **all repositories** (or the ones you'll onboard). Each workflow run mints a fresh 1-hour installation token from these credentials, so only short-lived tokens are used at runtime.

### 2. Sync the secrets into your repositories

Personal-account repositories have no shared secret store, so the script copies the same values into each repo:

```bash
# Preview the target list (every non-archived, non-fork repo you own)
agents/sdd-pr-reviewer/scripts/sync_secrets.sh --dry-run

# Sync all repos that have a top-level specs/ directory (prompts for GEMINI_API_KEY, input hidden)
agents/sdd-pr-reviewer/scripts/sync_secrets.sh --with-specs

# Or name repos explicitly
agents/sdd-pr-reviewer/scripts/sync_secrets.sh x-ruiz/repo-a x-ruiz/repo-b
```

It sets `GEMINI_API_KEY`, `SDD_REVIEWER_APP_ID`, and `SDD_REVIEWER_APP_PRIVATE_KEY`. Rerun it when you rotate a key or add a repo. Without the App, set just the Gemini key: `gh secret set GEMINI_API_KEY --repo <owner>/<repo>`.

> Every synced repo holds a copy of the App private key. That's fine while you're the only writer. Anyone with write access to one of those repos could read the key from a workflow, and it works on every repo the App is installed on.

### 3. Create the trigger label

```bash
gh label create sdd-review --repo <owner>/<repo> --color 5319e7 --description "Run the SDD PR Reviewer"
```

The `sdd-review` label opts a PR into review. Each later push is reviewed incrementally.

### 4. Add the caller workflow

Commit this as `.github/workflows/sdd-pr-review.yml` in the consuming repository and merge it to the **default branch**. GitHub runs `issue_comment` workflows (the `/review` command) only from the default branch.

```yaml
name: SDD PR Review

on:
  pull_request:
    types: [labeled, synchronize, reopened]
  issue_comment:
    types: [created]

# Required: the reviewer reads the PR and submits a review. Repositories whose
# default GITHUB_TOKEN is read-only fail with 403 without this block.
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
      SDD_REVIEWER_APP_ID: ${{ secrets.SDD_REVIEWER_APP_ID }}
      SDD_REVIEWER_APP_PRIVATE_KEY: ${{ secrets.SDD_REVIEWER_APP_PRIVATE_KEY }}
```

- **Label and push runs** are incremental: a commit already reviewed is skipped, and newer commits are reviewed as a delta.
- **A `/review` comment** forces a fresh full review of the current commit.
- The reusable workflow checks out the reviewer from whichever repository and commit your `uses:` line resolves to (`job.workflow_repository` at `job.workflow_sha`). Changing `@main` to a tag or commit SHA therefore pins the exact reviewer version.

Optional `with:` inputs:

| Input | Default | Purpose |
| :--- | :--- | :--- |
| `2026-11-28` | **Advisory PR reviews via the reviewer GitHub App** | Replaced the sticky comment and exit-code gate with one native PR review per commit (`APPROVE`/`REQUEST_CHANGES`, inline comments, `COMMENT` fallback), incremental delta re-reviews with carried-forward findings, `--force`, the optional App installation token in the reusable workflow, the `sdd-reviewer` App preset, and `scripts/sync_secrets.sh`. Removed `override-high`. |
| `profiles` | `auto` | `auto`, or a comma list of `terraform-terragrunt`, `java`, `python` (`sdd-core` always loads) |
| `spec_dirs` | `specs` | Comma-separated repo-relative directories to shallow-scan for `NN_*.md` |
| `model` | `gemini-2.5-flash` | Gemini Developer API model ID |
| `max_diff_chars` | `60000` | Filtered diff budget sent to Gemini |
| `dry_run` | `false` | Render the review into the job log without submitting it |

### 5. Verify

Add the `sdd-review` label to an open PR. Within a minute or two the **SDD Staff PR Review** job should finish and a review from `x-ruiz-sdd-reviewer[bot]` (or `github-actions[bot]`) should appear with inline comments on flagged lines. Push another commit and the next review should say `incremental since <sha>`. To try it without submitting, set `dry_run: true` first and read the job log.

### How Reviews Behave

| Situation | What Happens |
| :--- | :--- |
| No `Critical`/`High` findings | `APPROVE` review; `Minor`/`Nit` findings listed |
| Any `Critical` or `High` finding | `REQUEST_CHANGES` review |
| Finding on a changed line | Posted as an inline comment on that line; everything else goes in the review body |
| Same commit reviewed again | Skipped (0 tokens). Comment `/review` to force a full re-review |
| New commits since the last review | Only the delta is sent to Gemini; still-open findings in untouched files are listed under **Still Open From Earlier Reviews** |
| Force-push or rebase | The previous commit is no longer an ancestor, so the full PR diff is reviewed |
| You disagree with a review | Dismiss the bot's review on the PR |

### Credentials & Rate Limits

- With the App, each run uses a short-lived installation token for `x-ruiz-sdd-reviewer[bot]`, which has its own rate limit (at least 5,000 requests/hour per installation).
- Without the App, the reviewer uses the caller's built-in `GITHUB_TOKEN`. Note that `github-actions[bot]` can only `APPROVE` when the repo allows it under **Settings → Actions → General → "Allow GitHub Actions to create and approve pull requests"**. Otherwise the reviewer falls back to a `COMMENT` review that states the verdict.
- The reviewer checks out its own source from the public reviewer repository, so the checkout needs no extra credential.

### Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `workflow was not found` | `uses:` points to `x-ruiz/agent-sdd-pr-reviewer` before graduation | Use `x-ruiz/playground-ai-engineering/...@main` |
| Exit `2`: missing `GEMINI_API_KEY` | Secret not set or not passed, or the PR comes from a fork (forks don't receive secrets) | Run step 2 and pass the secret under `secrets:` |
| `Mint Reviewer App Token` fails | App not installed on that repo, or the secret holds the wrong key | Install the App on the repo; rerun `sync_secrets.sh` |
| `403` submitting the review | Caller lacks `pull-requests: write` | Add the `permissions:` block from step 4 |
| Review arrives as `COMMENT` | Token may not approve or request changes (default `github-actions[bot]` policy) | Configure the App (steps 1-2) or allow Actions to approve PRs |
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
