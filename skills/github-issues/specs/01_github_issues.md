# Spec 01: GitHub Issues Skill (SDD-Shaped Issues + Issue → Spec Handoff)

| Field | Value |
| :--- | :--- |
| **Status** | `Draft (Pending Approval)` |
| **Owner** | Xavier Ruiz |
| **Component** | `skills/github-issues` (`SKILL.md` + `scripts/issues.py`) · Python stdlib · `gh` / `gh-bot` |
| **Archetype / Tier** | CLI Tool · Full Spec (`11 TCs`) |
| **Depends On** | `skills/github-bot-identity` · `skills/spec-driven-development` · `skills/spec-driven-implementation` |

---

## 1. Overview & Design

### TL;DR
Agents currently write GitHub issues ad hoc: each one has a different shape, nothing checks for duplicates, and nothing connects an issue to the spec and PRs that eventually resolve it. This spec defines a `github-issues` skill that writes issues in one SDD shape as the agent's bot, after a duplicate check, and a pickup flow that turns an issue into the brief for `spec-driven-development`. The spec PR references the issue, and the implementation PR closes it.

### Architecture

```mermaid
%%{init: {"theme": "base", "themeCSS": "svg { background-color: #09090B !important; border-radius: 8px; }", "themeVariables": {"darkMode": true, "background": "#09090B", "mainBkg": "#18181B", "textColor": "#F4F4F5", "primaryColor": "#18181B", "primaryTextColor": "#F4F4F5", "primaryBorderColor": "#7C3AED", "lineColor": "#A855F7", "secondaryColor": "#16141F", "tertiaryColor": "#0F0F14", "edgeLabelBackground": "#18181B", "clusterBkg": "#0F0F14", "clusterBorder": "#52525B", "titleColor": "#D8B4FE", "fontFamily": "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif", "fontSize": "13px"}, "flowchart": {"curve": "basis", "nodeSpacing": 42, "rankSpacing": 56, "padding": 14}}}%%
flowchart LR
    subgraph Create["1. Create Flow"]
        Ask(["User request\nidea · bug · TODO"])
        Repo{"Confirm target repo\nalways asked"}
        Dupes{"Duplicate check\nopen issues · top matches"}
        New["issues.py create\nSDD body · labels\nas agent bot"]
    end

    subgraph Track["2. GitHub"]
        Issue[("Issue #N\nsdd label · owning spec")]
        SpecPR[("Spec PR\nRefs #N")]
        ImplPR[("Implementation PR\nCloses #N")]
    end

    subgraph Pickup["3. Pickup Flow"]
        Brief["issues.py pickup\nissue → spec brief"]
        SDD["spec-driven-development\nbrief pre-fills interview"]
    end

    Ask ==> Repo
    Repo ==> Dupes
    Dupes -.->|"matches · user decides"| Ask
    Dupes ==>|"no match or create anyway"| New
    New ==>|"gh-bot"| Issue
    Issue ==>|"pick up #N"| Brief
    Brief ==> SDD
    SDD ==>|"opens"| SpecPR
    SpecPR -.->|"link comment on issue"| Issue
    SpecPR ==>|"approved → implement"| ImplPR
    ImplPR -.->|"merge closes"| Issue

    classDef core fill:#2E1065,stroke:#A855F7,stroke-width:2px,color:#F5F3FF
    classDef service fill:#18181B,stroke:#7C3AED,stroke-width:1.5px,color:#F4F4F5
    classDef store fill:#09090B,stroke:#C084FC,stroke-width:1.5px,color:#EDE9FE
    classDef external fill:#27272A,stroke:#71717A,stroke-width:1.5px,color:#E4E4E7
    classDef guard fill:#3B0764,stroke:#E879F9,stroke-width:2px,stroke-dasharray:5 3,color:#FAF5FF

    class New,Brief core
    class SDD service
    class Issue,SpecPR,ImplPR store
    class Ask external
    class Repo,Dupes guard

    style Create fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
    style Track fill:#16141F,stroke:#6D28D9,stroke-width:1.25px,stroke-dasharray:4 3,color:#C4B5FD
    style Pickup fill:#0F0F14,stroke:#52525B,stroke-width:1.5px,color:#D8B4FE
```

