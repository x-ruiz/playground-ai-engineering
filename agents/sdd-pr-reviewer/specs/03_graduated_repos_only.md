# Spec 03: SDD Reviewer Scope: Graduated Repositories Only

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `agents/sdd-pr-reviewer` (`sdd-pr-review onboard`) · `skills/sdd-reviewer-onboarding` · Python `>=3.11` |
| **Archetype / Tier** | CLI Tool · Mini-Spec (`5 TCs`) |
| **Footprint (est.)** | ~4 files · ~80 changed lines |
| **Depends On** | `02` |
| **Supersedes** | `02 §5` (Failure Modes: adds one preflight row) |

---

## 1. Overview & Design

### TL;DR
The reviewer expects numbered specs under a `specs/` directory, but playground repositories hold many unrelated projects, each with its own specs, so a single scan path cannot fit them. This spec scopes the reviewer to graduated, single-project repositories and makes `sdd-pr-review onboard` refuse playground repositories before any other work.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Op(["Operator or skill"]) ==>|"onboard --repo owner/name"| Scope{"Repo name\nstarts with playground-?"}
    Scope ==>|"no: graduated"| Preflight["Preflight\nand plan"]
    Scope -.->|"yes: playground"| Refuse["Refuse\nexit 2 · zero calls"]
    Preflight ==> Plan[("Plan / apply\nunchanged")]

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF
    class Preflight core
    class Plan store
    class Op external
    class Scope,Refuse guard
```

### Key Design Decisions
- **Scope by repository name:** Graduated repositories use a stage prefix (`sdk-`, `platform-`, `project-`, `agent-`, `foundation-`, `tutorial-`), so any name starting `playground-` is out of scope with no extra metadata to maintain.
- **Reject at onboarding, not at review:** Refusing once, before anything is written, avoids half-configured playground repos and keeps the Spec 01 review path untouched.
- **No override:** A playground repository gets the reviewer only after its project graduates into its own repository.

### Done Looks Like
- `uv run ruff check src tests` and `uv run pytest` pass from `agents/sdd-pr-reviewer/`.
- `TC-001`-`TC-005` pass and the README and skill state the scope.

---

## 2. Scope

### In Scope
- A scope check in `onboard` that rejects `playground-*` repositories.
- README and onboarding skill wording that states the graduated-only scope.

### Out of Scope (Non-Goals)
- Removing the reviewer from playground repositories that already installed it.
- Changing the reusable review workflow or spec discovery (Spec 01).
- An override flag or allowlist configuration.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Graduated-only scope | Playground repos hold many projects, so one `specs/` path cannot cover them | `onboard` accepts only repositories outside the playground naming class (§4.1) |
| `REQ-02` | Refuse before any work | No partial setup in a repo that can never be reviewed correctly | Scope check runs before preflight and makes zero GitHub calls (§4.2) |
| `REQ-03` | Scope is documented | Operators learn the rule before hitting it | README and the onboarding skill state the rule and the graduation path |

---

## 4. Contract & Blueprint

### 4.1 Scope Rule

| Repository name (after `owner/`) | Result |
| :--- | :--- |
| Starts with `playground-` (case-insensitive) | Out of scope: refused |
| Any other name | In scope: proceeds to Spec 02 preflight |

### 4.2 Refusal Behavior

| Aspect | Behavior |
| :--- | :--- |
| Exit code | `2` |
| Message | Names the repository and says the reviewer applies to graduated repositories only |
| Side effects | None; no GitHub or git call is made |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Zero Mutation on Refusal:** A refused run reads and writes nothing.
- **In-Scope Behavior Unchanged:** In-scope repositories behave exactly as before.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| `--repo` name starts with `playground-` | Refusal per §4.2 | Exit `2`; zero calls |
| `--repo` malformed (no `owner/name`) | Existing Spec 02 argument error | Exit `2`; zero calls |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | `--repo owner/playground-data-engineering` | Refused; exit `2` |
| `TC-002` (`REQ-01`) | `--repo owner/PLAYGROUND-x` | Refused (case-insensitive) |
| `TC-003` (`REQ-01`) | `--repo owner/sdk-lakehouse` | Proceeds to the Spec 02 plan |
| `TC-004` (`REQ-02`) | Refused run with a call-recording fake | Zero GitHub and git calls recorded |
| `TC-005` (`REQ-03`) | README and skill text | Both state graduated-only scope |
