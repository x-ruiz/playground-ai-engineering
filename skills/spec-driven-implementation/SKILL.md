---
name: spec-driven-implementation
description: >-
  Staff Software / Platform Engineer development workflow for ANY repository that contains
  a Spec-Driven Development (SDD) spec file in the root or any subdirectory (`specs/*.md`,
  `**/specs/*.md`). Trigger this skill for ALL development work in such repositories—whether
  implementing an Approved spec from scratch, iterating on an existing feature, fixing a bug,
  or making infra/IAM/config changes. Surveys the repo read-only, opens (or reuses) a feature
  branch, decides at SDD contract altitude whether the spec needs updating (logging only
  contract/decision-level changes, never granular noise), proposes a small numbered Chunk Plan,
  implements one reviewable tested chunk at a time, updates affected Mermaid diagrams in the
  Obsidian Violet pattern, maintains a project features & iterations changelog in `README.md`,
  runs full verification plus an independent read-only Staff Rubric review, and pushes the
  feature branch + automatically opens (or updates) a PR for user review.
---

# Spec-Driven Implementation

Governs **all engineering development** in any repository containing SDD specs (`specs/*.md` at the repo root or in any subdirectory `**/specs/*.md`)—both greenfield implementation of an **Approved** spec and iterative follow-up changes (enhancements, fixes, infra/IAM updates). The agent operates like a Staff Software / Platform Engineer: it plans before typing, ships small reviewable chunks on a feature branch, keeps specs/diagrams/changelogs accurately synchronized without adding noise, never grades its own homework, and opens a PR for review.

This skill is the implementation counterpart of `spec-driven-development` (which drafts specs and reviews user-written diffs). Invoking this skill—or working on a repo containing SDD specs when asked to code—opts the agent into writing implementation, test, and doc updates under these guardrails.

## Reference Assets
- **Chunk Playbook (Required for Phases 2–5):** [references/chunk_playbook.md](./references/chunk_playbook.md) — Chunk sizing heuristics, Spec-Update & Mermaid/Changelog gates, Chunk Plan template, per-chunk report format, spec-drift report, independent reviewer prompt, and PR / Sign-Off package.
- **SDD Staff Review Rubric (Required for Phase 4):** [../spec-driven-development/references/staff_review_rubric.md](../spec-driven-development/references/staff_review_rubric.md) — Audit checklist and severity tiers used by the independent reviewer.
- **Mermaid Pattern (Required when touching diagrams):** [../mermaid-diagrams/SKILL.md](../mermaid-diagrams/SKILL.md) — Obsidian Violet dark-mode palette, `%%{init}%%` JSON header, and `scripts/validate_mermaid.py`.

## Non-Negotiable Guardrails
1. **Trigger on every spec-backed repo.** Before coding in any repository, check for `specs/*.md` at the repo root or subdirectories (`**/specs/*.md`). When present, follow this workflow. For greenfield spec builds, refuse to implement a spec whose `Status` is not `Approved` or whose `Depends On` specs are unmet (hand back to `spec-driven-development`).
2. **The spec is the contract.** Implement Section 4 public contracts, Section 5 invariants/failure modes, and Section 6 `TC-*` behaviors faithfully. Never implement a Non-Goal. Never silently invent contract behavior.
3. **Spec-update altitude discipline (Black-Box Boundary Rule).** On **every** development change, ask: *Would a downstream consumer, security auditor, or `TC-*` notice this change?*
   - **Update the spec** only for Spec-Level boundary changes: public contracts/APIs/inputs/outputs/IAM scopes (§4), functional requirements (`REQ-*`), key design decisions (§1), cost/security invariants or failure modes (§5), observable `TC-*` acceptance cases (§6), or system topology.
   - **Do NOT update the spec** for Code-Level internals: moving values between `.tf` and Terragrunt `inputs`, HCL `locals`/`for_each`/`depends_on` wiring, private helper refactors, internal variable/file renames, shell one-liners, third-party action internals, one-time `moved {}` migration shims, log/PR truncation limits, formatting, or test-only cleanups. Keep specs to **at most 1** Mermaid diagram; put extra diagrams and runbooks in `README.md`.
4. **Spec-drift circuit breaker.** If a spec is ambiguous, contradictory, or impossible to satisfy against the real codebase, **stop immediately** and present a Spec-Drift Report (see playbook) with options before continuing.
5. **One chunk at a time, approval-gated.** Never start chunk *N+1* until chunk *N* is approved—unless the user explicitly opts into batch mode (or the entire task fits in a single small chunk). Failing checks and spec drift always halt the loop.
6. **Feature branch + automated PR (never push to default branch, never auto-merge).**
   - Never commit or push directly to `main` / `master`.
   - Create a descriptive feature branch (`feat/<slug>`, `fix/<slug>`, `chore/<slug>`) for new development—or **reuse and push to the same open feature branch** when iterating on the same related change.
   - Stage each approved chunk with `git add` during Phase 3 so unstaged `git diff` always isolates the active chunk. Never force-push (`git push --force`) or rewrite shared history (`git reset --hard`) without explicit user consent.
   - Once verified, commit, push, and **automatically open a PR** (or update the existing PR on that branch) via `gh pr create` and post the PR URL for the user to review. Never auto-merge.
