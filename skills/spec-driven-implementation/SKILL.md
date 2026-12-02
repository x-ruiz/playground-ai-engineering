---
name: spec-driven-implementation
description: >-
  Staff-engineer workflow for ALL development in any repo containing SDD specs
  (`specs/*.md`, `**/specs/*.md`): implement Approved specs, iterate, fix bugs, change
  infra/config. Plans a chunked, approval-gated change on a feature branch, ships tested
  chunks, opens a detailed PR, and watches it for review comments.
---

# Spec-Driven Implementation

Governs **all engineering development** in repos with SDD specs: greenfield implementation of an **Approved** spec and iterative follow-ups. Work like a Staff Engineer: plan first, ship small tested chunks on a feature branch, keep specs/diagrams/changelog in sync, keep chat lean, put the detail in the PR. Counterpart of `spec-driven-development` (drafts specs, reviews user-written diffs).

## References (read on demand)
- [references/chunk_playbook.md](./references/chunk_playbook.md): chunk sizing, templates (plan, update, drift report, PR body, handoff), review-watch loop (§7). Read it at Phase 2.
- [../mermaid-diagrams/SKILL.md](../mermaid-diagrams/SKILL.md): only when touching diagrams.
- [scripts/pr_watch.sh](./scripts/pr_watch.sh): `listen <pr-url>` starts the review watcher; `notify <pr-url> ready|fixed|replied` sends the macOS alert and opens the PR.

## Guardrails
1. **Spec-backed repos only.** Check for `specs/*.md` before coding. Greenfield builds require `Status: Approved` and met `Depends On`; otherwise hand back to `spec-driven-development`.
2. **The spec is the contract.** Implement §4 contracts, §5 invariants/failure modes and §6 `TC-*`. Never implement Non-Goals or invent contract behavior.
3. **Update specs at contract altitude only** (design/topology, `REQ-*`, public contracts/IAM, invariants/failures, `TC-*`). Never for internals: locals, private refactors, renames, formatting, shims, test-only cleanups. `Implemented` specs are frozen: change them only via a newer spec. Run `spec-driven-development/scripts/check_spec.py` on any spec you touch.
4. **Spec-drift circuit breaker.** If the spec is ambiguous, contradictory or unimplementable, stop and post a Spec-Drift Report (playbook §5).
5. **Small chunks, approval-gated.** One chunk at a time unless the user opts into batch mode. A plan over ~800 changed lines or 15 files becomes one PR per chunk group. Failing checks or drift halt the loop.
6. **Feature branch + PR, never auto-merge.** Never commit to `main`/`master`; use `feat|fix|chore/<slug>` or the active feature branch. No force-push or `reset --hard` without consent. GitHub *writes* (`pr create|edit|comment`, review replies) go through `gh-bot <key> …` per the `github-bot-identity` skill, never silently as the user. Reads, `gh event listen` and `git push` stay plain.
7. **Tests, README changelog and Mermaid travel with code.** Every chunk ships tests for its `REQ-*`/`TC-*`. Keep README features and `## Changelog` current; validate touched diagrams with `validate_mermaid.py --strict-warnings`.
8. **Stay in the blast radius.** No drive-by refactors, reformatting or dependency upgrades.
9. **Lean chat, rich PR.** Never paste raw `git diff` (use `--stat` + bullets). Final reply is 3–5 lines (playbook §6B). Post all review replies on the PR itself, automatically, with no permission prompt, and keep chat to one status line. Batch independent reads/checks; don't re-read files or re-run passing checks.

## Workflow

**Phase 1: Pre-flight (read-only).** Find the governing spec and confirm status. Read `AGENTS.md`/`README.md` and manifests for build, lint, test commands (don't rediscover what `AGENTS.md` already states). Check `git status`/branch; pause on unrelated dirty changes; leave `main` for a feature branch. Decide spec / diagram / README impact.

**Phase 2: Chunk Plan (approval gate).** Read the playbook, present the compact plan (playbook §3: 1–6 chunks of ~50–250 lines, branch, `REQ-*`/`TC-*` mapping, decisions, commands), wait for approval and per-chunk vs batch mode.

**Phase 3: Chunk loop.** Implement only the approved chunk (`git add -N` new files), run targeted build/lint/tests (+ Mermaid validator if touched), fix in-scope failures, post a compact Chunk Update (playbook §4), then on approval `git add` and continue.

**Phase 4: Final verification.** Confirm README/changelog, contract-altitude spec edits (no app code blocks, `check_spec.py` clean) and diagram validation. Run the full build/lint/tests once, then a quick `REQ-*`/`TC-*`/Non-Goals checklist pass. Fix blockers.

**Phase 5: Commit, PR, watch.**
1. If an Approved spec is fully done, set `Status: Implemented` and stage it.
2. Conventional Commit, `git push -u`. If the spec has a `Tracking Issue` row, put `Closes #N` in the PR body.
3. `gh pr view --json url,state`: create the PR with the playbook §6A body, or `pr edit` the existing one.
4. Start the watcher **first** (`pr_watch.sh listen <url>` as a background task, no polling), then `pr_watch.sh notify <url> ready`.
5. Reply with the brief handoff (playbook §6B). Do not repeat the PR body.
6. On wakeup, follow playbook §7: anchor-check every inline comment, reply on the PR (inline + `pr comment` for review-body feedback), fix and push clear in-scope requests, answer questions or drift on the PR without altering contracts, re-arm the watcher, `notify … fixed|replied`. On merged/closed, stop with one line. On timeout (exit `8`), offer to re-arm or fall back to `/schedule`.
