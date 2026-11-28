# Spec 01: SDD PR Reviewer (ADK Agent + Single-Shot GitHub CI Gate)

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `agents/sdd-pr-reviewer` · Python `>=3.11` · `google-genai` + `google-adk` · GitHub Actions |
| **Archetype / Tier** | Hybrid CLI / Library / GitHub Action · Full Spec (`12 TCs`) |
| **Depends On** | None (designed to graduate into standalone public repo `x-ruiz/agent-sdd-pr-reviewer`) |

---

## 1. Overview & Design

### TL;DR
Running a multi-turn coding subagent to review every pull request burns excessive tokens and consumes local IDE quota. This spec defines `sdd-pr-reviewer`: a single-shot Staff PR reviewer library backed by Gemini Developer API (`GEMINI_API_KEY`) and composable stack rubrics, exposed through both a **low-token GitHub Actions reusable CI gate** and a **Google ADK interactive agent (`adk web`)**. Every reviewed PR must have SDD specs (`NN_*.md`) discovered via shallow path lookup (missing specs are a `Critical` blocker costing zero LLM tokens) and receives one idempotent sticky PR comment enforcing severity-based merge gating.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart TB
    subgraph Triggers["1. Entrypoints (Thin Adapters)"]
        GHA(["GitHub Actions Caller\nlabel: sdd-review · /review"])
        ADK(["Google ADK Web / Run\nInteractive PR Q&A"])
    end

    subgraph Engine["2. Deterministic + Single-Shot Core Engine"]
        SpecGate["Spec Discovery Gate\nShallow glob NN_*.md\n0 specs = Critical · 0 tokens"]
        PreCheck["Deterministic Pre-Checks\nDiff filter · Spec altitude · Profiles"]
        Eval["Single-Shot LLM Evaluator\ngoogle-genai · Structured JSON\n1 stateless call · Flash default"]
        SevGate["Severity & Override Gate\nCritical=block · High=override-high"]
    end

    subgraph External["3. External APIs"]
        Gemini[("Gemini Developer API\nGEMINI_API_KEY")]
        GHAPI[("GitHub PR API\nSticky comment + Check exit")]
    end

    GHA ==>|"CLI invocation"| SpecGate
    ADK -->|"ADK tool call"| SpecGate
    SpecGate ==>|"specs found"| PreCheck
    SpecGate -.->|"0 specs (fast fail)"| SevGate
    PreCheck ==>|"filtered diff + rubric"| Eval
    Eval ==>|"1 JSON request"| Gemini
    Gemini -->|"findings JSON"| SevGate
    SevGate ==>|"upsert sticky comment"| GHAPI

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF

    class Eval core
    class PreCheck service
    class SpecGate,SevGate guard
    class Gemini,GHAPI store
    class GHA,ADK external

    style Triggers fill:#18181B,stroke:#52525B,stroke-width:1.25px,stroke-dasharray:5 4,color:#A1A1AA
    style Engine fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
    style External fill:#16141F,stroke:#6D28D9,stroke-width:1.25px,stroke-dasharray:4 3,color:#C4B5FD
