# Chunk Playbook

Load this playbook in **Phase 2** and keep it open through **Phase 5**. It defines chunk sizing, the SDD Spec / Mermaid / Changelog decision gates, and the exact formats to present at each gate and in the auto-opened PR.

## 1. Chunk Sizing Heuristics

A good chunk is something a Staff reviewer can fully understand in **5–10 minutes**.

| Heuristic | Target |
| :--- | :--- |
| Changed lines (code + tests) | ~50–250; hard ceiling ~400 |
| Files touched | Usually <= 6 |
| Concepts introduced | One (a type, a contract, an adapter, a wiring step, or a bounded bugfix) |
| Standalone health | Builds, lints, and passes all tests on its own |
| Traceability | Delivers named `REQ-*` / `TC-*` (or scoped fix + regression test) |

### Preferred Slicing Order
1. **Contracts & domain types first:** public types, error hierarchy, validation, and their unit tests. Small, high-leverage, easy to review.
2. **Core behavior next:** the main happy path plus its invariants.
3. **Failure modes:** Section 5 failure-matrix behavior and negative `TC-*`.
4. **Integration, wiring & docs last:** adapters, I/O, configuration, CLI/API entry points, integration tests, plus any SDD spec / Mermaid diagram / `README.md` changelog updates.

Prefer **vertical slices** (one capability end-to-end) when requirements are independent; prefer **layered slices** (above order) when later requirements depend on shared contracts. Small, focused iterative changes (e.g., an IAM binding fix + unit test + spec/README update) may cleanly fit in **1 chunk**.

### Anti-Patterns
- One mega-chunk "because it's all related."
- A "tests only" chunk at the end. Tests ship with the code they prove.
- Chunks that only make sense after a later chunk lands.
- Mixing mechanical changes (renames, moves) with behavior changes. Put mechanical changes in their own chunk.

---

## 2. Spec Update, Mermaid & Changelog Gates

Evaluate all three gates during **Phase 1** and declare the decisions in the **Chunk Plan**.

### A. SDD Spec Update Decision Bar
Follow the SDD **Spec Altitude Rule**—specs capture contracts and architectural decisions, never granular code mechanics:

| Update the Spec? | Criteria |
| :--- | :--- |
| **Yes (Required)** | Changes a public API/CLI/schema/input/output/IAM role (§4), adds/modifies a `REQ-*` (§3), alters a Key Design Decision or architecture boundary (§1), adds/changes an invariant or failure mode (§5), or adds/changes an observable `TC-*` (§6). |
| **No (Skip)** | Private helper refactors, internal variable/file renames, formatting, logging tweaks, comment edits, or test-only hardening that preserve all existing contracts and invariants. |

When updating a spec: keep zero application code blocks, keep tables compact (<= 4 columns), and preserve the spec's existing formatting.

### B. Mermaid Diagram Maintenance Gate
- Whenever a change alters system topology, trust boundaries, IAM roles shown on edges, data/control flows, or component wiring, update **every affected Mermaid diagram** in `specs/*.md` and `README.md`.
- Strictly retain the `mermaid-diagrams` **Obsidian Violet dark-mode** pattern (`%%{init: ...}%%` with `"theme": "base"`, `"darkMode": true`, obsidian `themeCSS`, Obsidian Violet hex `classDef`/subgraph styles, double-quoted `\n` labels, zero raw HTML).
- Validate every modified file containing Mermaid via:
  ```bash
  python3 ~/.gemini/config/skills/mermaid-diagrams/scripts/validate_mermaid.py --strict-warnings <file.md>
  ```

### C. Project `README.md` Features & Changelog Gate
Every development change must keep the project/module `README.md` accurate with:
1. **Current Features / Capabilities:** Update the existing capabilities/features list if a feature was added, changed, or removed.
2. **Project Changelog / Iterations:** Maintain a concise reverse-chronological `## Changelog` section in `README.md` (create it near the bottom if absent):

```markdown
## Changelog

| Date | Change | Scope / Details |
| :--- | :--- | :--- |
| `YYYY-MM-DD` | **<Short feature or iteration title>** | <1 crisp sentence on what changed and why; reference `Spec NN` if applicable.> |
```

Keep entries high-signal (one row per meaningful iteration/PR, never raw commit-log dumps).

---

## 3. Chunk Plan Template

```markdown
## Chunk Plan: <Spec NN / Change Title>

**Branch:** `<feat|fix|chore>/<slug>` (<new branch from main | reusing active PR branch>)
**Governing Spec:** `specs/NN_<feature>.md` (<Approved | Implemented>) · **Depends On:** <satisfied / none>
**Spec Update Decision:** <Update §1, §4, §6 (<why>) | No spec update needed (<why>)>
**Mermaid / README Plan:** <Update diagram in specs/NN + README.md | No diagram change> · Update `README.md` features & `## Changelog`
**Commands:** targeted tests `<cmd>` · full tests `<cmd>` · build `<cmd>` · lint `<cmd>`

