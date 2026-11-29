---
name: spec-driven-implementation
description: >-
  Staff Software / Platform Engineer development workflow for ANY repository that contains
  a Spec-Driven Development (SDD) spec file in the root or any subdirectory (`specs/*.md`,
  `**/specs/*.md`). Trigger this skill for ALL development work in such repositories—whether
  implementing an Approved spec from scratch, iterating on an existing feature, fixing a bug,
  or making infra/IAM/config changes. Surveys the repo read-only, opens (or reuses) a feature
  branch, decides at SDD contract altitude whether the spec needs updating, proposes a small
  numbered Chunk Plan, implements one tested chunk at a time with concise updates, maintains
  Obsidian Violet Mermaid diagrams and a `README.md` changelog, runs full verification and a
  final spec checklist pass, pushes the feature branch, automatically opens (or updates)
  a PR with a detailed change description, starts a background `gh event listen` watch
  to automatically catch and action PR review comments, and notifies the user (macOS
  desktop alert + opens PR in browser) when the PR is ready for review or updated after
  review fixes—keeping the final chat reply brief instead of repeating a lengthy report.
---

# Spec-Driven Implementation

Governs **all engineering development** in any repository containing SDD specs (`specs/*.md` or `**/specs/*.md`)—both greenfield implementation of an **Approved** spec and iterative follow-up changes. The agent works like a Staff Engineer: plan before coding, ship small tested chunks on a feature branch, keep specs/diagrams/changelogs in sync without noise, keep chat output lean, and put the detailed change breakdown in the GitHub PR description.

Counterpart of `spec-driven-development` (which drafts specs and reviews user-written diffs).

## Reference Assets
- **Chunk Playbook (Phases 2–5):** [references/chunk_playbook.md](./references/chunk_playbook.md) — Sizing heuristics, Spec/Mermaid/Changelog gates, compact templates, and PR description format.
- **Mermaid Pattern (when touching diagrams):** [../mermaid-diagrams/SKILL.md](../mermaid-diagrams/SKILL.md) — Obsidian Violet dark-mode theme and `scripts/validate_mermaid.py`.

## Non-Negotiable Guardrails
1. **Trigger on every spec-backed repo.** Check for `specs/*.md` or `**/specs/*.md` before coding. For greenfield spec builds, refuse to implement unless `Status: Approved` and all `Depends On` specs are met (hand back to `spec-driven-development`).
2. **The spec is the contract.** Faithfully implement §4 contracts, §5 invariants/failure modes, and §6 `TC-*`. Never implement Non-Goals or silently invent contract behavior.
3. **Spec-update altitude (Black-Box Boundary Rule).** Update the spec **only** for contract/decision-level changes observable across a boundary (§1 design decisions/topology, §3 `REQ-*`, §4 public APIs/inputs/outputs/IAM, §5 invariants/failure modes, §6 `TC-*`). Never update specs for code-level internals (locals/wiring, private refactors, renames, formatting, migration shims, test-only cleanups). Max 1 Mermaid diagram per spec.
4. **Spec-drift circuit breaker.** If the spec is ambiguous, contradictory, or unimplementable as written, **stop immediately** and present a compact Spec-Drift Report (playbook §5) with options.
5. **Small chunks, approval-gated.** One chunk at a time unless the user opts into batch mode or the task fits in a single small chunk. Failing checks or spec drift always halt the loop.
6. **Feature branch + automated PR (never push to default branch, never auto-merge).**
   - Never commit/push directly to `main`/`master`. Create `feat/<slug>`, `fix/<slug>`, or `chore/<slug>`—or reuse the active feature branch when iterating on the same change.
   - Stage each approved chunk (`git add`) during Phase 3. Never force-push or `git reset --hard` without explicit consent.
   - Once verified, commit, push, and automatically open (or update) a PR via `gh pr create` / `gh pr edit` with the detailed change description, start a background `gh event listen` review watcher, and notify the user via macOS desktop alert + browser open (playbook §7). Never auto-merge.
   - **Bot identity for GitHub writes:** Run every GitHub *write* (`pr create`, `pr edit`, `pr comment`, review-thread replies via `api`) as your own bot with `gh-bot <key> …` (`claude` → `x-ruiz-claude[bot]`, `agy` → `x-ruiz-agy[bot]`). Reads and `gh event listen` may stay on plain `gh`, and `git push` stays as the user. Follow the `github-bot-identity` skill, including its rule to never silently fall back to the user's identity.
7. **Tests, Changelog & Mermaid travel with code.** Every chunk ships tests for its `REQ-*`/`TC-*` or regression. Keep `README.md` features + `## Changelog` current. Update affected Mermaid diagrams in the Obsidian Violet pattern and validate with `validate_mermaid.py --strict-warnings`.
8. **Stay in the blast radius.** No drive-by refactors, untouched-file reformatting, or unrequested dependency upgrades.
9. **Token discipline (lean chat, rich PR).**
   - Never dump raw `git diff` blocks into chat (use `git diff --stat` + concise bullets; the user reviews full diffs in their IDE or the PR).
   - Never output a lengthy Sign-Off report in chat at the end—put the detailed write-up in the **PR description** and reply in chat with a brief 3–5 line handoff (PR URL, verification status, and any deferred/open items).
   - **PR-first review replies (automatic):** During the PR review loop, **automatically** post **all** responses, fix summaries, answers, anchor-check callouts, and design/spec questions **directly on the GitHub PR** (inline comment replies + `gh pr comment` for review-body feedback) **without asking permission to reply**—never only in the CLI/chat. Do **not** repeat those replies in the terminal; keep CLI output to a single status line to conserve tokens.
   - Batch independent read/search/check commands; avoid re-reading files or re-running passing checks unnecessarily.

