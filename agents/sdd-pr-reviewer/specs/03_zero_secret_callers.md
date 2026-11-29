# Spec 03: Zero-Secret Callers via the Secret Management Platform

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `.github/workflows/sdd-pr-review.yml` · `sdd-pr-review onboard` caller template |
| **Archetype / Tier** | Infrastructure & GitOps Contract · Full Spec (`7 TCs`) |
| **Depends On** | [`01_sdd_pr_reviewer.md`](./01_sdd_pr_reviewer.md) · [`02_repo_onboarding.md`](./02_repo_onboarding.md) · [SMP Spec 01: Secrets Store & GitHub OIDC Trust](https://github.com/x-ruiz/playground-information-security/blob/main/platform-secret-manager/specs/01_secrets_store_and_oidc_trust.md) |

---

## 1. Overview & Design

### TL;DR
Today every repository that runs the reviewer holds its own copy of `GEMINI_API_KEY` and the reviewer App credentials, copied in by Spec 02's interim `secrets` step. This spec makes the reusable workflow fetch those secrets itself from the **Secret Management Platform (SMP)**, logging in with the job's GitHub OIDC token. Caller repositories then hold zero secrets and onboarding stops copying credentials. SMP's store, trust rules, and outputs are defined in SMP Spec 01; this spec covers only the reviewer's side.

### Mental Model
- **Before:** caller repo secrets → `secrets:` block → reviewer.
- **After:** caller grants `id-token: write` → reviewer gets a GitHub OIDC token → SMP checks "x-ruiz repo, reviewer workflow, trusted ref" → reviewer reads its 3 secrets, masked.
- **Rollout:** callers still passing secrets keep working until they're migrated (fallback, `REQ-02`).

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    subgraph Caller["1. Any x-ruiz Repository"]
        CallerWF(["Caller workflow\nid-token: write · zero secrets"])
    end

    subgraph Reviewer["2. Reusable Reviewer Workflow"]
        OIDC["Request OIDC token\nUSP audience"]
        Fetch["SMP login + fetch\nmask before use"]
        Run["Mint App token\nrun sdd-pr-review"]
    end

    SMP[("SMP on Infisical\nproject sdd-pr-reviewer · read-only")]

    CallerWF ==>|"uses @main / tag"| OIDC
    OIDC ==>|"JWT"| SMP
    SMP ==>|"3 secrets"| Fetch
    Fetch ==> Run

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7

    class Fetch,Run service
    class OIDC core
    class SMP store
    class CallerWF external

    style Caller fill:#18181B,stroke:#52525B,stroke-width:1.25px,stroke-dasharray:5 4,color:#A1A1AA
    style Reviewer fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
```

### Key Design Decisions
- **The reusable workflow fetches, callers don't:** Login logic lives in one place, so callers stay a few lines and inherit fixes automatically.
- **Opt-in by input, with fallback:** An empty `smp_identity_id` keeps the Spec 01 per-repo-secrets path, so rollout never breaks existing callers.
- **Fail closed:** If SMP login is enabled and fails, the run fails with a named cause instead of silently falling back to whatever per-repo secrets exist.
- **Inputs mirror SMP's outputs:** Each new input maps 1:1 to a SMP Spec 01 §4.4 output, so wiring is copy-paste from `tofu output`.

### Done Looks Like
- A caller workflow with no secrets and `id-token: write` receives a review on a labeled PR.
- `sdd-pr-review onboard` sets up new repos without touching secrets.
- `TC-001`–`TC-007` pass.

---

## 2. Scope

### In Scope
- SMP login and secret fetch in `sdd-pr-review.yml`, with per-repo secrets as a migration fallback.
- New workflow inputs (§4.2) and `GEMINI_API_KEY` becoming optional.
- Caller template change (`id-token: write`, no `secrets:` block) and Spec 02's `secrets` step defaulting to `skip`.

### Out of Scope (Non-Goals)
- Provisioning SMP identities, projects, or trust bindings (SMP Spec 01).
- Deleting existing per-repo secrets from already-onboarded repos (manual cleanup after migration).
- Secrets for any workflow other than the reviewer.

---

## 3. Functional Requirements

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Zero-secret callers | Ends per-repo secret copying | Reusable workflow logs in to SMP with the job's OIDC token and fetches §4.1 itself |
| `REQ-02` | Migration fallback | Existing callers keep working during rollout | Uses per-repo secrets only when `smp_identity_id` is empty |
| `REQ-03` | Masked secrets | Values never appear in logs | Fetched values are registered as masked before any later step |
| `REQ-04` | Clear failure causes | Misconfigured callers are easy to fix | Missing `id-token: write`, denied login, or SMP outage each fail with a named cause |
| `REQ-05` | Onboarding without secrets | New repos need only the label and workflow | Spec 02 caller template gains `id-token: write`; its `secrets` step defaults to `skip` |
| `REQ-06` | Fork-safe | Fork PRs never request secrets | When GitHub issues no OIDC token (fork PR), skip the review with a notice |

---

## 4. Contract & Blueprint

### 4.1 Secrets Consumed (SMP Consumer `sdd-pr-reviewer`, Env `prod`)

| Secret | Used By |
| :--- | :--- |
| `GEMINI_API_KEY` | Single-shot evaluator |
| `SDD_REVIEWER_APP_ID` | App token minting |
| `SDD_REVIEWER_APP_PRIVATE_KEY` | App token minting |

### 4.2 Reusable Workflow Inputs (Added)

| Input | Type & Default | Source (SMP Spec 01 §4.4) |
| :--- | :--- | :--- |
| `smp_identity_id` | `string` (provisioned ID) | `identity_id`; empty disables SMP and uses per-repo secrets |
| `smp_oidc_audience` | `string` | `oidc_audience` |
| `smp_project_slug` | `string` (`sdd-pr-reviewer`) | `project_slug` |
| `smp_environment` | `string` (`prod`) | `environment` |
| `smp_domain` | `string` (`https://app.infisical.com`) | `domain` |

`GEMINI_API_KEY` (Spec 01 §4.5) becomes `required: false`; the App secrets already are.

### 4.3 Caller Workflow (Spec 01 §4.5 Triggers and `if:` Unchanged)

```yaml
permissions:
  contents: read
  pull-requests: write
  id-token: write   # lets the reviewer log in to SMP

jobs:
  sdd-review:
    uses: x-ruiz/playground-ai-engineering/.github/workflows/sdd-pr-review.yml@main
    with:
      profiles: auto
    # no secrets: block
```

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Zero Caller Secrets:** A caller using the default inputs passes no secrets and stores none.
- **Masked Before Use:** Every fetched value is masked before any later step runs.
- **No Silent Fallback:** With SMP enabled, a SMP failure never falls back to per-repo secrets.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Caller lacks `id-token: write` | Fail naming the missing permission | Exit `2`; no review posted |
| SMP denies login | Fail naming the denial | Exit `2`; zero secrets used |
| SMP unreachable | Fail with service error | Exit `2`; no fallback |
| Fork PR (no OIDC token issued) | Skip review with a notice | No secrets requested |
| `smp_identity_id` empty | Use per-repo secrets (Spec 01 path) | Legacy callers unchanged |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Caller with zero secrets on a labeled PR | Review posted by `x-ruiz-sdd-reviewer[bot]` |
| `TC-002` (`REQ-02`) | `smp_identity_id` empty with per-repo secrets | Review runs as in Spec 01 |
| `TC-003` (`REQ-03`) | Job log inspection | No secret value appears unmasked |
| `TC-004` (`REQ-04`) | Caller without `id-token: write` | Exit `2` naming the permission |
| `TC-005` (`REQ-04`) | SMP enabled but login denied, per-repo secrets present | Exit `2`; per-repo secrets not used |
| `TC-006` (`REQ-05`) | `sdd-pr-review onboard --repo <new> --apply` | Caller includes `id-token: write`; `secrets` step is `skip` |
| `TC-007` (`REQ-06`) | Labeled PR from a fork | Review skipped with a notice; no SMP request |