```

### Key Design Decisions
- **Dual-entrypoint core library:** Both the GitHub Actions CLI and the Google ADK `root_agent` invoke the exact same core Python engine, avoiding duplicated review logic while keeping CI strictly single-shot (zero multi-turn agent loop overhead).
- **One engine + composable stack profiles:** Core SDD review plumbing is shared across all repos while stack-specific checks (`terraform-terragrunt`, `java`, `python`) live as lightweight rubric overlays loaded automatically by changed file extensions or explicit config.
- **Zero-token spec-existence gate:** Spec lookup uses shallow directory listing (`NN_*.md` inside `specs/`)—never scanning unrelated repo files—and immediately blocks with `Critical` at zero LLM token cost when no specs exist.
- **Gemini Developer API only (v1):** Authenticates strictly via `GEMINI_API_KEY` so any personal or public repo can onboard with a single GitHub secret and zero per-repo GCP IAM/WIF plumbing.
- **Graduation-ready packaging:** Self-contained under `agents/sdd-pr-reviewer/` with zero parent-directory (`../`) runtime dependencies so it graduates cleanly into `x-ruiz/agent-sdd-pr-reviewer` while shared CI workflows invoke it cleanly.

### Done Looks Like
- `pytest` and `ruff check` pass cleanly from `agents/sdd-pr-reviewer/`.
- All 12 acceptance tests (`TC-001`–`TC-012`) verify spec discovery, deterministic pre-checks, single-shot evaluation, severity/override gating, sticky comment upsert, ADK tool wrapping, and reusable GitHub workflow schema.

---

## 2. Scope

### In Scope
- Self-contained Python package `sdd-pr-reviewer` with CLI (`sdd-pr-review`), core engine, composable rubric profiles, and thin Google ADK agent (`adk web` / `adk run`).
- Reusable GitHub Actions workflow (`on: workflow_call`) triggered opt-in via PR label (`sdd-review`) or PR comment (`/review`).
- Shallow spec discovery (`NN_*.md` in `specs/`), deterministic pre-checks, single-shot Gemini Developer API evaluation, severity gating with `override-high`, and idempotent sticky PR commenting.

### Out of Scope (Non-Goals)
- Repo scaffolding & automated CI onboarding skill for new repositories (owned by follow-up `Spec 02`).
- GCP Vertex AI / Workload Identity Federation authentication (deferred unless enterprise GCP-only repos require it).
- Native GitHub inline line-by-line review annotations or automatic code-fix commits.
- Running target repository build or unit test suites inside the reviewer (owned by each repo's own CI jobs).

---

## 3. Functional Requirements

### Spec Discovery & Deterministic Pre-Checks

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Shallow spec discovery (`NN_*.md`) | Prevents wasting tokens scanning unrelated source files | Lists configured `specs/` path(s) only; records exact paths searched for the PR comment |
| `REQ-02` | Missing-spec `Critical` blocker | Enforces SDD discipline across all onboarded repositories | Short-circuits with `Critical` verdict and exits non-zero at 0 LLM tokens when 0 specs exist |
| `REQ-03` | Diff filtering & token budgeting | Cuts noise and caps per-PR LLM token spend | Excludes lockfiles/binaries/generated files and trims oversized diffs deterministically |
| `REQ-04` | Deterministic pre-checks | Catches mechanical SDD defects without LLM calls | Flags banned app code blocks in modified specs and missing `README.md` changelog notices |

### Composable Profiles & Single-Shot Evaluation

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-05` | Composable stack rubric profiles | Reuses one engine across Terraform/Terragrunt, Java, and Python PRs | Always loads `sdd-core` plus auto-detected or caller-specified stack overlays (`§4.4`) |
| `REQ-06` | Single-shot Gemini evaluator | Eliminates multi-turn agent loop token burn in CI | Issues one structured-JSON request via `google-genai` (`GEMINI_API_KEY`) returning exception-only findings |
| `REQ-07` | Severity gating & `override-high` | Blocks dangerous merges while allowing audited overrides on `High` | Fails exit code on any `Critical`; fails on `High` unless PR has `override-high`; passes `Minor`/`Nit` |

