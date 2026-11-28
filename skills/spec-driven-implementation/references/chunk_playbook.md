# Chunk Playbook

Operational reference for **Phases 2–5** of `spec-driven-implementation`. Keeps chat concise (low token usage) while putting the complete, detailed record in the GitHub PR description.

## 1. Chunk Sizing Heuristics

Target chunks a Staff reviewer can digest in **5–10 minutes**:
- **Size:** ~50–250 changed lines (hard ceiling ~400), usually `<= 6` files, **one concept** per chunk.
- **Health:** Builds, lints, and passes tests standalone; ships tests with the code they prove.
- **Slicing order:** (1) Contracts & domain types -> (2) Core behavior & invariants -> (3) Failure modes & negative `TC-*` -> (4) Integration, wiring, and docs/changelog. Use vertical slices for independent features, layered slices for shared contracts. Focused fixes may cleanly fit in **1 chunk**.
- **Avoid:** Mega-chunks, separate "tests-only" chunks, or mixing mechanical renames with behavior changes.

---

## 2. Spec, Mermaid & Changelog Gates

Evaluate in Phase 1 and declare in the Chunk Plan:
- **SDD Spec (Contract Altitude):** Update **only** for §1 design/topology decisions, §3 `REQ-*`, §4 public contracts/inputs/outputs/IAM, §5 invariants/failure modes, or §6 `TC-*`. Skip for internal refactors, locals/wiring, renames, formatting, migration shims, or test-only hardening. Keep zero app code blocks and `<= 4` table columns.
- **Mermaid Diagrams:** Update affected diagrams in `specs/*.md` and `README.md` whenever topology, boundaries, IAM edges, or flows change. Keep the `mermaid-diagrams` **Obsidian Violet dark-mode** pattern (`theme: base`, `darkMode: true`, obsidian `themeCSS`, double-quoted `\n` labels, zero raw HTML) and validate:
  ```bash
  python3 ~/.gemini/config/skills/mermaid-diagrams/scripts/validate_mermaid.py --strict-warnings <file.md>
  ```
- **`README.md` Features & Changelog:** Update the features list if capabilities changed, and prepend one high-signal row (never raw commit dumps) to `## Changelog` (create near bottom if absent):
  ```markdown
  ## Changelog

  | Date | Change | Scope / Details |
  | :--- | :--- | :--- |
  | `YYYY-MM-DD` | **<Short title>** | <1 crisp sentence on what changed and why; cite `Spec NN` if applicable.> |
  ```

---

## 3. Compact Chunk Plan Template

```markdown
## Chunk Plan: <Spec NN / Change Title>

- **Branch:** `<feat|fix|chore>/<slug>` (<new from main | reusing active PR>) · **Spec:** `specs/NN_<feature>.md` (<Approved | Implemented>)
- **Spec / Mermaid / README:** <Update spec §... | No spec update (<reason>)> · <Update diagrams | No diagram change> · Update `README.md` `## Changelog`
- **Commands:** targeted `<cmd>` · full `<cmd>` · build `<cmd>` · lint `<cmd>`

| # | Chunk | Delivers / Proves | Est. | Files |
| :--- | :--- | :--- | :--- | :--- |
| 1 | <Short name> | REQ-01, TC-001 | ~120 | `<paths>` |
| 2 | <Short name> | REQ-02, TC-002 + README | ~140 | `<paths>` |

**Drift:** <none | see Spec-Drift Report> · **Mode:** per-chunk approval (default) or batch?
```

---

## 4. Compact Chunk Update (Chat — No Raw Diff Dumps)

Keep per-chunk updates short so chat context stays lean across turns. Do **not** paste raw `git diff` output unless the user asks for it.

````markdown
### Chunk <i>/<n>: <Short name>
- **Summary:** <1–2 crisp sentences on what changed and why>
- **Covers:** <REQ-01, TC-001 | Scoped fix + regression test>
- **Checks:** build PASS · lint PASS · targeted tests PASS (<n> passed) · mermaid PASS/N/A
- **Decisions / Deferred:** <only non-obvious private decisions or items deferred; omit if none>

```text
<`git diff --stat` output (with `git add -N` on new files)>
```

Approve to stage and continue to chunk <i+1>, request changes, or switch to batch mode.
````

---

## 5. Spec-Drift Report

Stop immediately when the spec cannot be implemented as written:

```markdown
## Spec Drift: <short title>
- **Ref:** <REQ-04 / §4 / Invariant #2> · **Paused at:** Chunk <i>
- **Spec says:** <brief quote/paraphrase>
- **Reality:** <codebase fact or contradiction with file link>

