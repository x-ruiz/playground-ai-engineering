# Spec 01: SDD PR Reviewer (ADK Agent + Single-Shot GitHub CI Gate)

| Field | Value |
| :--- | :--- |
| **Status** | `Implemented` |
| **Owner** | Xavier Ruiz |
| **Component** | `agents/sdd-pr-reviewer` · Python `>=3.11` · `google-genai` + `google-adk` · GitHub Actions |
| **Archetype / Tier** | Hybrid CLI / Library / GitHub Action · Full Spec (`16 TCs`) |
| **Depends On** | None (designed to graduate into standalone public repo `x-ruiz/agent-sdd-pr-reviewer`) |

---

## 1. Overview & Design

### TL;DR
Running a multi-turn coding subagent to review every pull request burns excessive tokens and consumes local IDE quota. This spec defines `sdd-pr-reviewer`: a single-shot Staff PR reviewer library backed by Gemini Developer API (`GEMINI_API_KEY`) and composable stack rubrics, exposed through both a **low-token GitHub Actions reusable CI gate** and a **Google ADK interactive agent (`adk web`)**. Every reviewed PR must have SDD specs (`NN_*.md`) discovered via shallow path lookup (missing specs are a `Critical` blocker costing zero LLM tokens) and receives one **advisory GitHub pull request review per reviewed head commit** (`APPROVE` / `REQUEST_CHANGES`, findings inline where they anchor to the diff) submitted as the reviewer GitHub App bot. Re-reviews send Gemini only the delta since the last reviewed commit.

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
        SevGate["Advisory Verdict\nCritical/High = REQUEST_CHANGES\nelse APPROVE · exit 0"]
    end

    subgraph External["3. External APIs"]
        Gemini[("Gemini Developer API\nGEMINI_API_KEY")]
        GHAPI[("GitHub PR Reviews API\nApp bot · inline + body")]
    end

    GHA ==>|"CLI invocation"| SpecGate
    ADK -->|"ADK tool call"| SpecGate
    SpecGate ==>|"specs found"| PreCheck
    SpecGate -.->|"0 specs (fast fail)"| SevGate
    PreCheck ==>|"filtered diff + rubric"| Eval
    Eval ==>|"1 JSON request"| Gemini
    Gemini -->|"findings JSON"| SevGate
    SevGate ==>|"submit 1 review per head SHA"| GHAPI
    GHAPI -.->|"last reviewed SHA (delta only)"| PreCheck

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
- **Advisory review, not a CI gate:** Repository CI owns syntax/build/test gates. The reviewer's verdict is delivered as a native PR review (`APPROVE` / `REQUEST_CHANGES`); the CLI exits `0` whenever a review completes, and humans dismiss a bot review instead of applying an override label.
- **One review per head commit, incremental re-review:** Each review embeds a hidden state marker (reviewed SHA + model findings). A re-run on the same SHA is skipped at zero tokens; a run on a newer SHA sends only the `last-reviewed...head` delta (restricted to files in the PR) and carries forward earlier findings in untouched files.
- **Reviewer GitHub App identity:** The reusable workflow mints a short-lived installation token from optional App secrets so reviews come from the reviewer bot with its own rate limit; it falls back to the caller's `GITHUB_TOKEN` when the secrets are absent.
- **Graduation-ready packaging:** Self-contained under `agents/sdd-pr-reviewer/` with zero parent-directory (`../`) runtime dependencies so it graduates cleanly into `x-ruiz/agent-sdd-pr-reviewer` while shared CI workflows invoke it cleanly.

### Done Looks Like
- `pytest` and `ruff check` pass cleanly from `agents/sdd-pr-reviewer/`.
- All 16 acceptance tests (`TC-001`–`TC-016`) verify spec discovery, deterministic pre-checks, single-shot evaluation, advisory verdicts, inline/body review submission and fallbacks, per-commit skip, incremental re-review, ADK tool wrapping, and the reusable workflow's App-token wiring.

---

## 2. Scope

### In Scope
- Self-contained Python package `sdd-pr-reviewer` with CLI (`sdd-pr-review`), core engine, composable rubric profiles, and thin Google ADK agent (`adk web` / `adk run`).
- Reusable GitHub Actions workflow (`on: workflow_call`) triggered opt-in via PR label (`sdd-review`) or PR comment (`/review`).
- Shallow spec discovery (`NN_*.md` in `specs/`), deterministic pre-checks, single-shot Gemini Developer API evaluation, an advisory severity verdict, and one GitHub PR review per reviewed head commit (inline comments + body) submitted as the reviewer GitHub App (fallback: caller `GITHUB_TOKEN`).

