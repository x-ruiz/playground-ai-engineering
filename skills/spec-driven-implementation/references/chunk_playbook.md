# Chunk Playbook

Operational reference for **Phases 2–5** of `spec-driven-implementation`. Keeps chat concise (low token usage) while putting the complete, detailed record in the GitHub PR description.

## 1. Chunk Sizing Heuristics

Target small, self-contained chunks digestible in **5–10 minutes**:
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

## 6. Detailed PR Description & Brief Chat Handoff (Phase 5)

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

## Traceability / Scope Coverage
| ID / Area | Status | Source | Test |
| :--- | :--- | :--- | :--- |
| REQ-01 / TC-001 | PASS | `path/to/file.ext` | `path/to/test.ext` |

*(For small non-spec iterations, replace the table with a 2–3 bullet list of scoped changes + regression tests.)*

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
- **Verification:** build PASS · lint PASS · tests PASS (<n> passed)
- **Docs/Spec:** <1-line note on spec status/update, diagrams, README changelog>
- **PR Watch:** Listening for reviews via `gh event listen` (timeout `30m`; stops on merge/close)
- **Open / Deferred:** <None, or 1–2 concise bullets requiring your call>
```

---

## 7. Automatic PR Review Watch (`gh event listen`)

After opening or updating the PR in Phase 5, automatically start a background event listener (instead of polling) so new review submissions wake the agent up reactively while the conversation is active:

```bash
gh event listen \
  --resource https://github.com/<owner>/<repo>/pull/<number> \
  --event com.github.pull_request.review.submitted.v1,com.github.pull_request.state.changed.v1 \
  --timeout 30m
```

- **Execution:** Run via `run_command` with `WaitMsBeforeAsync: 500` (so it backgrounds immediately; `gh` requires network/config outside the sandbox). Do **not** poll in a loop—end your turn after the Brief Chat Handoff and wait for reactive wakeup when the command exits.
- **No replay guarantee:** `gh event listen` only delivers events occurring after it attaches. If there may already be comments before attaching, inspect the PR once after launching.
- **On wakeup (exit `0`):** Parse the printed CloudEvent JSON line (`type`, `data.api_url`):
  1. `com.github.pull_request.state.changed.v1`: Check `gh pr view <number> --json state,mergedAt`. If `MERGED` or `CLOSED`, stop watching and post a 1-line confirmation. Otherwise re-arm.
  2. `com.github.pull_request.review.submitted.v1`: Fetch the review and its inline comments:
     ```bash
     gh api repos/<owner>/<repo>/pulls/<number>/reviews/<review_id>
     gh api repos/<owner>/<repo>/pulls/<number>/reviews/<review_id>/comments
     ```
     - **Anchor check (mandatory before acting):** For every inline comment, inspect `path`, `line`/`original_line`, `start_line`, and `diff_hunk`, and read the surrounding lines in the file. Ground your analysis in the exact resource/symbol on the commented line—never guess from nearby blocks—and explicitly call out if the comment appears to refer to a different resource or line than the one it is anchored on.
     - **Clear, in-scope review fix:** Apply the fix, run verification, commit & push to the PR branch, update the PR description if scope changed, reply to each addressed inline thread (`gh api repos/<owner>/<repo>/pulls/<number>/comments/<comment_id>/replies -f body="..."`), post a 2–3 line chat update, and **re-arm** `gh event listen`.
     - **Spec drift, Non-Goal conflict, or design question:** Do **not** silently alter the spec or violate Non-Goals. Explain the trade-off / ask for confirmation in chat (and optionally reply on the PR thread), then wait for direction.
- **On timeout (exit `8`) or preview unavailable:** Do not loop silently. Report briefly in chat and offer to re-arm `gh event listen` or fall back to `/schedule` polling (which also covers plain top-level PR comments).
