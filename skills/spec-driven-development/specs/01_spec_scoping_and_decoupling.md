# Spec 01: Spec Scoping, Footprint & Decoupling Rules (+ `check_spec.py`)

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `skills/spec-driven-development` (rules + `scripts/check_spec.py`) · `skills/spec-driven-implementation` · Python stdlib |
| **Archetype / Tier** | CLI Tool + Process Rules · Full Spec (`12 TCs`) |
| **Footprint (est.)** | ~6 files · ~600 changed lines |

---

## 1. Overview & Design

### TL;DR
Specs today are sized only by line count and judged by eye, so multi-feature specs slip through (one became a 36-file PR), and specs reference each other so heavily that one change reopens 3–8 older specs. This spec adds four rules (one feature per spec, an implementation footprint budget, frozen specs after implementation, backward-only references) and a deterministic `check_spec.py` linter that enforces them and generates a living `specs/README.md` index, which becomes the only file that changes as the system evolves.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    subgraph Author["1. Spec Authoring · spec-driven-development"]
        Draft["Draft spec\none feature · footprint row"]
        Lint{"check_spec.py\nsize · scope · refs · footprint"}
        SpecPR(["Spec PR\nhuman approval gate"])
    end

    subgraph Life["2. Spec Lifecycle"]
        Frozen[("Implemented spec\nfrozen · no edits")]
        Newer["Newer spec\nSupersedes: NN §x\nbackward refs only"]
        Index[("specs/README.md\ngenerated living index")]
    end

    subgraph Build["3. Implementation · spec-driven-implementation"]
        Plan{"Chunk plan total\nover ~800 lines?"}
        PRs(["One PR per chunk group"])
    end

    Draft ==> Lint
    Lint -.->|"violations · split or fix"| Draft
    Lint ==>|"pass"| SpecPR
    SpecPR ==>|"approved"| Plan
    Plan ==>|"yes"| PRs
    Plan -->|"no · single PR"| Frozen
    PRs ==> Frozen
    Newer -->|"depends on / supersedes"| Frozen
    Newer -.->|"check_spec.py --index"| Index
    Frozen -.->|"listed in"| Index

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF

    class Lint core
    class Draft,Newer service
    class Frozen,Index store
    class SpecPR,PRs external
    class Plan guard

    style Author fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
    style Life fill:#16141F,stroke:#6D28D9,stroke-width:1.25px,stroke-dasharray:4 3,color:#C4B5FD
    style Build fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
```

### Key Design Decisions
- **Specs are decision records, not living docs:** Once implemented, a spec is frozen; later changes are new specs that declare what they supersede, like ADRs. The living picture moves to `README.md` and the generated index.
- **References point backward only:** A spec may depend on or supersede older specs, never name newer ones, so adding a spec can never require editing an old one.
- **Reference by ID, not by restating:** A spec names another spec's contract ("the catalog outputs of the storage spec") but never repeats its paths, filenames, or values, so renames touch only the owning spec or the code.
- **Budget the implementation, not just the document:** A footprint estimate catches specs that are short at contract altitude but imply very large diffs.
- **Deterministic enforcement:** A stdlib linter runs before every spec PR at zero model tokens; rules the linter cannot judge stay in the skill text and the review rubric.

### Done Looks Like
- `python3 -m unittest discover skills/spec-driven-development/tests` passes and `TC-001`–`TC-012` pass.
- After the follow-up cleanup PRs, every spec in the SDD repos passes `check_spec.py`, apart from length warnings on frozen legacy specs.

---

## 2. Scope

### In Scope
- New rules in `spec-driven-development` (`SKILL.md`, `spec_template.md`, review rubric).
- `skills/spec-driven-development/scripts/check_spec.py` with spec checks and index generation.
- Multi-PR rule in `spec-driven-implementation` for large chunk plans.

### Out of Scope (Non-Goals)
- Editing specs in other repositories (handled by per-repo cleanup PRs).
- Running the linter in CI or inside `sdd-pr-reviewer`.
- Rewriting the Core Skeleton sections or the Mermaid style.

---

## 3. Functional Requirements

### Scoping & Footprint

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | One feature per spec | Multi-feature specs become huge PRs | Skill rule plus the "and" test on the title and In Scope |
| `REQ-02` | Footprint estimate | Short specs can still imply large diffs | `Footprint (est.)` header row checked against the §4.3 budget |
| `REQ-03` | Size enforcement | Eyeballed limits were exceeded | Linter checks length and `REQ`/`TC` counts per tier |
| `REQ-04` | Multi-PR implementation | Large plans produce unreviewable PRs | Implementation skill opens one PR per chunk group above the budget |

### Decoupling & Lifecycle

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-05` | Frozen implemented specs | New work must not reopen old specs | `Implemented` specs change only via a `Superseded` status banner |
| `REQ-06` | Supersedes header | Changes to old contracts stay traceable | New specs declare `Supersedes: NN §x` instead of editing NN |
| `REQ-07` | Backward-only references | Forward references force old-spec edits | Linter rejects references to higher-numbered specs |
| `REQ-08` | Bounded cross-references | Restated detail couples specs | Linter caps cross-spec mentions and rejects `§` citations outside the header |
| `REQ-09` | Generated living index | One place shows current ownership and status | `--index` writes `specs/README.md` from spec headers |
| `REQ-10` | Template, rubric and skill updates | Agents follow the rules before linting | New header rows and rules added to all three files |

