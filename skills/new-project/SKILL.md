---
name: new-project
description: Use when the user asks to create, start, scaffold, or build a new project, app, library, agent, or platform (e.g. "create a project to do x, y, z"). Asks the placement questions needed to fit the x-ruiz multi-repo setup before creating anything.
---

# New project in the x-ruiz repo setup

Context: `x-ruiz/README.md` (imported by the workspace `CLAUDE.md`) defines the setup. Re-read it if not in context. Nothing is created until the questions below are settled.

## 1. Infer, then ask only what's unclear

From the request, infer what you can. Use `AskUserQuestion` (max 4 questions per call, recommended option first) for the rest. Skip any question the request already answers.

1. **Stage / placement** (most important):
   - Default recommendation: incubate in the matching `playground-*` monorepo (`playground-data-engineering`, `playground-cloud-engineering`, `playground-software-engineering`, `playground-ai-engineering`) as a self-contained subproject with no cross-project imports, so it can graduate later.
   - Standalone from day one only if it has a defined problem, design, and scope: `project-*` (end-to-end build), `platform-*` (shared infra others deploy onto), `foundation-*` (org-level base, one per cloud), `sdk-*` (versioned library), `agent-*` (ADK agent), `tutorial-*` (single-concept exercise).
2. **Discipline**, if going into a playground: data, cloud, software, or AI engineering.
3. **Name**: propose a kebab-case name with the right prefix; let the user confirm or change.
4. **Stack**: language and key tools (default to those in the README for that area, e.g. Java/Maven, Python/uv, OpenTofu/Terragrunt, Google ADK).
5. **Remote**: create a GitHub repo under `x-ruiz` (private or public) or local only? Standalone repos only.

Overview is not a question either: every new project gets an `OVERVIEW.md` (project root, or the repo root if standalone) before its first spec. It is a high-level picture that does not replace specs. Sections: Purpose, Who It Is For, Goals, Deliverables, How It Fits Together, Feature Areas and Spec Roadmap (spec number, feature, status), Constraints and Non-Goals, Tech Direction, Risks and Open Questions. Keep it public-safe (no personal details in public repos) and link it from the project `README.md`. Update the roadmap table as specs land.

Agent context is not a question either: every project gets a short `AGENTS.md` (run and test commands, "follow SDD", "read `OVERVIEW.md` before planning or speccing") plus a `CLAUDE.md` containing only `@AGENTS.md`. Never `@`-import `OVERVIEW.md` or specs (they would load every session); point to them instead.

Process is not a question: every new project follows SDD (`specs/NN_*.md`). Create `specs/`, then write the overview and draft the first spec with `spec-driven-development` (propose a split if the request is large) before any application code; implement approved specs with `spec-driven-implementation`.

## 2. Confirm the plan

State in 3-4 lines: location (full path), name, stack, remote, process. Wait for a go-ahead if anything was assumed.

## 3. Create

- Playground subproject: create it inside the playground repo on a new branch (never commit to `main`); keep it self-contained with its own README and CI workflow so it can be split out.
- Standalone repo: create the directory as a sibling under the workspace root, `git init`, branch before the first commit, add `README.md`, `OVERVIEW.md`, `AGENTS.md`, and `CLAUDE.md`. Create the GitHub repo only if the user chose a remote, via `gh-bot claude …` (skill: `github-bot-identity`).
- Don't push, open PRs, or merge without being asked.

## 4. Keep the map current

When a new repo, playground, or graduation changes the picture, update both in the same pass, each on a branch/PR as appropriate:
- the matching table in `x-ruiz/README.md` (repo: `x-ruiz`);
- the hand-written summary in the workspace `CLAUDE.md` (prefix table, flow, playground list). It is outside any git repo, so edit it directly.
