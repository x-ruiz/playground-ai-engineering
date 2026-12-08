# Specs

Specs are decision records: once `Implemented` they are frozen. A later change is a new spec that declares `Supersedes: NN §x`, and references only ever point to older specs. This file is the living map of what exists and what is planned.

## Index

<!-- spec-index:start -->
<!-- Generated from spec headers. Do not edit this block by hand. -->
| Spec | Title | Status | Depends On | Supersedes |
| :--- | :--- | :--- | :--- | :--- |
| [01](./01_sdd_pr_reviewer.md) | SDD PR Reviewer (ADK Agent + Single-Shot GitHub CI Gate) | `Implemented` | — | — |
| [02](./02_repo_onboarding.md) | SDD Reviewer Repository Onboarding (CLI + Thin Skill) | `Implemented` | 01 | — |
| [03](./03_graduated_repos_only.md) | SDD Reviewer Scope: Graduated Repositories Only | `Draft (Pending Approval)` | 02 | 02 §5 |
| [04](./04_review_rationale.md) | SDD Reviewer Review Rationale | `Implemented` | 01 | 01 §3 |
<!-- spec-index:end -->