| # | Chunk | Delivers | Proves | Est. Lines | Files |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | <Short name> | REQ-01, REQ-02 | TC-001, TC-002 | ~120 | <paths> |
| 2 | <Short name> | REQ-03 + README Changelog | TC-003, TC-004 | ~140 | <paths> |

**Coverage check:** all N `REQ-*` and M `TC-*` assigned exactly once. <or scoped iteration mapping>
**Drift found during planning:** <none / Spec-Drift Report below>
**Review mode:** per-chunk approval (default) · or batch after chunk <k>?
```

---

## 4. Chunk Report Format

```markdown
## Chunk <i>/<n>: <Short name>

**Summary:** <1–2 sentences on what changed and why>
**Delivers:** <REQ-01, REQ-02 | Scoped iteration> · **Proves:** <TC-001, TC-002 | Regression test>

| Check | Command | Result |
| :--- | :--- | :--- |
| Build | `<cmd>` | PASS |
| Lint/format | `<cmd>` | PASS |
| Targeted tests | `<cmd>` | PASS (12 passed) |
| Mermaid validator *(if touched)* | `validate_mermaid.py --strict-warnings` | PASS |

**Notable decisions:** <private design choices the spec left open; none that alter the contract>
**Out of scope / deferred:** <anything intentionally left for a later chunk>

<full `git diff` of this chunk, unstaged changes only, including intent-to-add new files>

Approve to stage this chunk and continue to chunk <i+1>, request changes, or switch to batch mode.
```

---

## 5. Spec-Drift Report

Raise this the moment the spec cannot be followed as written. Do not code around it.

```markdown
## Spec Drift: <short title>

**Spec reference:** REQ-04 / §4 Contract / Invariant #2
**What the spec says:** <quote or paraphrase>
**What reality forces:** <codebase fact, contradiction, or ambiguity, with file links>

| Option | Consequence | Spec change? |
| :--- | :--- | :--- |
| A. <option> (Recommended) | <trade-off> | <none / amend REQ-04> |
| B. <option> | <trade-off> | <...> |

**Paused at:** Chunk <i>, before <step>. No further edits until you decide.
```

If the chosen option changes the contract, amend the spec at SDD contract altitude and get user sign-off before continuing.

---

## 6. Independent Reviewer Prompt

Use this verbatim (with paths filled in) when launching the fresh-context, read-only review subagent in Phase 4. Do not include your own implementation notes. The point is an unbiased audit.

```text
You are a strict Staff Engineer performing a read-only review. You must not edit,
create, stage, or delete any files.

Spec (the contract): <abs path to specs/NN_feature.md>
Review rubric: <abs path to spec-driven-development/references/staff_review_rubric.md>
Repository root: <abs path>
Base branch: <main | master>

1. Read the rubric, then the full spec.
2. Inspect `git diff --cached`, `git diff <base>...HEAD`, `git diff`, and `git status`
   (including untracked files).
3. Run the project's build, lint, and test commands: <cmds>.
4. Audit every changed line against every REQ-*, TC-*, Non-Goal, invariant, and
   failure mode, plus the rubric's checklist. Also verify:
   - Whether any contract/decision-level change properly updated the spec without
     introducing application code blocks or granular noise.
   - Whether affected Mermaid diagrams remain accurate and Obsidian Violet valid.
   - Whether `README.md` reflects current features and includes the iteration changelog entry.
5. Return exactly the rubric's Required Review Output Format: Verdict, Spec
   Traceability Matrix, Findings by severity with file:line locations, and Strengths.
```

---

## 7. PR Body & Final Sign-Off Package

Use this structure both for the `gh pr create --body` content and the final message posted to the user:

```markdown
## Sign-Off & PR Ready: <Spec NN / Change Title>

**Pull Request:** <PR URL> (`<branch>` -> `<base>`) · *Ready for your review (not auto-merged)*
**Verdict from independent review:** APPROVE / REQUEST CHANGES (<self-review if no subagent>)
**Full verification:** build PASS · lint PASS · tests PASS (<n> passed, <m> skipped) · mermaid PASS/N/A

### Spec, Diagram & Changelog Decisions
- **SDD Spec:** <Updated `specs/NN_...md` (§1, §4, §6) | No spec update needed — <reason>>
- **Mermaid Diagrams:** <Updated & validated (`--strict-warnings`) | No topology/flow changes>
- **README Changelog:** Updated features & `## Changelog` in `README.md`

### Traceability
| ID | Status | Source | Test |
| :--- | :--- | :--- | :--- |
| REQ-01 | PASS | `path/to/file.ext:L10-L40` | — |
| TC-001 | PASS | — | `path/to/test.ext:L5-L30` |

### Review Findings & Resolution
| Severity | Finding | Resolution |
| :--- | :--- | :--- |
| Major | <finding> | Fixed in follow-up chunk <k> |
| Minor | <finding> | Deferred (your call) |

### Deviations from Spec
<None, or each deviation with the decision that authorized it>

### Diff Summary
<`git diff --stat <base>...HEAD`>
```
