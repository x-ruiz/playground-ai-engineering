# Spec 02: SDD Reviewer Repository Onboarding (CLI + Thin Skill)

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `agents/sdd-pr-reviewer` (`sdd-pr-review onboard`) · `skills/sdd-reviewer-onboarding` · Python `>=3.11` · `gh` / `git` |
| **Archetype / Tier** | CLI Tool · Full Spec (`10 TCs`) |
| **Depends On** | [`01_sdd_pr_reviewer.md`](./01_sdd_pr_reviewer.md) |

---

## 1. Overview & Design

### TL;DR
Onboarding a repository to the SDD reviewer is a manual README runbook plus an unspecified `sync_secrets.sh` helper, so every repo is set up slightly differently. This spec defines `sdd-pr-review onboard`: an idempotent, single-repository command that prints a plan by default and, with `--apply`, creates the `sdd-review` label, sets the interim reviewer secrets, and opens one PR that adds the caller workflow (plus a `specs/` template when the repo has no specs). A thin skill lets Claude and agy run the same command.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    subgraph Callers["1. Entrypoints"]
        Human(["Operator CLI"])
        Skill(["sdd-reviewer-onboarding skill\nClaude · agy"])
    end

    subgraph Onboard["2. sdd-pr-review onboard"]
        Preflight["Preflight\nrepo exists · admin · tools"]
        Plan["Plan\nlabel · secrets · workflow · scaffold\ncreate / exists / skip"]
        Apply["Apply · --apply only\nidempotent steps"]
    end

    subgraph Target["3. Target Repository"]
        Label[("sdd-review label")]
        Secrets[("Interim Actions secrets")]
        PR[("Onboarding PR\ncaller workflow + specs/ template")]
    end

    Human ==> Preflight
    Skill -->|"same CLI"| Preflight
    Preflight ==> Plan
    Plan ==>|"--apply"| Apply
    Apply -->|"as operator"| Label
    Apply -->|"as operator"| Secrets
    Apply ==>|"push as operator · PR as bot"| PR

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF

    class Plan core
    class Apply service
    class Preflight guard
    class Label,Secrets,PR store
    class Human,Skill external

    style Callers fill:#18181B,stroke:#52525B,stroke-width:1.25px,stroke-dasharray:5 4,color:#A1A1AA
    style Onboard fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
    style Target fill:#16141F,stroke:#6D28D9,stroke-width:1.25px,stroke-dasharray:4 3,color:#C4B5FD
