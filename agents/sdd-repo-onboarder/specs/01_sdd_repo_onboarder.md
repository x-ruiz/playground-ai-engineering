# Spec 01: SDD Repo Readiness Audit (Stack Detection, Secret Names, Conventions)

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `agents/sdd-repo-onboarder` · Python `>=3.11` · `gh` / `git` |
| **Archetype / Tier** | CLI Tool · Mini-Spec (`8 TCs`) |
| **Footprint (est.)** | ~10 files · ~600 changed lines |
| **Depends On** | None |

---

## 1. Overview & Design

### TL;DR
The reviewer's `onboard` command already provisions the trigger label, interim secrets, caller workflow PR and `specs/` template for one repository. It does not tell the operator which stack profiles a repo needs, whether the reviewer secret is present, or whether the repo follows the SDD conventions (PR template, changelog). This spec adds `sdd-repo-onboard`: a read-only readiness audit that reports those three things, and an opt-in PR that adds the missing convention files. It never touches the label, secret or caller-workflow steps.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    Op(["Operator or agent\nsdd-repo-onboard"])

    subgraph Audit["1. Read-Only Audit"]
        Scan["Bounded scan\nvendor excluded"]
        Stack["Stack detection\nprofile list"]
        Secrets["Secret names\nPRESENT · MISSING · UNKNOWN"]
    end

    subgraph Conv["2. Opt-In Conventions"]
        Plan{"Plan\nCREATE · APPEND · UNCHANGED · CONFLICT"}
        PR[("One onboarding PR\nPR template · changelog")]
    end

    Reviewer["Reviewer onboard command\nlabel · secrets · workflow"]

    Op ==> Scan
    Scan ==> Stack
    Scan ==> Secrets
    Stack ==>|"report"| Plan
    Secrets ==>|"report"| Plan
    Plan ==>|"--apply, no conflicts"| PR
    Stack -.->|"suggested profiles"| Reviewer

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF

    class Stack,Secrets core
    class Scan service
    class PR store
    class Op,Reviewer external
    class Plan guard

    style Audit fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
    style Conv fill:#16141F,stroke:#6D28D9,stroke-width:1.25px,stroke-dasharray:4 3,color:#C4B5FD
```

### Key Design Decisions
- **Complement, don't duplicate:** The reviewer's `onboard` command owns the label, secrets and caller workflow; this tool only reads and adds conventions, so the two never fight over a file.
- **Audit by default:** With no flag the tool performs zero writes; `--apply` is required to open a PR.
- **Names, never values:** Secret readiness reads Actions secret names through metadata only.
- **Deterministic, no model tokens:** Detection is marker-based, so fleet audits cost nothing.

### Done Looks Like
- `pytest` and `ruff check` pass from `agents/sdd-repo-onboarder/`, and `TC-001`–`TC-008` pass.
- Auditing a repo prints its stacks, secret status and convention gaps; `--apply` opens one PR that closes the gaps.

---

## 2. Scope

### In Scope
- `sdd-repo-onboard` CLI for exactly one repository per run, local path or `owner/name`.
- Bounded inspection and stack detection for the reviewer's supported profiles.
- Metadata-only secret-name audit.
- Idempotent PR-template and changelog scaffolding delivered as one PR.

### Out of Scope (Non-Goals)
- Creating the label, setting secrets, or writing the caller workflow (owned by the reviewer's `onboard` command).
- Generating feature specs, or placeholder numbered specs that would mask a missing-spec gate.
- Interactive agent entrypoints, and onboarding many repositories in one run.
- Branch protection, rulesets, or modifying application source.

---

## 3. Functional Requirements

### Read-Only Audit

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Bounded inspection | Fast scans that ignore vendored code | Shallow listing excluding VCS, vendor and build paths (§4.2) |
| `REQ-02` | Stack detection | Reviewer profiles match the repo | Canonical file markers map to profiles; `--profiles` overrides |
| `REQ-03` | Secret-name audit | Missing credentials surface before the first review fails | Lists secret names only and reports `PRESENT`, `MISSING` or `UNKNOWN` |
| `REQ-04` | Structured report | Humans and scripts read the same result | Prints the §4.3 report; no writes without `--apply` |

### Conventions PR

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-05` | Convention scaffolding | Repos share one PR template and changelog format | Plans `CREATE` or `APPEND` for each missing convention, `UNCHANGED` when present |
| `REQ-06` | Conflict safety | Customized files are never clobbered | A diverged convention file is `CONFLICT`; `--force` is required to replace it |
| `REQ-07` | PR-only delivery | Default branches stay protected | One branch and one PR, updated on re-run; default-branch targets are rejected |
| `REQ-08` | Failure signalling | Scripts can branch on the outcome | Exit codes per §4.1 |

