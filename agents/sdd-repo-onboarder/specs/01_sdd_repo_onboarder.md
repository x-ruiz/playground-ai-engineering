# Spec 01: SDD Repo Onboarder (CLI + ADK Onboarding Agent)

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `agents/sdd-repo-onboarder` · Python `>=3.11` · `google-adk` · GitHub REST API |
| **Archetype / Tier** | Hybrid CLI / Library / ADK Agent · Full Spec (`12 TCs`) |
| **Depends On** | [`agents/sdd-pr-reviewer/specs/01_sdd_pr_reviewer.md`](../../sdd-pr-reviewer/specs/01_sdd_pr_reviewer.md) (designed to graduate into `x-ruiz/agent-sdd-repo-onboarder`) |

---

## 1. Overview & Design

### TL;DR
Manually wiring Spec-Driven Development prerequisites and `sdd-pr-reviewer` CI workflows across repositories is error-prone and leads to drifted workflow YAML, missing trigger labels, and forgotten `GEMINI_API_KEY` secrets. This spec defines `sdd-repo-onboarder`: a deterministic Python onboarding engine exposed through both a **scriptable CLI (`sdd-repo-onboard`)** and a **thin Google ADK interactive agent (`adk web` / `adk run`)**. It inspects a local or GitHub repository, detects its technology stack(s), idempotently scaffolds SDD artifacts and labels via non-destructive PRs, and audits secret readiness without ever reading secret values or silently overwriting user files.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart TB
    subgraph Entrypoints["1. Entrypoints (Thin Adapters)"]
        CLI(["Deterministic CLI\nsdd-repo-onboard\n--dry-run · --force"])
        ADK(["Google ADK Agent\nadk web / adk run\nInteractive onboarding"])
    end

    subgraph Engine["2. Deterministic Onboarding Engine"]
        Inspector["Bounded Repo Inspector\nShallow scan · Stack detect\nRead-only · Vendor excluded"]
        Planner["Idempotent Diff Planner\nTemplates · Conflict detector\nNo silent overwrites"]
        SafetyGate["Policy & Secret Guard\n--dry-run · --force · PR-only\nSecret names only"]
        Applier["Scaffold & PR Applier\nFiles · Labels · Branch + PR\nIdempotent upsert"]
    end

    subgraph Targets["3. Target Boundaries"]
        LocalFS[("Local Git Repo\nspecs/ · README · .github/")]
        GitHubAPI[("GitHub REST API\nLabels · Secret names · PR")]
    end

    CLI ==>|"plan / apply"| Inspector
    ADK -->|"ADK tool calls"| Inspector
    Inspector ==>|"repo snapshot"| Planner
    Inspector -.->|"read-only scan"| LocalFS
    Inspector -.->|"metadata read"| GitHubAPI
    Planner ==>|"action plan"| SafetyGate
    SafetyGate ==>|"approved writes"| Applier
    Applier ==>|"scaffold files"| LocalFS
    Applier ==>|"labels + PR"| GitHubAPI

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF

    class Planner core
    class Inspector,Applier service
    class SafetyGate guard
    class LocalFS,GitHubAPI store
    class CLI,ADK external

    style Entrypoints fill:#18181B,stroke:#52525B,stroke-width:1.25px,stroke-dasharray:5 4,color:#A1A1AA
    style Engine fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
    style Targets fill:#16141F,stroke:#6D28D9,stroke-width:1.25px,stroke-dasharray:4 3,color:#C4B5FD