7. **Tests, Changelog & Mermaid diagrams travel with code.**
   - Every chunk ships tests covering its `REQ-*`/`TC-*` or bugfix regression.
   - Every development change updates the project's `README.md` **Features & Changelog** section (creating it if absent) so the README reflects current capabilities and a concise log of iterations.
   - Whenever topology, boundaries, flows, or IAM/wiring change, update affected **Mermaid diagrams** in specs and `README.md` strictly retaining the `mermaid-diagrams` **Obsidian Violet dark-mode** pattern, and validate with `validate_mermaid.py --strict-warnings`.
8. **Stay in the blast radius.** No drive-by refactors, reformatting of untouched files, or unrequested dependency upgrades.

---

## Workflow

### Phase 1: Pre-Flight & Branch Setup (Read-Only Repo Survey)
1. **Discover specs:** Search the repo root and subdirectories for `specs/*.md` (`**/specs/*.md`). Identify the spec(s) governing the module or component being changed.
   - For greenfield spec implementation, confirm `Status: Approved` and that all `Depends On` specs are satisfied.
   - For iterative changes/fixes on an already-implemented component, read the governing spec(s) and `README.md` to ground contracts, invariants, diagrams, and existing changelog structure.
2. **Inspect codebase:** Read build/package manifests, module layout, test conventions, lint/format tooling, and the files affected by the change. Identify exact commands for targeted tests, full tests, build, and lint/format.
3. **Check git & branch state:**
   - Verify the working tree has no unrelated dirty changes (if dirty with unrelated work, ask the user before proceeding).
   - Check the active branch (`git branch --show-current`):
     - If on `main`/`master` (or an unrelated branch), create and switch to a clean feature branch (`feat/<slug>`, `fix/<slug>`, `chore/<slug>`) from the updated default branch before making edits.
     - If already on an active feature branch for **the same related change**, stay on it so new commits update the existing PR.
4. **Decide spec, diagram, and changelog impact:** Explicitly determine (a) whether the SDD spec warrants a contract/decision-level update or no update, (b) whether any Mermaid diagrams in specs/`README.md` need updating, and (c) what `README.md` feature/changelog entry is needed.

### Phase 2: Chunk Plan (Approval Gate)
1. Read [references/chunk_playbook.md](./references/chunk_playbook.md).
2. Propose a numbered **Chunk Plan** using the playbook template: typically **1–6 chunks of ~50–250 changed lines each**, ordered so each chunk builds, passes tests, and leaves the codebase coherent on its own.
3. Include in the plan:
   - Branch name (new or reused)
   - `REQ-*`/`TC-*` coverage table (for full spec builds) or scoped change mapping (for iterations)
   - **Spec Update Decision** (`Update <spec §...>` or `No spec update — <reason>`)
   - **Mermaid & README Changelog Plan** (which diagrams and README changelog/feature sections will be updated)
4. Wait for the user to approve or adjust the plan (and confirm per-chunk approval vs. batch mode for multi-chunk plans).

### Phase 3: Chunk Loop (Repeat per Chunk)
1. **Implement** only the approved scope for this chunk: code + tests, plus any planned SDD spec update, Obsidian Violet Mermaid diagram update, or `README.md` feature/changelog update assigned to this chunk.
2. **New files:** run `git add -N <new-file>` (intent-to-add) so they appear in `git diff` alongside modified files.
3. **Verify** with targeted build, lint/format, and tests—plus `mermaid-diagrams/scripts/validate_mermaid.py --strict-warnings` on every touched file containing a Mermaid block. Fix failures within scope; trigger the drift circuit breaker if a fix contradicts the spec.
4. **Present** a Chunk Report (playbook format): summary, `REQ-*`/`TC-*` delivered, check results, notable decisions, and the chunk's `git diff`.
5. **Gate:** on approval, stage the chunk with `git add` and continue. On requested changes, revise within the same chunk and re-present. On rejection, ask how to proceed without discarding work silently.

### Phase 4: Final Verification Gate
1. Confirm `README.md` reflects current features + the new iteration changelog entry, any required SDD spec update is at contract altitude (no application code blocks or granular noise), and all modified Mermaid diagrams pass `validate_mermaid.py --strict-warnings`.
2. Run the **full** build, lint/format, and test suite. Report exact commands and results.
3. Launch an **independent, fresh-context, read-only reviewer** (subagent with no edit permissions) using the playbook prompt to audit `git diff --cached` (plus any earlier commits on the active feature branch via `git diff <base>...HEAD`) against the spec and `staff_review_rubric.md`. If no subagent is available, perform a deliberate separate pass clearly labeled as a self-review.
4. Triage findings: fix `Blocker` and `Major` items as small follow-up chunks (same approval gate); list `Minor`/`Nit` items for the user to accept or defer.

### Phase 5: Commit, Push & Auto-Open PR (Sign-Off Package)
1. If all chunks of an Approved spec are now complete, update the spec's `Status` to `Implemented` (if not already done in the final chunk) and stage it.
2. Commit staged changes on the feature branch with a concise Conventional Commit message (`feat(...)`, `fix(...)`, `chore(...)`).
3. Push the feature branch (`git push -u origin <branch>`).
4. Check if an open PR already exists for this branch (`gh pr view --json url,state`):
   - **No open PR yet:** automatically open one with `gh pr create` populated with the Sign-Off summary (summary, spec update decision, traceability/checks, Mermaid & changelog updates, reviewer verdict).
   - **Open PR already exists (same related change):** push updates the PR automatically; refresh the PR description or post a concise update comment if scope evolved.
5. Present the **PR URL** and **Final Sign-Off Package** (playbook format) for the user to review and merge. Never merge the PR automatically.