### GitHub Integration & ADK Entrypoint

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-08` | Idempotent sticky PR comment | Keeps PR threads clean across repeated commits or re-runs | Creates or updates one comment identified by a hidden HTML marker; reports checked spec paths and verdict |
| `REQ-09` | Opt-in reusable GitHub workflow | Enables zero-duplication CI adoption across repos with `$0` idle spend | Exposes `workflow_call` gated by `sdd-review` label or `/review` comment trigger |
| `REQ-10` | Thin Google ADK agent wrapper | Supports interactive PR reviews and Q&A in `adk web` / `adk run` | Wraps the shared core engine as an ADK tool without duplicating rubric or diff logic |

---

## 4. Contract & Blueprint

### 4.1 Package & Workflow Layout

```text
agents/sdd-pr-reviewer/
├── pyproject.toml                       # sdd-pr-reviewer package + sdd-pr-review CLI
├── specs/01_sdd_pr_reviewer.md          # This specification
├── src/sdd_pr_reviewer/
│   ├── models.py                        # Pydantic ReviewRequest, Finding, ReviewResult
│   ├── discovery.py                     # Shallow spec glob + diff filter + profile detector
│   ├── prechecks.py                     # Deterministic SDD pre-checks (0 LLM tokens)
│   ├── evaluator.py                     # Single-shot google-genai structured evaluator
│   ├── github_client.py                 # PR metadata, labels, diff fetch, sticky comment upsert
│   ├── engine.py                        # Orchestrates discovery -> prechecks -> eval -> gate
│   ├── cli.py                           # CI CLI entrypoint (`sdd-pr-review`)
│   ├── agent.py                         # Thin Google ADK root_agent wrapping engine tool
│   └── profiles/                        # Bundled rubrics: sdd-core, terraform-terragrunt, java, python
└── tests/                               # Deterministic unit & contract tests (mocked APIs)
.github/workflows/sdd-pr-review.yml      # Reusable workflow_call (migrates on graduation)
```

### 4.2 CLI & Engine Inputs

| Input | Type & Default | Constraint / Behavior |
| :--- | :--- | :--- |
| `--repo` | `str` (required in GitHub mode) | `owner/name` repository slug |
| `--pr` | `int` (required in GitHub mode) | Positive pull request number |
| `--spec-dirs` | `list[str]` (`["specs"]`) | Repo-relative directories checked via shallow listing for `NN_*.md` |
| `--profiles` | `str` (`"auto"`) | `"auto"` or comma list from `terraform-terragrunt`, `java`, `python` (`sdd-core` always active) |
| `--model` | `str` (`"gemini-2.5-flash"`) | Gemini Developer API model ID |
| `--max-diff-chars` | `int` (`60000`) | Hard upper bound on filtered diff payload sent to Gemini |
| `--dry-run` | `bool` (`false`) | Prints sticky comment and exit decision without posting to GitHub |

### 4.3 Outputs & Exit Code Contract

| Output / Exit Code | Value / Format | Consumer |
| :--- | :--- | :--- |
| Exit `0` | Pass (`Minor`/`Nit`/none, or `High` with `override-high` label) | GitHub Actions required check (allows merge) |
| Exit `1` | Blocked (`Critical` finding, missing specs, or un-overridden `High`) | GitHub Actions required check (blocks merge) |
| Exit `2` | Operational / config error (missing `GEMINI_API_KEY`, API failure) | CI operator / workflow diagnostics |
| Sticky PR Comment | Single Markdown comment with `<!-- sdd-pr-reviewer:sticky -->` | Human PR reviewer on GitHub |

### 4.4 Composable Rubric Profiles (`profiles/*.md`)

| Profile | Auto-Detect Trigger | Focus Areas |
| :--- | :--- | :--- |
| `sdd-core` | Always enabled | `REQ-*`/`TC-*` coverage, Non-Goals, invariants, blast radius, error hygiene |
| `terraform-terragrunt` | `*.tf`, `*.hcl`, `*.tfvars` | Least-privilege IAM, destructive changes, state/module boundaries, cost/network guards |
| `java` | `*.java`, `pom.xml`, `build.gradle*` | Immutability, exception cause hygiene, thread safety, resource closing, nullability |
| `python` | `*.py`, `pyproject.toml` | Typing contracts, resource/context safety, error propagation, test determinism |

### 4.5 Reusable Workflow & Environment Payloads

```yaml
# Thin caller workflow placed in any onboarded repository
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
  "verdict": "REQUEST_CHANGES",
  "checked_spec_paths": ["specs/01_example.md"],
  "profiles_applied": ["sdd-core", "terraform-terragrunt"],
  "coverage_gaps": [{"id": "TC-003", "status": "MISSING", "reason": "No negative test for invalid label"}],
  "findings": [{"severity": "High", "location": "infra/iam.tf:L42", "spec_ref": "REQ-04", "issue": "Wildcard IAM role", "expected": "Scope to least-privilege role"}]
}
```

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Zero-Token Fail-Fast on Missing Specs:** No Gemini API request is ever sent when zero `NN_*.md` files exist in the configured spec directories.
- **No Full-Repo File Scanning:** Spec discovery inspects only directory entries in `--spec-dirs` (or shallow `**/specs` directories excluding vendor/build paths) matching `^[0-9]{2}_.+\.md$`.
- **Critical Is Unbypassable:** The `override-high` label never overrides `Critical` findings (including missing specs).
- **Single Sticky Comment:** Re-running on new commits updates the existing comment by marker rather than creating duplicate comments.
- **Zero Secret Leakage:** `GEMINI_API_KEY` and `GITHUB_TOKEN` are read solely from environment variables and never printed to logs, comments, or errors.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| `specs/` missing or contains 0 `NN_*.md` files | Post sticky comment naming exact paths checked; verdict `Critical` | Exit `1`; 0 LLM calls made |
| `Critical` finding + `override-high` label present | Ignore override for `Critical`; keep check failed | Exit `1`; override cannot weaken `Critical` |
| `High` finding + `override-high` label present | Record active override in sticky comment; pass check | Exit `0`; auditable in PR timeline |
| Missing `GEMINI_API_KEY` or malformed LLM JSON | Emit structured error without posting partial garbage | Exit `2`; no silent pass |
| Diff exceeds `--max-diff-chars` | Deterministically exclude lockfiles/generated files, then truncate with notice | Bounded token spend; notice shown in comment |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Shallow spec discovery finds `specs/01_foo.md` | Returns only matching `NN_*.md` files without reading unrelated repo files; records checked paths |
| `TC-002` (`REQ-02`) | Missing `specs/` directory | Returns `Critical` blocker listing checked path(s), makes 0 Gemini API calls, exits `1` |
| `TC-003` (`REQ-02`) | Empty `specs/` directory (or non-matching filenames) | Treated identically to missing specs: `Critical` blocker, 0 Gemini calls, exits `1` |
| `TC-004` (`REQ-03`) | Diff contains lockfiles, binaries, and oversized hunk | Excludes lockfiles/binaries and caps payload at `--max-diff-chars` with truncation flag set |
| `TC-005` (`REQ-04`) | Modified spec contains fenced `python` code block | Deterministic pre-check emits a `High` spec-altitude finding without LLM dependency |
| `TC-006` (`REQ-05`) | Auto profile detection across `.tf`, `.java`, `.py` | Loads `sdd-core` + exact matching stack profiles without duplicates |
| `TC-007` (`REQ-06`) | Single-shot Gemini evaluation with valid specs & diff | Issues exactly 1 `google-genai` call, parses structured JSON findings, includes token usage |
| `TC-008` (`REQ-07`) | Severity gate with `Critical` finding + `override-high` | Exit code is `1` (blocked); sticky comment states `Critical` cannot be overridden |
| `TC-009` (`REQ-07`) | Severity gate with `High` finding +/- `override-high` | Exits `1` without label; exits `0` with `override-high` and logs override in comment |
| `TC-010` (`REQ-07`) | Severity gate with `Minor`/`Nit` findings only | Exits `0` (allows merge) and posts non-blocking findings summary |
| `TC-011` (`REQ-08`) | Sticky comment create vs. update on re-run | Creates comment with hidden marker first time; updates same comment ID on second run |
| `TC-012` (`REQ-09`, `REQ-10`) | ADK tool wrapper & workflow schema validation | ADK `review_pull_request` delegates to shared engine; `.github/workflows/sdd-pr-review.yml` validates cleanly |