```

### Key Design Decisions
- **Deterministic core + thin ADK wrapper:** All inspection, planning, conflict detection, and GitHub mutation logic lives in pure Python so `sdd-repo-onboard` runs deterministically without LLM tokens while `adk web` adds conversational guidance over the exact same tools.
- **Starter guide without fake `NN_*.md`:** Scaffolding creates `specs/README.md` rather than a dummy `01_*.md` so `sdd-pr-reviewer`'s zero-token missing-spec `Critical` gate stays enforced until a real feature spec is authored.
- **PR-only remote mutation:** Remote GitHub onboarding always commits to a dedicated branch (`chore/sdd-onboarding`) and opens or updates a pull request rather than pushing directly to the default branch.
- **Zero-secret-value posture:** Secret readiness reads only GitHub Actions secret *names* via metadata endpoints, reporting `PRESENT`, `MISSING`, or `UNKNOWN` without ever handling or persisting secret material.
- **Graduation-ready packaging:** Self-contained under `agents/sdd-repo-onboarder/` with zero parent-directory runtime imports so it graduates cleanly into `x-ruiz/agent-sdd-repo-onboarder`.

### Done Looks Like
- `pytest` and `ruff check` pass cleanly from `agents/sdd-repo-onboarder/`.
- All 12 acceptance tests (`TC-001`–`TC-012`) verify bounded inspection, stack detection, secret audit, idempotent scaffolding, conflict protection, `--dry-run`, label upsert, PR delivery, and ADK tool delegation.

---

## 2. Scope

### In Scope
- Self-contained Python package `sdd-repo-onboarder` with deterministic CLI (`sdd-repo-onboard`), shared onboarding engine, and thin Google ADK `root_agent`.
- Local and remote GitHub repository inspection, stack auto-detection across supported reviewer profiles, and metadata-only `GEMINI_API_KEY` readiness reporting.
- Idempotent scaffolding of SDD docs, reusable CI caller workflow, PR template, GitHub labels, and non-destructive onboarding PRs (`§4.3`).

### Out of Scope (Non-Goals)
- Creating, encrypting, or rotating GitHub Actions secrets (`GEMINI_API_KEY` must be configured by the repo admin).
- Generating feature specifications (`specs/NN_*.md`) or modifying application source code inside target repositories.
- Enforcing GitHub branch protection rulesets or repository-level IAM administration beyond PR labels.
- Executing PR reviews or LLM diff evaluations (owned by `sdd-pr-reviewer`).

---

## 3. Functional Requirements

### Repository Inspection & Readiness Audit

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Bounded repository inspection | Prevents slow scans and avoids reading vendored or untracked artifacts | Performs shallow tree listing of target files while excluding vendor, build, and VCS internals (`§4.2`) |
| `REQ-02` | Stack profile auto-detection | Aligns generated reviewer config with each repo's language stack | Detects `terraform-terragrunt`, `java`, and `python` from canonical file markers with explicit override support |
| `REQ-03` | Secret readiness audit (names only) | Surfaces missing `GEMINI_API_KEY` before the first review run fails | Reads GitHub Actions secret metadata names only and reports `PRESENT`, `MISSING`, or `UNKNOWN` |

### Idempotent Scaffolding & Conflict Safety

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-04` | SDD structure & changelog scaffolding | Prepares `specs/` and changelog conventions without defeating CI gates | Creates `specs/README.md` (zero `NN_*.md`) and idempotently appends `## Changelog` to `README.md` |
| `REQ-05` | Caller workflow & PR template scaffolding | Enables opt-in `sdd-pr-reviewer` checks with `$0` idle CI spend | Renders `.github/workflows/sdd-pr-review.yml` and `.github/PULL_REQUEST_TEMPLATE.md` from versioned templates (`§4.3`) |
| `REQ-06` | Non-destructive conflict handling | Prevents silent overwrites of customized user workflows or templates | Marks diverged managed files as `CONFLICT` and blocks overwrite unless `--force` is explicitly set |
| `REQ-07` | Dry-run planning mode | Allows full review of planned changes before mutating files or GitHub | Evaluates inspection, diffs, labels, and secret audit under `--dry-run` with zero write operations |

