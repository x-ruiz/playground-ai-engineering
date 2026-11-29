# Spec 03: Central Reviewer Secrets via Infisical OIDC

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `.github/workflows/sdd-pr-review.yml` · Infisical Cloud · config-as-code in `x-ruiz/platform-secrets` |
| **Archetype / Tier** | Infrastructure & GitOps Contract · Full Spec (`11 TCs`) |
| **Depends On** | [`01_sdd_pr_reviewer.md`](./01_sdd_pr_reviewer.md) · [`02_repo_onboarding.md`](./02_repo_onboarding.md) |

---

## 1. Overview & Design

### TL;DR
Every repository that runs the SDD reviewer must hold its own copy of the Gemini key and the reviewer App's private key, because personal GitHub accounts have no shared secret store. This spec moves those secrets into **Infisical** and lets the reusable reviewer workflow log in with **GitHub's OIDC token**, so caller repositories hold zero secrets, rotation happens in one place, and onboarding (Spec 02) stops copying credentials.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    subgraph Caller["1. Any x-ruiz Repository"]
        CallerWF(["Caller workflow\nid-token: write · zero secrets"])
    end

    subgraph Reviewer["2. Reusable Reviewer Workflow"]
        OIDC["GitHub OIDC token\nowner_id · job_workflow_ref"]
        Fetch["Infisical login + fetch\nmasked env vars"]
        Run["Mint App token\nrun sdd-pr-review"]
    end

    subgraph Infisical["3. Infisical Cloud"]
        Identity["Machine identity\nOIDC auth · bound claims"]
        Store[("Project sdd-pr-reviewer\nenv prod · read-only path")]
    end

    IaC(["x-ruiz/platform-secrets\nOpenTofu · no values"])

    CallerWF ==>|"uses @main / tag"| OIDC
    OIDC ==>|"JWT"| Identity
    Identity ==>|"short-lived token"| Fetch
    Store -->|"3 secrets"| Fetch
    Fetch ==> Run
    IaC -.->|"defines identity, project, policy"| Identity

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF

    class Fetch,Run service
    class OIDC core
    class Identity guard
    class Store store
    class CallerWF,IaC external

    style Caller fill:#18181B,stroke:#52525B,stroke-width:1.25px,stroke-dasharray:5 4,color:#A1A1AA
    style Reviewer fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
    style Infisical fill:#16141F,stroke:#6D28D9,stroke-width:1.25px,stroke-dasharray:4 3,color:#C4B5FD
```

### Key Design Decisions
- **Infisical over GCP Secret Manager or Vault:** A vendor-neutral, open-source secrets platform adds a new industry tool without deepening GCP lock-in; it can be self-hosted later with the same contract.
- **Keyless OIDC trust:** GitHub signs a per-job token naming the repository owner and the exact reusable workflow, so no bootstrap credential is stored in any caller.
- **Trust the workflow, not the repo list:** Binding to the owner ID plus the reviewer workflow ref lets every current and future `x-ruiz` repository work without infrastructure changes, while other workflows in those repos get nothing.
- **Refs, not SHAs:** Only `refs/heads/main` and release tags are trusted, because a raw commit SHA can resolve to a commit that exists only in a fork.
- **Config-as-code without values:** `x-ruiz/platform-secrets` declares the identity, project, and access policy; secret values are set out-of-band and never enter code or state.

### Done Looks Like
- A caller workflow with no secrets and `id-token: write` receives a review on a labeled PR.
- `TC-001`–`TC-011` pass, including every negative trust case.

---

## 2. Scope

### In Scope
- Infisical project, environment, secret path, machine identity, and OIDC auth contract.
- Reusable workflow login and secret fetch with per-repo secrets as a migration fallback.
- Caller workflow template change (`id-token: write`, no `secrets:` block) and Spec 02's secrets step retirement.
- `x-ruiz/platform-secrets` as the home of the Infisical configuration.

### Out of Scope (Non-Goals)
- Implementing `x-ruiz/platform-secrets` itself (that repository's own Spec 01 owns it).
- Self-hosting Infisical (deferred; the contract is unchanged if hosting moves).
- Automated secret rotation schedules (rotation stays a manual update in Infisical).
- Secrets for anything other than the SDD reviewer.

---

## 3. Functional Requirements

### Trust & Identity

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | OIDC machine identity | Removes stored bootstrap credentials | Infisical identity uses OIDC auth against GitHub's issuer |
| `REQ-02` | Owner-bound trust | Only repositories you own qualify | Bound claim on the immutable repository owner ID |
| `REQ-03` | Workflow-bound trust | Other workflows in your repos get nothing | Bound claim on the reviewer workflow ref (main or release tags) |
| `REQ-04` | Least-privilege access | A leaked token cannot change or read other secrets | Identity has read-only access to one project path |

### Workflow Integration

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-05` | Zero-secret callers | Ends per-repo secret syncing | Reusable workflow logs in with the job's OIDC token and fetches secrets itself |
| `REQ-06` | Migration fallback | Existing callers keep working during rollout | Uses per-repo secrets only when Infisical login is disabled |
| `REQ-07` | Masked secrets | Values never appear in logs | Fetched values are registered as masked before use |
| `REQ-08` | Clear permission errors | Misconfigured callers are easy to fix | Missing `id-token: write` or denied login fails with a named cause |