```

### Key Design Decisions
- **Deterministic CLI, thin skill:** Onboarding logic lives in the tested reviewer package; the skill only runs the plan, shows it, and applies on confirmation, so Claude and agy cannot drift.
- **Plan first, apply explicitly:** Every run prints the full step plan; nothing changes without `--apply`, matching the review-before-mutate habit of the rest of the repo.
- **Push as operator, PR as bot:** Writing `.github/workflows/*` needs a workflows permission no bot App holds, so commits are pushed with the operator's credentials and only the PR is opened by the agent's bot.
- **Template, not a stub spec:** The `specs/` scaffold never contains an `NN_*.md` file, so the reviewer's missing-spec `Critical` keeps firing until a real spec is written.
- **Interim secrets are temporary:** Per-repo secrets are set only until Spec 03's central secrets broker lands, which retires this step.

### Done Looks Like
- `uv run ruff check src tests` and `uv run pytest` pass from `agents/sdd-pr-reviewer/`.
- `TC-001`–`TC-010` pass, and `sdd-pr-review onboard --repo <repo> --apply` on a fresh repo yields a reviewed-ready PR.

---

## 2. Scope

### In Scope
- `sdd-pr-review onboard` subcommand for exactly one repository per run.
- Idempotent provisioning of the label, interim secrets, caller workflow PR, and `specs/` template.
- `skills/sdd-reviewer-onboarding/SKILL.md` delegating to the CLI.
- Replacing `agents/sdd-pr-reviewer/scripts/sync_secrets.sh` and the README's manual onboarding steps.

### Out of Scope (Non-Goals)
- Onboarding many repositories in one run (operators loop in the shell).
- Long-term per-repo secrets (replaced by Spec 03's central secrets broker).
- Branch protection, rulesets, or required checks (the reviewer is advisory).
- Offboarding or deleting anything from a target repository.

---

## 3. Functional Requirements

### Planning & Safety

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Preflight checks | Fails fast before any partial setup | Verifies repo access, admin rights, and required local tools/credentials |
| `REQ-02` | Plan-first execution | Lets the operator review every change | Prints each step's planned action; mutates only with `--apply` |
| `REQ-03` | Idempotent re-runs | Safe to re-run after partial failure or drift | Detects existing state per step and reports `exists` instead of re-creating |

### Provisioning Steps

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-04` | Trigger label | Lets the operator opt PRs into review | Creates `sdd-review` when missing |
| `REQ-05` | Interim secrets | Reviewer needs credentials until Spec 03 | Sets missing reviewer secrets from local sources; never overwrites unless asked |
| `REQ-06` | Caller workflow PR | Workflow changes stay reviewable | Pushes an onboarding branch with the rendered caller workflow and opens or updates one PR |
| `REQ-07` | `specs/` template | Guides the first real spec without faking one | Adds a non-numbered template to the PR only when no `NN_*.md` spec exists |

### Agent Entrypoint & Migration

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-08` | Thin onboarding skill | Agents onboard repos the same way humans do | Skill runs plan, shows it, applies on user confirmation |
| `REQ-09` | Backward-compatible CLI | Existing CI callers keep working | Invocation without a subcommand remains review mode (Spec 01 §4.2) |

---

## 4. Contract & Blueprint

### 4.1 Subcommands

| Command | Arguments | Exit Codes |
| :--- | :--- | :--- |
| `sdd-pr-review onboard` | `--repo owner/name` plus flags in §4.2 | `0` plan printed or all steps done/existing · `2` preflight or step failure |
| `sdd-pr-review` (no subcommand) | Spec 01 §4.2 | Unchanged (Spec 01 §4.3) |

### 4.2 Flags (`onboard`)

| Flag | Type & Default | Behavior |
| :--- | :--- | :--- |
| `--repo` | `str` (required) | Single target repository slug |
| `--apply` | `bool` (`false`) | Execute the plan; without it, zero mutation |
| `--bot` | `str` (unset) | `gh-bot` key used to open the PR; unset opens it as the operator |
| `--workflow-ref` | `str` (`main`) | Ref the caller's `uses:` line pins the reviewer workflow to |
| `--spec-dir` | `str` (`specs`) | Directory checked for `NN_*.md` and used for the template |
| `--skip-secrets` | `bool` (`false`) | Omit the interim secrets step |
| `--rotate-secrets` | `bool` (`false`) | Overwrite existing reviewer secrets |

### 4.3 Steps & Plan Statuses

| Step | Statuses | Applied As |
| :--- | :--- | :--- |
| `label` | `create` · `exists` | Operator |
| `secrets` | `create` · `exists` · `rotate` · `skip` | Operator |
| `caller_workflow` | `create` · `update` · `exists` | Push as operator, PR as `--bot` |
| `specs_template` | `create` · `skip` (specs exist) | Same PR as `caller_workflow` |

### 4.4 Inputs (Credentials & Sources)

| Input | Source | Used For |
| :--- | :--- | :--- |
| Operator GitHub auth | `gh` login | Preflight, label, secrets, `git push` |
| Bot credentials | `gh-bot <key>` config | Opening/updating the PR |
| Gemini API key | `GEMINI_API_KEY` env or hidden prompt | `secrets` step |
| Reviewer App ID & key | `~/.config/gh-bot/sdd-reviewer/` | `secrets` step |

### 4.5 Outputs

| Output | Format | Consumer |
| :--- | :--- | :--- |
| Plan table | One line per step: name, status, detail | Operator / skill |
| Onboarding branch | `chore/sdd-reviewer-onboarding` | Target repo |
| Onboarding PR | Caller workflow (+ template) with summary body | Repository owner |

```bash
sdd-pr-review onboard --repo x-ruiz/demo                      # plan only
sdd-pr-review onboard --repo x-ruiz/demo --apply --bot claude # apply, PR as x-ruiz-claude[bot]
```

---

## 5. Invariants & Failure Modes

### Key Invariants
- **Zero Mutation Without `--apply`:** Plan mode performs only read calls.
- **Never the Default Branch:** Onboarding never pushes to, or merges into, the target's default branch.
- **No Secret Disclosure:** Secret values never appear in stdout, stderr, the PR, or the plan.
- **No Fake Specs:** The scaffold never creates a file matching `NN_*.md`.
- **One Repository Per Run:** The command never touches a repository other than `--repo`.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| Repo missing or operator lacks admin | Preflight error naming the missing access | Exit `2`; zero mutation |
| `--bot` given but not configured | Preflight error with setup pointer | Exit `2`; zero mutation |
| Gemini key absent with secrets step active | Preflight error | Exit `2`; zero mutation |
| A step fails mid-apply | Stop; print completed and remaining steps | Exit `2`; re-run resumes idempotently |
| Caller workflow already present but different | Plan `update`; PR shows the change | Existing file never overwritten on the default branch |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-02`) | Plan mode on a fresh repo | Prints every step as `create`; zero write calls |
| `TC-002` (`REQ-04`–`REQ-07`) | `--apply` on a fresh repo | Label created, secrets set, one PR with workflow + template |
| `TC-003` (`REQ-03`) | Re-run after successful apply | Every step `exists`/`skip`; existing PR reused; no new writes |
| `TC-004` (`REQ-07`) | Repo already has `NN_*.md` specs | `specs_template` is `skip`; PR has only the workflow |
| `TC-005` (`REQ-07`) | Scaffolded repo reviewed | Template is not `NN_*.md`; reviewer still reports missing-spec `Critical` |
| `TC-006` (`REQ-05`) | Secrets exist; with and without `--rotate-secrets` | Skipped without the flag; overwritten with it |
| `TC-007` (`REQ-01`) | Operator lacks admin | Exit `2` before any write |
| `TC-008` (`REQ-06`) | `--bot claude` apply | Branch pushed by operator; PR author is the bot; default branch untouched |
| `TC-009` (`REQ-05`) | Output and PR inspection | No secret value appears anywhere |
| `TC-010` (`REQ-08`, `REQ-09`) | Skill and legacy CLI | Skill delegates to `onboard`; no-subcommand invocation still reviews |