### GitHub Delivery & Dual Entrypoints

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-08` | GitHub label provisioning | Ensures trigger and override labels exist before PR reviews start | Idempotently creates or reconciles `sdd-review` and `override-high` without touching unrelated labels |
| `REQ-09` | Non-destructive PR-based remote onboarding | Respects protected default branches and keeps changes reviewable | Commits to a dedicated onboarding branch and opens or updates a single PR with an audit summary |
| `REQ-10` | Deterministic CLI & thin ADK agent | Supports both scripted fleet rollouts and guided interactive onboarding | Exposes `sdd-repo-onboard` CLI and thin ADK tools delegating all business logic to the core engine |

---

## 4. Contract & Blueprint

### 4.1 Package Layout

```text
agents/sdd-repo-onboarder/
├── pyproject.toml                       # sdd-repo-onboarder package + sdd-repo-onboard CLI
├── specs/01_sdd_repo_onboarder.md       # This specification
├── src/sdd_repo_onboarder/
│   ├── models.py                        # Pydantic OnboardRequest, PlannedAction, OnboardReport
│   ├── inspector.py                     # Bounded local/remote scan + stack detector + secret audit
│   ├── templates.py                     # Managed templates (specs/README, workflow, PR template)
│   ├── planner.py                       # Idempotent diff & conflict classifier
│   ├── github_client.py                 # GitHub API client (tree, secrets metadata, labels, branch/PR)
│   ├── engine.py                        # Orchestrates inspect -> plan -> safety gate -> apply
│   ├── cli.py                           # Deterministic CLI entrypoint (`sdd-repo-onboard`)
│   └── agent.py                         # Thin Google ADK root_agent wrapping engine tools
└── tests/                               # Deterministic unit & contract tests (mocked APIs + tmp repos)
```

### 4.2 CLI & Engine Inputs

| Input | Type & Default | Constraint / Behavior |
| :--- | :--- | :--- |
| `--repo` | `str` (optional) | GitHub `owner/name` slug; mutually required with `--local-path` (at least one target) |
| `--local-path` | `Path` (optional) | Local repository directory path; enables local filesystem onboarding without requiring GitHub writes |
| `--profiles` | `str` (`"auto"`) | `"auto"` or comma list from `terraform-terragrunt`, `java`, `python` written to workflow inputs |
| `--workflow-ref` | `str` (`"x-ruiz/agent-sdd-pr-reviewer/.github/workflows/sdd-pr-review.yml@main"`) | Reusable workflow reference placed in caller workflow `uses:` |
| `--branch` | `str` (`"chore/sdd-onboarding"`) | Dedicated onboarding branch name for remote PR mode; rejected if equal to default branch |
| `--dry-run` | `bool` (`false`) | Prints structured plan and exits without filesystem, git, or GitHub write calls |
| `--force` | `bool` (`false`) | Allows overwriting diverged managed files (never overwrites user `specs/NN_*.md` files) |
| `--json` | `bool` (`false`) | Emits machine-readable JSON `OnboardReport` to stdout instead of human summary |

### 4.3 Managed Artifacts & GitHub Labels

| Target | Kind | Behavior & Idempotency |
| :--- | :--- | :--- |
| `specs/README.md` | File | Created if missing; documents `NN_<snake_case>.md` convention without creating any `NN_*.md` file |
| `README.md` (`## Changelog`) | Section append | Appends minimal `## Changelog` section only if missing; never modifies existing README content |
| `.github/workflows/sdd-pr-review.yml` | File | Created if missing; `UNCHANGED` if identical; `CONFLICT` if diverged unless `--force` |
| `.github/PULL_REQUEST_TEMPLATE.md` | File | Created if missing with SDD checklist + label hints; `CONFLICT` if diverged unless `--force` |
| `sdd-review` | GitHub label | Created or reconciled idempotently (triggers opt-in `sdd-pr-reviewer` CI check) |
| `override-high` | GitHub label | Created or reconciled idempotently (audited override for `High` findings only) |

### 4.4 Outputs & Exit Code Contract

| Output / Exit Code | Value / Format | Consumer |
| :--- | :--- | :--- |
| Exit `0` | Success or clean no-op (including clean `--dry-run` plan) | Operator / CI automation |
| Exit `1` | Conflict or safety block (diverged managed file without `--force`, or branch equals default branch) | Operator reviewing conflicts |
| Exit `2` | Operational / auth / input error (missing target, invalid `owner/name`, missing `GITHUB_TOKEN`, API failure) | Operator / diagnostics |
| `OnboardReport` | Structured summary of detected stacks, per-item actions (`CREATE`/`APPEND`/`UNCHANGED`/`CONFLICT`), secret status, and PR URL | CLI stdout / ADK agent response |

### 4.5 Generated Caller Workflow & Report Payloads

```yaml
name: SDD PR Review
on:
  pull_request:
    types: [labeled, synchronize, reopened]
  issue_comment:
    types: [created]

jobs:
  sdd-review:
    if: >-
      (github.event_name == 'pull_request' && contains(github.event.pull_request.labels.*.name, 'sdd-review')) ||
      (github.event_name == 'issue_comment' && github.event.issue.pull_request && startsWith(github.event.comment.body, '/review'))
    uses: x-ruiz/agent-sdd-pr-reviewer/.github/workflows/sdd-pr-review.yml@main
    with:
      profiles: auto
    secrets:
      GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
```