### Configuration & Onboarding

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-09` | Config-as-code | Access policy is reviewable and reproducible | `x-ruiz/platform-secrets` declares §4.2 resources with no values |
| `REQ-10` | Onboarding without secrets | New repos need only the label and workflow | Spec 02 template gains `id-token: write`; its `secrets` step defaults to `skip` |

---

## 4. Contract & Blueprint

### 4.1 Infisical Secrets (Project `sdd-pr-reviewer`, Env `prod`, Path `/`)

| Secret | Consumer | Rotation |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Single-shot evaluator | Update in Infisical; next run uses it |
| `SDD_REVIEWER_APP_ID` | App token minting | Changes only if the App is recreated |
| `SDD_REVIEWER_APP_PRIVATE_KEY` | App token minting | Generate new key in GitHub, update Infisical, revoke old |

### 4.2 Resources Declared in `x-ruiz/platform-secrets`

| Resource | Setting | Value |
| :--- | :--- | :--- |
| Project | Slug | `sdd-pr-reviewer` |
| Environment | Slug | `prod` |
| Machine identity | Auth method | OIDC |
| Project membership | Role | Read-only on `prod` path `/` |

### 4.3 OIDC Auth Binding

| Field | Value | Purpose |
| :--- | :--- | :--- |
| Issuer / discovery | `https://token.actions.githubusercontent.com` | GitHub Actions OIDC |
| Audience | Infisical identity's configured audience | Token minted for Infisical only |
| Claim `repository_owner_id` | `142189345` (`x-ruiz`) | Owner binding, rename-safe |
| Claim `job_workflow_ref` | `x-ruiz/playground-ai-engineering/.github/workflows/sdd-pr-review.yml@refs/heads/main` or `@refs/tags/v*` | Workflow binding (graduation adds `x-ruiz/agent-sdd-pr-reviewer`) |
| Access token TTL | Minutes, non-renewable beyond the job | Limits leak window |

### 4.4 Reusable Workflow Inputs (Added)

| Input | Type & Default | Behavior |
| :--- | :--- | :--- |
| `infisical_identity_id` | `string` (provisioned identity ID) | Empty disables Infisical and uses per-repo secrets |
| `infisical_project_slug` | `string` (`sdd-pr-reviewer`) | Project to read |
| `infisical_env` | `string` (`prod`) | Environment to read |
| `infisical_domain` | `string` (`https://app.infisical.com`) | Changes only if Infisical is self-hosted |

`GEMINI_API_KEY` (Spec 01 §4.5) becomes `required: false`; the App secrets already are.

### 4.5 Caller Workflow Changes (Spec 01 §4.5 Triggers and `if:` Unchanged)

```yaml
permissions:
  contents: read
  pull-requests: write
  id-token: write   # lets the reviewer log in to Infisical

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
- **Workflow-Scoped Trust:** No job outside the reviewer workflow at a trusted ref can obtain an Infisical token.
- **Read-Only Identity:** The identity cannot create, update, or delete any secret or read outside §4.1.
- **No Values in Code or State:** `x-ruiz/platform-secrets` code, plans, and state contain no secret values.
- **Masked Before Use:** Every fetched value is masked before any later step runs.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Caller lacks `id-token: write` | Fail naming the missing permission | Exit `2`; no review posted |
| Claims do not match (other owner, workflow, or ref) | Infisical denies login | Exit `2`; zero secrets released |
| Infisical unreachable | Fail with service error | Exit `2`; never falls back silently |
| Fork PR (no OIDC token issued) | Skip review with a notice | No secrets requested |
| `infisical_identity_id` empty | Use per-repo secrets (Spec 01 path) | Legacy callers unchanged |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-05`) | Caller with zero secrets on a labeled PR | Review posted by `x-ruiz-sdd-reviewer[bot]` |
| `TC-002` (`REQ-02`) | Reviewer workflow called from a repo owned by someone else | Login denied; no secrets released |
| `TC-003` (`REQ-03`) | Reviewer workflow referenced at a feature branch or raw SHA | Login denied |
| `TC-004` (`REQ-03`) | Another workflow in an `x-ruiz` repo uses the identity | Login denied |
| `TC-005` (`REQ-04`) | Identity token attempts a write or another path | Request rejected |
| `TC-006` (`REQ-08`) | Caller without `id-token: write` | Exit `2` naming the permission |
| `TC-007` (`REQ-06`) | `infisical_identity_id` empty with per-repo secrets | Review runs as in Spec 01 |
| `TC-008` (`REQ-07`) | Job log inspection | No secret value appears unmasked |
| `TC-009` (`REQ-01`) | Gemini key rotated in Infisical only | Next run succeeds with no caller change |
| `TC-010` (`REQ-09`) | `platform-secrets` plan and state inspection | Contains identity, project, and policy, but no values |
| `TC-011` (`REQ-10`) | `sdd-pr-review onboard --repo <new> --apply` | PR template includes `id-token: write`; `secrets` step is `skip` |