### Key Design Decisions
- **Thin skill, deterministic script:** Duplicate search, body rendering, creation, and linking live in one stdlib script, so Claude and agy produce identical issues.
- **Issues are pre-specs, not specs:** An issue records intent and hints (goal, non-goals, spec impact) but never contract detail; contracts belong in the spec written at pickup.
- **Always confirm the repo:** Issues are cheap to create and annoying to move, so the target repo is confirmed with the user every time.
- **Refs at spec time, Closes at implementation time:** The issue stays open until the code that resolves it merges, which keeps the morning digest honest.
- **Bot-authored, never a silent fallback:** All writes go through `gh-bot <key>` and follow `github-bot-identity`'s no-fallback rule.

### Done Looks Like
- `python3 -m unittest discover skills/github-issues/tests` passes, and `TC-001`–`TC-011` pass.
- Asking an agent to "open an issue for X" and later "pick up #N" yields an SDD-shaped issue, a spec PR with `Refs #N`, and a link comment on the issue.

---

## 2. Scope

### In Scope
- `skills/github-issues/SKILL.md` with the create and pickup workflows.
- `scripts/issues.py` with the subcommands in §4.1.
- One SDD issue body template (§4.3) and the `sdd` label.
- Small additions to `spec-driven-development` (accept an issue brief, `Refs #N`, `Tracking Issue` header row) and `spec-driven-implementation` (`Closes #N`).

### Out of Scope (Non-Goals)
- Converting `- [ ]` TODOs from PR or issue bodies into issues.
- Triage, relabeling, or closing issues by any path other than an implementation PR merge.
- Bulk creation across repositories in one run.
- GitHub Projects boards, milestones, or assignees.

---

## 3. Functional Requirements

### Create Flow

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-01` | Confirmed target repo | Prevents issues landing in the wrong repo | Skill always asks; script requires an explicit repo |
| `REQ-02` | Duplicate check before create | Avoids parallel issues for one idea | Searches open issues in the target repo and returns ranked matches |
| `REQ-03` | User decides on matches | Merging ideas is a judgment call | Skill shows matches and offers create anyway, comment on existing, or cancel |
| `REQ-04` | SDD-shaped body | Every issue is pickup-ready | Script renders the §4.3 template from a structured brief |
| `REQ-05` | Labels | Issues are filterable by type and process | Applies `sdd` plus one type label; creates `sdd` if missing |
| `REQ-06` | Bot authorship | Agent activity is attributable | Writes via `gh-bot <key>`; stops with a setup pointer if unavailable |

### Pickup & Linking

| ID | What | Why | How |
| :--- | :--- | :--- | :--- |
| `REQ-07` | Issue → spec brief | The spec interview starts from recorded intent | Script converts an issue into a brief that `spec-driven-development` reads before Round 1 |
| `REQ-08` | Spec PR references issue | Traceability without closing early | Spec PR body includes `Refs #N`; spec header gains a `Tracking Issue` row |
| `REQ-09` | Link comment on issue | The issue shows where work happens | Script comments the spec PR link on the issue, once per PR |
| `REQ-10` | Implementation PR closes issue | Issue closes exactly when code merges | `spec-driven-implementation` adds `Closes #N` when the spec has a `Tracking Issue` |

---

## 4. Contract & Blueprint

### 4.1 Subcommands

| Command | Purpose | Writes |
| :--- | :--- | :--- |
| `issues.py find-dupes` | Ranked open-issue matches for a title + summary | None |
| `issues.py create` | Render the SDD body and create the issue | Issue (+ `sdd` label if missing) |
| `issues.py pickup` | Print a spec brief for one issue | None |
| `issues.py link-spec` | Comment a spec PR link on the issue | One comment |

### 4.2 Flags

| Flag | Applies To | Behavior |
| :--- | :--- | :--- |
| `--repo owner/name` | All (required) | Target repository; never inferred |
| `--bot <key>` | `create`, `link-spec` (required) | `gh-bot` identity for writes |
| `--brief <path>` | `find-dupes`, `create` | JSON brief (§4.4); `type` is `enhancement`, `bug`, or `documentation` |
| `--issue <n>` | `pickup`, `link-spec` | Issue number |
| `--pr <url>` | `link-spec` | Spec PR URL |