```json
{
  "target": "x-ruiz/example-service",
  "mode": "dry-run",
  "detected_stacks": ["python", "terraform-terragrunt"],
  "secret_audit": {"GEMINI_API_KEY": "MISSING"},
  "actions": [{"target": "specs/README.md", "action": "CREATE"}, {"target": "label:sdd-review", "action": "CREATE"}],
  "pr_url": null
}
```

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Idempotency:** Running onboarding twice against the same repo produces zero file diffs, zero duplicate `## Changelog` sections, zero duplicate labels, and reuses the existing onboarding PR.
- **No Silent Overwrites:** Diverged managed files are never overwritten without `--force`, and user-authored `specs/NN_*.md` files are never modified even with `--force`.
- **Never Bypass Missing-Spec Gate:** Scaffolding never creates placeholder `specs/NN_*.md` files that would suppress `sdd-pr-reviewer`'s missing-spec `Critical` blocker.
- **Never Push Directly to Default Branch:** Remote onboarding strictly rejects `--branch` matching the repository's default branch and delivers changes solely via pull request.
- **Zero Secret Leakage:** `GITHUB_TOKEN` is read solely from the environment, secret audits inspect metadata names only, and no secret value is ever read, stored, or printed.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Diverged managed file without `--force` | Report `CONFLICT` for affected paths; abort apply phase | Exit `1`; zero partial overwrites |
| `--branch` equals repository default branch | Reject request during safety gate before git/API writes | Exit `1`; default branch untouched |
| Missing `GEMINI_API_KEY` on target GitHub repo | Mark `GEMINI_API_KEY: MISSING` in report and PR body checklist | Onboarding continues; operator alerted |
| Insufficient GitHub scope to list secrets | Mark `GEMINI_API_KEY: UNKNOWN` with scope note | Non-fatal warning; zero secret leakage |
| Missing `GITHUB_TOKEN` or unreachable repo in remote mode | Emit actionable error message without mutating state | Exit `2`; zero writes performed |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Bounded inspection on repo with `.git`, `.venv`, and `node_modules` | Discovers project markers while skipping excluded vendor/build paths and completing within bounded depth |
| `TC-002` (`REQ-02`) | Auto-detect stacks across `.tf`, `.java`, and `.py` repos | Returns exact sorted stack list (`terraform-terragrunt`, `java`, `python`) and honors explicit `--profiles` override |
| `TC-003` (`REQ-03`) | Secret readiness audit for present, missing, and 403-forbidden states | Reports `PRESENT`, `MISSING`, or `UNKNOWN` using metadata names only; zero secret values requested or logged |
| `TC-004` (`REQ-04`) | Fresh local repo scaffolding (`specs/` and `README.md`) | Creates `specs/README.md` (zero `NN_*.md` files) and appends `## Changelog` while preserving existing README text |
| `TC-005` (`REQ-05`) | Workflow and PR template rendering | Writes valid `.github/workflows/sdd-pr-review.yml` with configured `--workflow-ref` and `.github/PULL_REQUEST_TEMPLATE.md` |
| `TC-006` (`REQ-04`, `REQ-05`, `REQ-08`) | Repeated run on already-onboarded repository | Classifies all managed files and labels as `UNCHANGED`, performs zero writes, and adds no duplicate changelog |
| `TC-007` (`REQ-06`) | Existing diverged workflow or PR template without `--force` | Reports `CONFLICT`, leaves existing files byte-identical, and exits `1` |
| `TC-008` (`REQ-06`) | Existing diverged workflow with `--force` and existing `specs/01_foo.md` | Updates diverged managed file cleanly while leaving `specs/01_foo.md` completely untouched |
| `TC-009` (`REQ-07`) | `--dry-run` on local and mocked remote targets | Outputs full structured `OnboardReport`, exits `0`, and performs zero filesystem, git, or GitHub write calls |
| `TC-010` (`REQ-08`) | GitHub label provisioning for `sdd-review` and `override-high` | Creates missing labels and reconciles existing ones idempotently without modifying unrelated labels |
| `TC-011` (`REQ-09`) | Remote onboarding PR creation, re-run update, and default-branch guard | Opens `chore/sdd-onboarding` PR (updates same PR on re-run); rejects `--branch` equal to default branch with exit `1` |
| `TC-012` (`REQ-10`) | ADK tool delegation and operational error handling | ADK tools (`inspect_repository`, `plan_onboarding`, `apply_onboarding`) delegate to core engine; missing token/target exits `2` |
