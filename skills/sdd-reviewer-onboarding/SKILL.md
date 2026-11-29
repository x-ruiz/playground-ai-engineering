---
name: sdd-reviewer-onboarding
description: >-
  Onboard a GitHub repository to the SDD PR Reviewer by running `sdd-pr-review onboard`
  (Spec 02): plan first, show the plan, then apply on the user's confirmation. Creates the
  `sdd-review` label, sets interim reviewer secrets, and opens one PR with the caller workflow
  (plus a `specs/` template when the repo has no numbered specs). Use when the user asks to
  onboard, enable, or set up the SDD reviewer on a repository.
---

# SDD Reviewer Onboarding

Thin wrapper around the tested CLI in `agents/sdd-pr-reviewer` (governing spec:
[`02_repo_onboarding.md`](../../agents/sdd-pr-reviewer/specs/02_repo_onboarding.md)).
Never reimplement its steps by hand.

## Steps

1. **Plan (no changes).** From `agents/sdd-pr-reviewer/`:
   ```bash
   uv run --no-editable sdd-pr-review onboard --repo <owner>/<name> --bot <your-bot-key>
   ```
   Always pass `--no-editable`. `--no-editable` installs the package into `.venv` instead of linking it with a `.pth` file. Recent Python releases (e.g. 3.12.14) skip `.pth` files that macOS has flagged hidden, which breaks the default editable install with `ModuleNotFoundError: No module named 'sdd_pr_reviewer'`.
   Use your own bot key (`claude` or `agy`) so the PR is authored by your bot.
2. **Show the plan** to the user exactly as printed (one line per step: `label`, `secrets`,
   `caller_workflow`, `specs_template`) and ask for confirmation.
3. **Apply** only after the user confirms:
   ```bash
   uv run --no-editable sdd-pr-review onboard --repo <owner>/<name> --bot <your-bot-key> --apply
   ```
   The secrets step prompts for `GEMINI_API_KEY` with hidden input unless it is exported. If the
   agent cannot supply that interactively, ask the user to run the command themselves with a
   leading `!`, or pass `--skip-secrets` when the repo already has them.
4. **Report** the PR URL from the last line. Re-running is safe: finished steps show `exists`.

## Rules

- One repository per run. Never loop over repos without the user listing them.
- Never print, echo, or paste secret values.
- Exit code `2` means preflight or a step failed; relay the `completed` / `remaining` line and
  fix the cause before re-running.