---

## Workflow

### Phase 1: Pre-Flight & Branch Setup (Read-Only)
1. Locate governing `**/specs/*.md` (confirm `Status: Approved` and met `Depends On` for greenfield builds) and read relevant `README.md`, build/test manifests, and affected files. Identify exact targeted test, full test, build, and lint commands.
2. Check git state (`git status`, `git branch --show-current`): pause if unrelated dirty changes exist; switch from `main`/`master` to a new feature branch (or reuse the active feature branch for the same change).
3. Decide impact on (a) SDD spec (contract-altitude update vs. no update), (b) Mermaid diagrams, and (c) `README.md` features/`## Changelog`.

### Phase 2: Chunk Plan (Approval Gate)
1. Read [references/chunk_playbook.md](./references/chunk_playbook.md).
2. Present a compact **Chunk Plan** (playbook §3): typically 1–6 chunks (~50–250 lines each), branch name, `REQ-*`/`TC-*` mapping, spec/diagram/README decisions, and commands.
3. Wait for user approval (and per-chunk vs. batch mode for multi-chunk plans).

### Phase 3: Chunk Loop (Repeat per Chunk)
1. Implement only the chunk's approved scope (code, tests, and any assigned spec/Mermaid/`README.md` update). Run `git add -N` on new files so `git diff --stat` includes them.
2. Run targeted build, lint/format, and tests (plus `validate_mermaid.py --strict-warnings` if Mermaid was touched). Fix in-scope failures; trip the drift breaker on spec contradictions.
3. Post a **compact Chunk Update** (playbook §4: 1–2 sentence summary, `REQ-*`/`TC-*`, pass/fail line, `git diff --stat`, notable decisions—**no full `git diff` dump**).
4. On approval, `git add` the chunk and proceed. On requested changes, revise in place. Never silently discard work.

### Phase 4: Final Verification & Checklist Pass
1. Confirm `README.md` features/`## Changelog`, contract-altitude spec updates (zero app code blocks), and Mermaid validation (`--strict-warnings`).
2. Run the **full** build, lint/format, and test suite once.
3. Run a **quick spec checklist pass** (every in-scope `REQ-*`/`TC-*` covered, zero Non-Goals, invariants/error handling intact, diff stays within blast radius).
4. Fix any blocking issues found before opening the PR; note any minor follow-ups in the PR description.

### Phase 5: Commit, Push, Detailed PR & Review Watch
1. If all chunks of an Approved spec are complete, set the spec's `Status` to `Implemented` and stage it.
2. Commit staged changes with a concise Conventional Commit message (`feat(...)`, `fix(...)`, `chore(...)`) and push (`git push -u origin <branch>`).
3. Check for an existing PR (`gh pr view --json url,state`):
   - **No open PR:** open one via `gh pr create` using the **Detailed PR Description** template (playbook §6) covering what changed & why, spec/diagram/changelog decisions, verification results, `REQ-*`/`TC-*` coverage, deviations, and diff summary.
   - **Open PR exists:** update its description with `gh pr edit` (or post a brief update comment) so the PR always reflects the full current state.
4. **Start PR Review Watch:** Launch a background `gh event listen` task on the PR URL (playbook §7) listening for `com.github.pull_request.review.submitted.v1,com.github.pull_request.state.changed.v1` so review submissions wake you up automatically. *(Start the listener before notifying so no early review event is missed.)*
5. **Notify User for Review (macOS):** Once the PR is open/updated and the watcher is active, send a macOS desktop notification (with sound) and open the PR URL in the default browser (playbook §7) so the user can review immediately while the agent is listening. *(Best-effort; skip gracefully on non-macOS or headless hosts.)*
6. Reply in chat using the **Brief Chat Handoff** (playbook §6 — 3–5 lines: PR URL, checks, docs/spec status, watch/notification status, and any open/deferred items). **Do not repeat the PR description or generate a lengthy report in chat.** Never auto-merge.
7. **Reactive Review Loop (PR-First Replies):** When `gh event listen` wakes you up:
   - Fetch the submitted review (`body`, `state`) and its inline comments via `gh api` (playbook §7), and **verify the exact anchored code** (`path`, `line`/`original_line`, `diff_hunk`, plus surrounding file lines) for every comment before interpreting or acting—explicitly flag on the PR thread if the anchored resource/line differs from what the comment references.
   - **Always respond automatically on the GitHub PR, not just in the CLI:** Post replies to **every** inline comment thread (`gh api .../comments/<comment_id>/replies`) and post a PR comment (`gh pr comment`) for non-empty top-level `review.body` feedback **automatically without asking for permission to comment**. Keep CLI/chat output to a **1-line status pointer**—do not duplicate PR replies in the terminal.
   - **Merged / Closed:** Stop watching and send a 1-line confirmation.
   - **Clear, in-scope change request:** Implement, verify, commit, push, reply on each PR comment thread (with commit SHA & summary) and `gh pr comment` if `review.body` had general feedback, re-arm `gh event listen`, notify the user (macOS alert + open PR URL; playbook §7), and emit a 1-line CLI status.
   - **Questions / clarifications (no code change) or Spec drift / Non-Goal / design trade-off:** Do **not** silently alter contracts—post the full answer or trade-off options directly on the PR (inline reply and/or `gh pr comment`), re-arm `gh event listen`, notify the user (macOS alert + open PR URL), and emit a 1-line CLI pointer while waiting for direction.
   - **Timeout (exit `8`) or preview unavailable:** Notify the user briefly and offer to re-arm or fall back to `/schedule` polling.
