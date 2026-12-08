# Spec 04: SDD Reviewer Review Rationale

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `agents/sdd-pr-reviewer` (`evaluator` · `review` rendering) · Python `>=3.11` |
| **Archetype / Tier** | Software Library Contract · Mini-Spec (`6 TCs`) |
| **Footprint (est.)** | ~5 files · ~120 changed lines |
| **Depends On** | `01` |
| **Supersedes** | `01 §3` (REQ-06 output: findings only; adds a short rationale) |

---

## 1. Overview & Design

### TL;DR
A review that finds nothing says only "No new findings", so a reader cannot tell what the model compared or whether it looked at all. This spec adds a short, model-written rationale to every LLM-backed review, shown in the review body, so an approval states what it checked and why it passed.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Diff["PR diff + specs"] ==> Model["Single-shot evaluator"]
    Model ==>|"findings"| Body["Review body"]
    Model ==>|"rationale · short"| Guard{"Valid and\nwithin limit?"}
    Guard ==>|"yes"| Body
    Guard -.->|"empty or invalid"| Omit["Section omitted"]
    Body ==> Out[("GitHub review")]

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF
    class Model,Body core
    class Out store
    class Diff external
    class Guard,Omit guard
```

### Key Design Decisions
- **Rationale beside findings, not instead of them:** Findings stay exception-only; the rationale is one extra field, so the model is still never asked to pad the findings list.
- **Same call, same token cost class:** The rationale is part of the existing structured response, so there is no second LLM call.
- **Optional on the wire, bounded on the page:** An absent or empty rationale only hides the section; an over-long one is cut deterministically, so a malformed answer never fails a review.

### Done Looks Like
- `uv run ruff check src tests` and `uv run pytest` pass from `agents/sdd-pr-reviewer/`.
- `TC-001`-`TC-006` pass and a live approval shows a rationale section.

---

## 2. Scope

### In Scope
- A `rationale` field on the evaluator response and a prompt instruction to fill it.
- A `Rationale` section in the review body for LLM-backed reviews.

### Out of Scope (Non-Goals)
- Per-requirement coverage tables (a possible follow-up spec).
- Rationale for zero-token reviews, which have no model output.
- Changing the machine-readable JSON output contract.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Evaluator returns a rationale | An approval should say what was compared and why it passed | The structured response gains one optional text field (§4.1) |
| `REQ-02` | Rationale is short and grounded | Keeps reviews scannable and checkable | Prompt asks for up to 4 sentences naming the specs and requirement IDs examined (§4.1) |
| `REQ-03` | Body shows the rationale | Readers see the reasoning where they see the verdict | A `Rationale` section is rendered for LLM-backed reviews (§4.2) |
| `REQ-04` | Bad rationale never breaks a review | Advisory output must not block merges | Empty is omitted; over-limit is truncated (§5) |

---

## 4. Contract & Blueprint

### 4.1 Evaluator Response Field

| Field | Type & Default | Rule |
| :--- | :--- | :--- |
| `rationale` | text (empty) | At most 600 characters after truncation; no Markdown headings |

### 4.2 Review Body Section

| Aspect | Behavior |
| :--- | :--- |
| Heading | `### Rationale`, placed before `### Findings` |
| Shown when | The review used the LLM and the rationale is non-empty |
| Not shown when | Zero-token reviews (missing specs) or an empty rationale |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Findings Rule Unchanged:** The rationale never adds, removes, or changes findings or the verdict.
- **Single Call:** Adding the rationale never adds an LLM call.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Rationale absent or blank | Section omitted | Review still posted |
| Rationale over 600 characters | Cut at the limit with an ellipsis | Review still posted |
| Rationale contains a heading line | Heading markers stripped | Body structure intact |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Evaluator fake returns a rationale | Value reaches the review result |
| `TC-002` (`REQ-02`) | Prompt built for a review | Prompt asks for a short rationale naming specs and IDs |
| `TC-003` (`REQ-03`) | Approval with a rationale | Body has `### Rationale` before `### Findings` |
| `TC-004` (`REQ-03`) | Zero-token missing-specs review | No Rationale section |
| `TC-005` (`REQ-04`) | Blank rationale | Section omitted; review posts |
| `TC-006` (`REQ-04`) | 900-character rationale with a heading line | Truncated to the limit; heading markers stripped |