| Option | Trade-off | Spec change? |
| :--- | :--- | :--- |
| A. <option> (Recommended) | <consequence> | <none / amend §...> |
| B. <option> | <consequence> | <...> |
```

---

## 6. Opt-In Independent Reviewer Prompt (Phase 4 — Only When Requested)

**Default:** Do **not** spawn a subagent in Phase 4—run a quick parent checklist pass instead to save tokens. Use this prompt **only** when the user explicitly asks for an independent review (pass already-verified test results so the reviewer never re-runs passing suites, and require exception-only output):

```text
Strict Staff Engineer read-only review. Do NOT edit, create, stage, or delete files.

Spec: <abs path to specs/NN_feature.md>
Rubric: <abs path to spec-driven-development/references/staff_review_rubric.md>
Repo: <abs path> · Base: <main | master>
Already verified by author (do not re-run unless you suspect a gap): <exact build/lint/test results>

1. Read the rubric and spec, then inspect `git diff --cached`, `git diff <base>...HEAD`, and `git status`.
2. Audit changed lines against REQ-*, TC-*, Non-Goals, invariants, failure modes, rubric checklist, spec-altitude discipline (no app code blocks / granular noise), Mermaid Obsidian Violet validity, and README changelog.
3. Keep your response concise and exception-focused:
   - Verdict: APPROVE or REQUEST CHANGES (1 sentence)
   - Coverage gaps: list ONLY PARTIAL/MISSING/FAIL REQ-* or TC-* (or "All in-scope REQ/TC covered")
   - Findings: Blocker / Major / Minor only with `file:line`, spec ref, issue, and expected behavior (skip Nits unless high-value; skip lengthy Strengths prose).
```

---

## 7. Detailed PR Description & Brief Chat Handoff (Phase 5)

Put **all detail in the GitHub PR** (`gh pr create --body-file -` or `gh pr edit`) so GitHub holds the durable review artifact without bloating chat tokens.

### A. GitHub PR Body Template (`gh pr create` / `gh pr edit`)

````markdown
## Summary
<2–4 crisp bullets explaining what changed, why, and the architectural/behavioral impact.>

## Spec, Diagram & Changelog Decisions
- **Governing Spec:** `specs/NN_<feature>.md` — <Updated §... (<why>) | Status -> Implemented | No spec update (<reason>)>
- **Mermaid Diagrams:** <Updated & validated (`--strict-warnings`) | No topology/flow changes>
- **README:** Updated features & `## Changelog`

## Verification
- **Build:** `<cmd>` — PASS
- **Lint/Format:** `<cmd>` — PASS
- **Tests:** `<cmd>` — PASS (<n> passed, <m> skipped)
- **Mermaid Validator:** PASS / N/A
- **Review:** <Self-audit PASS | Opt-in independent review: APPROVE/REQUEST CHANGES>

## Traceability / Scope Coverage
| ID / Area | Status | Source | Test |
| :--- | :--- | :--- | :--- |
| REQ-01 / TC-001 | PASS | `path/to/file.ext` | `path/to/test.ext` |

*(For small non-spec iterations, replace the table with a 2–3 bullet list of scoped changes + regression tests.)*

## Review Findings & Resolution
<None, or compact bullets: `Major: <issue> — fixed in follow-up chunk`; `Minor: <issue> — deferred (reviewer's call)`.>

## Deviations from Spec
<None, or each authorized deviation and its rationale.>

## Diff Summary
```text
<`git diff --stat <base>...HEAD`>
```
````

### B. Final Chat Message (Strictly Brief — Never Repeat the PR Body)

Reply in chat with **only** 3–5 lines:

```markdown
PR ready for review: <PR URL> (`<branch>` -> `<base>`, not auto-merged)
- **Verification:** build PASS · lint PASS · tests PASS (<n> passed) · <self-audit PASS | opt-in review APPROVE>
- **Docs/Spec:** <1-line note on spec status/update, diagrams, README changelog>
- **Open / Deferred:** <None, or 1–2 concise bullets requiring your call>
```
