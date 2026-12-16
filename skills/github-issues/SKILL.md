---
name: github-issues
description: >-
  Create SDD-shaped GitHub issues as the agent's bot after a duplicate check, and pick an issue up as the brief for a spec. Use for "open an issue for X", "file this idea/bug", or "pick up #N".
---

# GitHub Issues (SDD-Shaped)

Governing spec: [`01_github_issues.md`](./specs/01_github_issues.md). Issues are pre-specs: intent and hints only, never contract detail. All logic lives in `scripts/issues.py` (stdlib; reads use `gh`, writes use `gh-bot <key>` per the `github-bot-identity` skill).

## Create
1. **Always ask for the target repo** (`owner/name`) and confirm it. Never infer it.
2. Build a JSON brief: `title`, `type` (`enhancement`|`bug`|`documentation`), `goal`, `context`, `non_goals`, `spec_impact` (owning spec path or `New spec`); optional `requirement_hints`, `acceptance_hints`, `related`. Save it in the scratchpad.
3. **Duplicate check first:** `python3 scripts/issues.py find-dupes --repo R --brief B`. Show the matches and let the user choose: create anyway, comment on an existing issue, or cancel.
4. `python3 scripts/issues.py create --repo R --bot <claude|agy> --brief B` prints the issue URL.
5. If `gh-bot` is unavailable (exit `2`), stop with the setup pointer and ask before any write as the user.

## Pick up
1. `python3 scripts/issues.py pickup --repo R --issue N` prints the spec brief. A closed issue needs `--confirm-closed` after the user agrees; an issue with an open spec PR reports that PR instead.
2. Hand the brief to `spec-driven-development`: it pre-fills the interview, adds `Tracking Issue: #N` to the spec header, and puts `Refs #N` in the spec PR body.
3. After opening the spec PR: `python3 scripts/issues.py link-spec --repo R --bot <key> --issue N --pr <url>` (idempotent).
4. The implementation PR (`spec-driven-implementation`) uses `Closes #N`. Never close issues any other way.

Exit codes: `0` ok, `1` usage error (nothing written), `2` GitHub or `gh-bot` failure.
