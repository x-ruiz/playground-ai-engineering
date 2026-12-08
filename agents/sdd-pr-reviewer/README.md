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

> Run the CLI with `uv run --no-editable`. `--no-editable` installs the package into `.venv` instead of linking it with a `.pth` file. Recent Python releases (e.g. 3.12.14) skip `.pth` files that macOS has flagged hidden, which breaks the default editable install with `ModuleNotFoundError: No module named 'sdd_pr_reviewer'`.

```bash
# Dry-run review of a GitHub PR (prints the review body, inline comments, and verdict without submitting)
uv run --no-editable sdd-pr-review --repo owner/repo --pr 12 --dry-run

# Live review with explicit spec paths and stack profiles
uv run --no-editable sdd-pr-review \
  --repo owner/repo \
  --pr 12 \
  --spec-dirs specs \
  --profiles auto \
  --model gemini-3.8-flash \
  --max-diff-chars 60000

# Fresh full review even if this commit was already reviewed
uv run --no-editable sdd-pr-review --repo owner/repo --pr 12 --force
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

The reviewer applies to **graduated, single-project repositories only**: `onboard` refuses any repository named `playground-*` (graduate the project into its own repo first; [Spec 03](./specs/03_graduated_repos_only.md)). Onboarding is one App (created once) plus one `onboard` command per repository. Nothing needs to be installed in the consuming repository, and no GitHub organization is required.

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

### 2. Onboard the repository

One command handles the rest. It prints a plan first and changes nothing until you add `--apply` ([Spec 02](./specs/02_repo_onboarding.md)):

```bash
cd agents/sdd-pr-reviewer

# Plan only: shows what would be created, updated, or skipped
uv run --no-editable sdd-pr-review onboard --repo <owner>/<repo> --bot claude

# Apply: prompts for GEMINI_API_KEY (hidden) unless it is exported
uv run --no-editable sdd-pr-review onboard --repo <owner>/<repo> --bot claude --apply
```

| Step | What it does |
| :--- | :--- |
| `label` | Creates the `sdd-review` label you add to PRs to opt them in |
| `secrets` | Sets `GEMINI_API_KEY`, `SDD_REVIEWER_APP_ID`, and `SDD_REVIEWER_APP_PRIVATE_KEY` if missing (`--rotate-secrets` overwrites, `--skip-secrets` omits) |
| `caller_workflow` | Opens a PR adding `.github/workflows/sdd-pr-review.yml`, pushed as you and opened by the `--bot` |
| `specs_template` | Adds `specs/README.md` and a non-numbered `_spec_template.md` to the same PR when the repo has no `NN_*.md` specs |

Re-running is safe: finished steps show `exists`. Merge the onboarding PR to the **default branch**, because GitHub runs `issue_comment` workflows (the `/review` command) only from there. Agents can run the same flow through the [`sdd-reviewer-onboarding`](../../skills/sdd-reviewer-onboarding/SKILL.md) skill.

> Every onboarded repo holds a copy of the App private key. That's fine while you're the only writer; [Spec 03](./specs/03_central_secrets_infisical.md) (draft) moves these secrets to a central store so repos hold none.

The installed caller workflow comes from [`templates/caller_workflow.yml`](./src/sdd_pr_reviewer/templates/caller_workflow.yml). How it behaves:

- **Label and push runs** are incremental: a commit already reviewed is skipped, and newer commits are reviewed as a delta.
- **A `/review` comment** forces a fresh full review of the current commit.
- The reusable workflow checks out the reviewer from whichever repository and commit your `uses:` line resolves to (`job.workflow_repository` at `job.workflow_sha`). Pass `--workflow-ref <tag>` to `onboard` to pin a reviewer release instead of `main`.

Optional `with:` inputs (edit the installed workflow to change them):

| Input | Default | Purpose |
| :--- | :--- | :--- |
| `profiles` | `auto` | `auto`, or a comma list of `terraform-terragrunt`, `java`, `python` (`sdd-core` always loads) |
| `spec_dirs` | `specs` | Comma-separated repo-relative directories to shallow-scan for `NN_*.md` |
| `model` | `gemini-3.8-flash` | Gemini Developer API model ID |
| `max_diff_chars` | `60000` | Filtered diff budget sent to Gemini |
| `dry_run` | `false` | Render the review into the job log without submitting it |

### 3. Verify

Add the `sdd-review` label to an open PR. Within a minute or two the **SDD Staff PR Review** job should finish and a review from `x-ruiz-sdd-reviewer[bot]` (or `github-actions[bot]`) should appear with inline comments on flagged lines. Push another commit and the next review should say `incremental since <sha>`. To try it without submitting, set `dry_run: true` first and read the job log.

### How Reviews Behave

| Situation | What Happens |
| :--- | :--- |
| No `Critical`/`High` findings | `APPROVE` review; `Minor`/`Nit` findings listed |
| Any LLM-backed review | A short **Rationale** (up to 600 characters) says which specs and `REQ-*`/`TC-*` were compared and why the verdict follows |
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
| Exit `2`: missing `GEMINI_API_KEY` | Secret not set or not passed, or the PR comes from a fork (forks don't receive secrets) | Run `onboard --apply` (step 2) |
| `Mint Reviewer App Token` fails | App not installed on that repo, or the secret holds the wrong key | Install the App on the repo; rerun `onboard --apply --rotate-secrets` |
| `403` submitting the review | Caller lacks `pull-requests: write` | Re-run `onboard --apply` to restore the managed caller workflow |
| Review arrives as `COMMENT` | Token may not approve or request changes (default `github-actions[bot]` policy) | Configure the App (step 1) or allow Actions to approve PRs |
| `Critical`: no specs found | No `NN_*.md` under the scanned directories | Add specs, or set `spec_dirs` |
| `/review` does nothing | Caller workflow not on the default branch, or commenter is not an owner, member, or collaborator | Merge the onboarding PR; comment from a trusted account |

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
| `2026-12-07` | **Graduated repositories only (Spec 03)** | `sdd-pr-review onboard` now refuses `playground-*` repositories before any GitHub call (exit `2`); no override. |
| `2026-12-07` | **Review rationale (Spec 04)** | Every LLM-backed review now carries a short model-written rationale before the findings, from the same single Gemini call; blank is omitted and long text is truncated. |
| `2026-11-28` | **Repository onboarding command (Spec 02)** | Added `sdd-pr-review onboard` (plan-first, idempotent, single repo: label, interim secrets, caller-workflow PR, `specs/` template) and the `sdd-reviewer-onboarding` skill; retired `scripts/sync_secrets.sh` and the manual setup steps. |
| `2026-11-28` | **Advisory PR reviews via the reviewer GitHub App** | Replaced the sticky comment and exit-code gate with one native PR review per commit (`APPROVE`/`REQUEST_CHANGES`, inline comments, `COMMENT` fallback), incremental delta re-reviews with carried-forward findings, `--force`, the optional App installation token in the reusable workflow, the `sdd-reviewer` App preset, and `scripts/sync_secrets.sh`. Removed `override-high`. |
| `2026-11-28` | **Initial SDD PR Reviewer implementation** | Implemented `Spec 01` core engine, shallow spec gate, deterministic pre-checks, composable stack rubrics, single-shot Gemini evaluator, sticky PR comment client, CLI, thin ADK agent, and reusable GitHub Actions workflow. |
