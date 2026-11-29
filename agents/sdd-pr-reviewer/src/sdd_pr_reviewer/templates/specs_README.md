# Specs

This repository follows Spec-Driven Development (SDD): every change is governed by a numbered spec in this directory before it is implemented.

- Name specs `NN_<snake_case_feature>.md` (for example `01_user_auth.md`). The SDD PR Reviewer only counts files matching `NN_*.md`.
- Start from [`_spec_template.md`](./_spec_template.md). The template itself is not a spec, so reviews keep flagging "no specs found" until a real one exists.
- Keep each spec at contract level: goals, scope, requirements (`REQ-*`), contracts, invariants, and acceptance tests (`TC-*`).