---

## 4. Contract & Blueprint

### 4.1 CLI

| Invocation | Behavior | Exit Codes |
| :--- | :--- | :--- |
| `check_spec.py <file-or-specs-dir>` | Check one spec or every `NN_*.md` in a directory | `0` pass · `1` violations · `2` usage error |
| `check_spec.py <specs-dir> --index` | Check, then write `specs/README.md` | Same |
| `--warn-only` | Report violations but exit `0` (migration aid) | `0` · `2` |

### 4.2 Checks

| Check | Rule | Severity |
| :--- | :--- | :--- |
| Length | Mini 80–180 lines, Full 160–260; over 260 fails (warning only for `Implemented` specs) | Error |
| `REQ`/`TC` count | At most 15 each | Error |
| Title conjunctions | More than one `and` / `&` in the title | Error |
| In Scope size | More than 6 In Scope bullets | Warning |
| Footprint | Row present and within §4.3 budget; not required once `Implemented` | Error |
| Forward reference | Any mention of a higher-numbered spec | Error |
| `§` citation | `Spec NN §x` outside the header table | Error |
| Cross-spec mentions | More than 6 outside the header table | Warning |
| Diagrams | More than one `mermaid` block | Error |
| Code fences | Application-language fences | Error |
| Table width | More than 4 columns | Error |
| Frozen edit | `Implemented` spec changed beyond the status row (with `--base <ref>`) | Error |

### 4.3 Header Rows (Added)

| Row | Format | Rule |
| :--- | :--- | :--- |
| `Footprint (est.)` | `~N files · ~M changed lines` | Budget: ≤ 15 files and ≤ 800 lines, excluding lockfiles and generated files |
| `Supersedes` | `NN §x[, NN §y]` | Lower-numbered specs only |
| `Depends On` | `NN[, NN]` | Lower-numbered specs only |
| `Tracking Issue` | `#N` | Optional |

Statuses: `Draft (Pending Approval)` → `Approved` → `Implemented` → `Superseded by NN`.

### 4.4 Generated Index (`specs/README.md`)

The generator owns only the block between `<!-- spec-index:start -->` and `<!-- spec-index:end -->`; text outside it (for example a roadmap of planned specs) is hand-maintained.

| Column | Source |
| :--- | :--- |
| Spec | Filename + title |
| Status | `Status` row, including `Superseded by NN` |
| Depends On / Supersedes | Header rows |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Adding a Spec Never Edits an Older Spec:** Only the new spec and the generated index change.
- **Zero Model Tokens:** The linter is deterministic and makes no network calls.
- **Index Is Generated:** The marked index block is never hand-edited; regeneration is idempotent and leaves text outside the markers untouched.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Spec fails a check | Violation list with line numbers; skill splits or fixes before the PR | Exit `1`; no spec PR opened |
| Legacy repo with many violations | `--warn-only` reports without blocking | Cleanup proceeds incrementally |
| Missing or malformed header | Error naming the row | Exit `1` |
| Index block hand-edited | Block regenerated; text outside the markers kept | Deterministic output |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-03`) | 303-line spec | Error: length |
| `TC-002` (`REQ-01`) | Title "Manifest, Promotion & Storage" | Error: title conjunctions |
| `TC-003` (`REQ-02`) | Footprint `~36 files · ~2300 lines` | Error: over budget |
| `TC-004` (`REQ-02`) | Footprint row missing | Error: missing row |
| `TC-005` (`REQ-07`) | A spec mentions a higher-numbered spec | Error: forward reference |
| `TC-006` (`REQ-08`) | A section citation of another spec in a Non-Goals bullet | Error: `§` citation |
| `TC-007` (`REQ-06`) | `Supersedes` names a higher-numbered spec | Error: not backward |
| `TC-008` (`REQ-05`) | Body edit to an `Implemented` spec vs. `--base main` | Error: frozen edit |
| `TC-009` (`REQ-09`) | `--index` twice on a directory | Identical `specs/README.md`; statuses and `Superseded by` shown |
| `TC-010` (`REQ-03`) | Clean Mini-Spec | Exit `0`; no output beyond a pass line |
| `TC-011` (`REQ-04`) | Chunk plan totaling ~1,200 lines | Implementation skill proposes 2+ PRs |
| `TC-012` (`REQ-10`) | Template and skill files | Contain the new header rows, rules, and linter step |