### 4.3 Issue Body Sections

| Section | Content | Required |
| :--- | :--- | :--- |
| Goal | One or two sentences on the outcome | Yes |
| Context | Why now; links to PRs, issues, or examples | Yes |
| Non-Goals | What this issue will not cover | Yes |
| Spec Impact | Owning spec path, or `New spec` | Yes |
| Requirement Hints | Candidate behaviors, not contract detail | No |
| Acceptance Hints | Candidate checks for future `TC-*` rows | No |
| Related | Linked issues and PRs | No |

### 4.4 Brief (Input to `find-dupes` / `create`)

```json
{
  "title": "Repo onboarder: central CI workflow repo",
  "type": "enhancement",
  "goal": "Onboarded repos reference shared workflows instead of copying them.",
  "context": "Spun out of PR #8.",
  "non_goals": ["Migrating existing repos in this issue"],
  "spec_impact": "agents/sdd-repo-onboarder/specs/01_sdd_repo_onboarder.md",
  "requirement_hints": ["Callers contain no copied job logic"],
  "acceptance_hints": ["Generated caller has only triggers, inputs, secrets: inherit"],
  "related": ["#24", "#22"]
}
```

### 4.5 Outputs

| Output | Format | Consumer |
| :--- | :--- | :--- |
| Duplicate matches | JSON list: number, title, URL, score | Skill |
| Created issue | Issue URL on stdout | Skill / user |
| Spec brief | Markdown: goal, context, non-goals, spec impact, hints, issue link | `spec-driven-development` |

Exit codes: `0` success, `1` usage error, `2` GitHub or `gh-bot` failure.

---

## 5. Invariants & Failure Modes

### Key Invariants
- **No Unconfirmed Repo:** No issue is created without an explicit `--repo` the user confirmed.
- **Duplicate Check First:** `create` is never run in the skill flow without a preceding `find-dupes`.
- **Bot Writes Only:** Every write uses `gh-bot`; the user's identity is never a silent fallback.
- **Never Closes Directly:** The skill and script never close issues; only an implementation PR merge does.
- **Idempotent Linking:** Re-running `link-spec` for the same PR adds no second comment.

### Failure Modes

| Condition | Expected Behavior | Guarantee |
| :--- | :--- | :--- |
| `gh-bot` key missing or app not installed | Stop with a setup pointer; ask before any user-identity write | Exit `2`; no issue created |
| Brief missing a required section | Usage error naming the field | Exit `1`; no API call |
| Picked-up issue is closed | Warn and require explicit confirmation | No brief until confirmed |
| Issue already linked to an open spec PR | Report the existing PR instead of starting a new spec | No second spec PR |
| Label creation fails | Create the issue without `sdd` and report it | Issue still created |

---

## 6. Acceptance & Verification (`TC-*`)

| Case | Scenario | Pass Condition |
| :--- | :--- | :--- |
| `TC-001` (`REQ-01`) | Skill asked to create with no repo named | Asks for the repo; no API write until answered |
| `TC-002` (`REQ-02`) | Similar open issue exists | `find-dupes` returns it as the top match |
| `TC-003` (`REQ-03`) | User picks "comment on existing" | No new issue; one comment on the match |
| `TC-004` (`REQ-04`) | Valid brief | Body contains every required §4.3 section in order |
| `TC-005` (`REQ-04`) | Brief missing `goal` | Exit `1`; no API call |
| `TC-006` (`REQ-05`) | Repo lacks `sdd` label | Label created; issue has `sdd` + type label |
| `TC-007` (`REQ-06`) | `--bot claude` create | Issue author is `x-ruiz-claude[bot]` |
| `TC-008` (`REQ-06`) | Bot not configured | Exit `2`; nothing created |
| `TC-009` (`REQ-07`) | `pickup` on an SDD issue | Brief includes goal, non-goals, spec impact, and issue link |
| `TC-010` (`REQ-08`, `REQ-09`) | Spec PR opened from a brief; `link-spec` run twice | PR body has `Refs #N`; spec has `Tracking Issue`; exactly one link comment |
| `TC-011` (`REQ-10`) | Implementation PR for a spec with `Tracking Issue` | PR body has `Closes #N`; merge closes the issue |
