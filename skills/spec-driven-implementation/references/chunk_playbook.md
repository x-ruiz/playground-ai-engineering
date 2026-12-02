# Chunk Playbook

Operational reference for **Phases 2–5** of `spec-driven-implementation`. Keeps chat concise (low token usage) while putting the complete, detailed record in the GitHub PR description.

## 1. Chunk Sizing Heuristics

Target small, self-contained chunks digestible in **5–10 minutes**:
- **Size:** ~50–250 changed lines (hard ceiling ~400), usually `<= 6` files, **one concept** per chunk.
- **Health:** Builds, lints, and passes tests standalone; ships tests with the code they prove.
- **Slicing order:** (1) Contracts & domain types -> (2) Core behavior & invariants -> (3) Failure modes & negative `TC-*` -> (4) Integration, wiring, and docs/changelog. Use vertical slices for independent features, layered slices for shared contracts. Focused fixes may cleanly fit in **1 chunk**.
- **Multi-PR rule:** If the plan totals over ~800 changed lines or 15 files (e.g. ~1,200 lines across 5 chunks), group chunks into 2+ PRs, each independently green and under budget, and open them in dependency order.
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
- **PR Watch:** Listening for reviews via `gh event listen` (timeout `30m`; stops on merge/close) · macOS alert sent & PR opened in browser
- **Open / Deferred:** <None, or 1–2 concise bullets requiring your call>
```

---

## 7. PR Review Watch & Notification

After opening or updating the PR, start the watcher **first** (it only delivers events after it attaches), then notify. Use the bundled script (`./scripts/pr_watch.sh`, relative to the skill directory):

```bash
pr_watch.sh listen https://github.com/<owner>/<repo>/pull/<number>   # background task, 30m timeout
pr_watch.sh notify https://github.com/<owner>/<repo>/pull/<number> ready   # or: fixed | replied
```

- **Execution:** Run `listen` as a background task (it needs network/config outside the sandbox). Do not poll; end the turn after the handoff and wait for the wakeup. If comments may already exist, inspect the PR once after launching.
- **Notify kinds:** `ready` (PR opened/updated), `fixed` (review fixes pushed, re-arm first), `replied` (answered, awaiting your decision). Best-effort; skipped off macOS.
- **On wakeup (exit `0`):** parse the CloudEvent line (`type`, `data.api_url`):
  1. `...state.changed.v1`: `gh pr view <n> --json state,mergedAt`. If `MERGED`/`CLOSED`, stop and post a 1-line confirmation; otherwise re-arm.
  2. `...review.submitted.v1`: fetch the review and its inline comments:
     ```bash
     gh api repos/<owner>/<repo>/pulls/<number>/reviews/<review_id>
     gh api repos/<owner>/<repo>/pulls/<number>/reviews/<review_id>/comments
     ```
     - **Anchor check (mandatory):** for each inline comment read `path`, `line`/`original_line`, `start_line`, `diff_hunk` and the surrounding file lines. Ground the answer in the exact commented symbol, and say on that thread if the comment seems to refer to a different resource or line.
     - **PR-first replies (automatic, no permission prompt):** reply to **every** inline thread and post `review.body` feedback on the timeline; never reply only in chat:
       ```bash
       gh-bot <key> api repos/<owner>/<repo>/pulls/<number>/comments/<comment_id>/replies -f body="<concise reply; cite commit SHA if fixed>"
       gh-bot <key> pr comment <number> --body "<concise response to review feedback>"
       ```
     - **Clear in-scope fix:** apply, verify, commit, push, update the PR description if scope changed, reply on each thread, re-arm `listen`, `notify … fixed`.
     - **Question, spec drift, Non-Goal conflict or design trade-off:** do not silently alter the spec; post the full answer or options on the PR, re-arm, `notify … replied`.
     - **Chat budget:** one status line only (e.g. `PR #<n>: addressed <k> comment(s) (<sha>), replied on GitHub, watch re-armed.`).
- **On timeout (exit `8`) or preview unavailable:** report briefly and offer to re-arm or fall back to `/schedule` polling (which also covers plain top-level PR comments).