---

## 4. Contract & Blueprint

### 4.1 CLI

| Flag | Behavior | Notes |
| :--- | :--- | :--- |
| `--repo <path or owner/name>` | Target repository | Required; never inferred |
| `--profiles <list>` | Override detected stacks | Optional |
| `--apply` | Open or update the conventions PR | Default is audit only |
| `--force` | Replace diverged convention files | Never touches `specs/NN_*.md` |

Exit codes: `0` success, `1` conflict or rejected branch, `2` missing credentials or unreachable repo.

### 4.2 Inspection and Detection

| Stack profile | Markers | Excluded paths |
| :--- | :--- | :--- |
| `terraform-terragrunt` | `*.tf`, `terragrunt.hcl` | `.git`, `.venv`, `node_modules` |
| `java` | `pom.xml`, `build.gradle*` | `target`, `build`, `dist` |
| `python` | `pyproject.toml`, `requirements*.txt` | Same set as above |

### 4.3 Report

| Field | Meaning |
| :--- | :--- |
| `detected_stacks` | Sorted profile names |
| `secret_audit` | Secret name → `PRESENT` / `MISSING` / `UNKNOWN` |
| `actions` | Per convention file: `CREATE` / `APPEND` / `UNCHANGED` / `CONFLICT` |
| `pr_url` | Set only after `--apply` |

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Read-Only by Default:** Without `--apply`, no file, git or GitHub write occurs.
- **Idempotent:** A second run reports every item `UNCHANGED`, adds no duplicate changelog, and reuses the PR.
- **No Secret Material:** Only secret names are read, stored or printed.
- **Never Pushes to the Default Branch:** Changes arrive only through a pull request.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Diverged convention file, no `--force` | Report `CONFLICT`; abort apply | Exit `1`; no partial writes |
| Branch equals default branch | Reject before any write | Exit `1` |
| Token cannot list secrets | Mark `UNKNOWN` with a scope note | Non-fatal |
| Missing credentials or unreachable repo | Actionable error | Exit `2`; no writes |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Repo containing `.git`, `.venv`, `node_modules` | Markers found; excluded paths skipped |
| `TC-002` (`REQ-02`) | Terraform, Java and Python markers; then `--profiles` | Sorted stack list; override wins |
| `TC-003` (`REQ-03`) | Secret present, absent, and 403 | `PRESENT`, `MISSING`, `UNKNOWN`; no values requested |
| `TC-004` (`REQ-04`) | Run without `--apply` | Report printed; zero writes |
| `TC-005` (`REQ-05`) | Fresh repo | PR template created, changelog appended, existing README text kept |
| `TC-006` (`REQ-05`) | Second run | All `UNCHANGED`; no duplicate changelog |
| `TC-007` (`REQ-06`) | Diverged PR template, then `--force` | `CONFLICT` and exit `1`; with `--force` replaced, `specs/NN_*.md` untouched |
| `TC-008` (`REQ-07`, `REQ-08`) | Re-run, default-branch target, no token | Same PR updated; rejection exits `1`; no token exits `2` |