### Out of Scope (Non-Goals)
- Repo scaffolding & automated CI onboarding skill for new repositories (owned by follow-up `Spec 02`).
- GCP Vertex AI / Workload Identity Federation authentication (deferred unless enterprise GCP-only repos require it).
- Blocking merges through CI exit codes (repository CI owns syntax/build gates; the reviewer's verdict is advisory) or automatic code-fix commits.
- Running target repository build or unit test suites inside the reviewer (owned by each repo's own CI jobs).

---

## 3. Functional Requirements

### Spec Discovery & Deterministic Pre-Checks

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Shallow spec discovery (`NN_*.md`) | Prevents wasting tokens scanning unrelated source files | Lists configured `specs/` path(s) only; records exact paths searched for the PR comment |
| `REQ-02` | Missing-spec `Critical` blocker | Enforces SDD discipline across all onboarded repositories | Short-circuits with a `Critical` finding and a `REQUEST_CHANGES` review at 0 LLM tokens when 0 specs exist |
| `REQ-03` | Diff filtering & token budgeting | Cuts noise and caps per-PR LLM token spend | Excludes lockfiles/binaries/generated files and trims oversized diffs deterministically |
| `REQ-04` | Deterministic pre-checks | Catches mechanical SDD defects without LLM calls | Flags banned app code blocks in modified specs and missing `README.md` changelog notices |

### Composable Profiles & Single-Shot Evaluation

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-05` | Composable stack rubric profiles | Reuses one engine across Terraform/Terragrunt, Java, and Python PRs | Always loads `sdd-core` plus auto-detected or caller-specified stack overlays (`§4.4`) |
| `REQ-06` | Single-shot Gemini evaluator | Eliminates multi-turn agent loop token burn in CI | Issues one structured-JSON request via `google-genai` (`GEMINI_API_KEY`) returning exception-only findings |
| `REQ-07` | Advisory severity verdict | Signals merge readiness without duplicating repository CI gates | `REQUEST_CHANGES` on any `Critical`/`High`; `APPROVE` otherwise; the CLI exits `0` for every completed review |

### GitHub Integration & ADK Entrypoint

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-08` | One PR review per head commit | Gives per-push history and notifications without duplicate reviews | Submits one review per reviewed head SHA with a hidden state marker; findings anchored to a changed line become inline comments, the rest go in the body; an already-reviewed SHA is skipped unless forced |
| `REQ-09` | Opt-in reusable GitHub workflow | Enables zero-duplication CI adoption across repos with `$0` idle spend | Exposes `workflow_call` gated by `sdd-review` label or `/review` comment trigger |
| `REQ-10` | Thin Google ADK agent wrapper | Supports interactive PR reviews and Q&A in `adk web` / `adk run` | Wraps the shared core engine as an ADK tool without duplicating rubric or diff logic |
| `REQ-11` | Incremental re-review | Avoids re-spending tokens on already reviewed code | Sends only the diff from the last reviewed SHA to head (limited to PR files) plus earlier findings for touched files; carries forward findings in untouched files; falls back to the full PR diff when history was rewritten |
| `REQ-12` | Reviewer GitHub App identity | Separates bot activity from the user and from `GITHUB_TOKEN` rate limits | Reusable workflow mints an installation token from optional App ID + private key secrets; falls back to `GITHUB_TOKEN` |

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
│   ├── github_client.py                 # PR metadata, diffs, prior review state, review submission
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
| `--dry-run` | `bool` (`false`) | Prints the review body, event, and inline comments without submitting to GitHub |
| `--force` | `bool` (`false`) | Ignores prior review state: reviews the full PR diff even when the head SHA was already reviewed |
| `SDD_REVIEWER_LOGIN` (env) | `str` (`github-actions[bot]`) | Login whose prior reviews are trusted as review state (the App's `<slug>[bot]`) |

### 4.3 Outputs & Exit Code Contract

| Output / Exit Code | Value / Format | Consumer |
| :--- | :--- | :--- |
| Exit `0` | Review completed (any verdict), or skipped because the head SHA was already reviewed | Workflow run status (advisory) |
| Exit `2` | Operational / config error (missing `GEMINI_API_KEY`, API failure) | CI operator / workflow diagnostics |
| PR Review | `APPROVE` / `REQUEST_CHANGES` (or `COMMENT` fallback) with body marker `<!-- sdd-pr-reviewer:review state=<base64 JSON> -->` and inline comments | Human PR reviewer; optional branch review rules |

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

permissions:
  contents: read
  pull-requests: write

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
      SDD_REVIEWER_APP_ID: ${{ secrets.SDD_REVIEWER_APP_ID }}                   # optional
      SDD_REVIEWER_APP_PRIVATE_KEY: ${{ secrets.SDD_REVIEWER_APP_PRIVATE_KEY }} # optional
```

| Reviewer GitHub App Permission | Access | Reason |
| :--- | :--- | :--- |
| Metadata | Read | Required by GitHub for every App |
| Contents | Read | Read specs, README, and compare diffs |
| Pull requests | Write | Read PR diff/reviews and submit reviews |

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
- **Advisory Only:** Findings never change the CLI exit code; only operational errors exit non-zero.
- **One Review Per Commit:** At most one review is submitted per head SHA unless `--force` is set; only reviews authored by `SDD_REVIEWER_LOGIN` and carrying the marker count as prior state.
- **Delta-Bounded Re-Reviews:** Incremental runs never send Gemini code outside `last-reviewed...head` for files in the PR (plus the governing specs and rubrics).
- **Zero Secret Leakage:** `GEMINI_API_KEY`, `GITHUB_TOKEN`, and the App private key/installation token are read solely from secrets or environment variables and never printed to logs, reviews, or errors.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| `specs/` missing or contains 0 `NN_*.md` files | Submit `REQUEST_CHANGES` review naming exact paths checked | Exit `0`; 0 LLM calls made |
| Head SHA already reviewed by `SDD_REVIEWER_LOGIN` | Skip without posting | Exit `0`; 0 LLM calls made |
| Last reviewed SHA is not an ancestor of head (force-push/rebase) | Review the full PR diff | No findings silently dropped |
| Inline comment anchor rejected (`422`) | Resubmit with every finding in the review body | Review still lands |
| Token may not `APPROVE`/`REQUEST_CHANGES` (e.g. `GITHUB_TOKEN` policy) | Resubmit as `COMMENT` with the verdict stated in the body | Review still lands |
| Missing `GEMINI_API_KEY` or malformed LLM JSON | Emit structured error without posting partial garbage | Exit `2`; no silent pass |
| Diff exceeds `--max-diff-chars` | Deterministically exclude lockfiles/generated files, then truncate with notice | Bounded token spend; notice shown in review |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Shallow spec discovery finds `specs/01_foo.md` | Returns only matching `NN_*.md` files without reading unrelated repo files; records checked paths |
| `TC-002` (`REQ-02`) | Missing `specs/` directory | Returns `Critical` finding listing checked path(s) with verdict `REQUEST_CHANGES`, makes 0 Gemini API calls, exits `0` |
| `TC-003` (`REQ-02`) | Empty `specs/` directory (or non-matching filenames) | Treated identically to missing specs: `Critical` finding, `REQUEST_CHANGES`, 0 Gemini calls, exits `0` |
| `TC-004` (`REQ-03`) | Diff contains lockfiles, binaries, and oversized hunk | Excludes lockfiles/binaries and caps payload at `--max-diff-chars` with truncation flag set |
| `TC-005` (`REQ-04`) | Modified spec contains fenced `python` code block | Deterministic pre-check emits a `High` spec-altitude finding without LLM dependency |
| `TC-006` (`REQ-05`) | Auto profile detection across `.tf`, `.java`, `.py` | Loads `sdd-core` + exact matching stack profiles without duplicates |
| `TC-007` (`REQ-06`) | Single-shot Gemini evaluation with valid specs & diff | Issues exactly 1 `google-genai` call, parses structured JSON findings, includes token usage |
| `TC-008` (`REQ-07`) | Verdict with a `Critical` or `High` finding | Verdict `REQUEST_CHANGES`; CLI exit `0` |
| `TC-009` (`REQ-08`) | Finding located on a changed line vs. off-diff | On-diff finding becomes an inline comment at that line; off-diff finding appears in the body |
| `TC-010` (`REQ-07`) | `Minor`/`Nit` findings only | Verdict `APPROVE`; findings summarized; exit `0` |
| `TC-011` (`REQ-08`) | Head SHA already reviewed by own login; marker review by another author | Own review → skipped with 0 LLM calls and no submission; other author's marker review is ignored |
| `TC-012` (`REQ-09`, `REQ-10`) | ADK tool wrapper & workflow schema validation | ADK `review_pull_request` delegates to shared engine; `.github/workflows/sdd-pr-review.yml` validates cleanly |
| `TC-013` (`REQ-11`) | Prior review at older ancestor SHA | Evaluator receives only the compare diff limited to PR files; earlier findings in untouched files are carried forward into the new review |
| `TC-014` (`REQ-11`) | Prior SHA not an ancestor of head | Full PR diff is reviewed; nothing carried forward |
| `TC-015` (`REQ-08`) | Review submission rejected (`422` on inline anchors, then on event) | Resubmits body-only, then as `COMMENT`; reports the event actually used |
| `TC-016` (`REQ-12`) | Workflow wiring with and without App secrets | Mints an App installation token when both secrets exist; otherwise uses `github.token` and `github-actions[bot]` |
