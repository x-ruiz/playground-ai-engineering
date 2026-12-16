# AGENTS.md

Monorepo of reusable agent skills (`skills/`) and incubating Google ADK agents (`agents/`). Read this instead of re-surveying the repo.

## Layout

| Path | What it is |
| :--- | :--- |
| `skills/<name>/SKILL.md` | One skill each; detail lives in `references/`, helpers in `scripts/` |
| `skills/install_skills.py` | Symlinks every skill into `~/.claude/skills` and `~/.gemini/config/skills` |
| `skills/skill_budget.py` | Size budget check for skill descriptions, `SKILL.md` and references |
| `agents/sdd-pr-reviewer/` | Python 3.11+ (uv, hatchling) SDD PR reviewer; own `README.md` and `specs/` |
| `.github/workflows/` | `sdd-pr-review.yml` (reusable reviewer), `skills-ci.yml` (skill checks) |

## Commands

| Task | Command |
| :--- | :--- |
| Skill script tests | `python3 -I -m unittest discover -s skills/spec-driven-development/tests` |
| Skill size budget | `python3 -I skills/skill_budget.py` |
| Spec lint (+ index) | `python3 skills/spec-driven-development/scripts/check_spec.py <specs-dir> [--index]` |
| Mermaid validate | `python3 skills/mermaid-diagrams/scripts/validate_mermaid.py --strict-warnings <file.md>` |
| Reviewer tests | `cd agents/sdd-pr-reviewer && uv run pytest` |
| Reviewer lint | `cd agents/sdd-pr-reviewer && uv run ruff check . && uv run ruff format --check .` |
| Install skills | `python3 skills/install_skills.py` |

## Conventions

- Git remote is `project-skills` (not `origin`); default branch `main`; never push to it directly. Branches: `feat|fix|chore|docs|spec/<slug>`.
- GitHub writes go through `gh-bot claude …` (see `skills/github-bot-identity`), not plain `gh`.
- Specs: `specs/NN_<snake_case>.md`, no application code blocks, at most 1 Mermaid diagram (Obsidian Violet). Implemented specs are frozen; supersede with a new spec.
- Skill token budget: description ≤ 400 chars, `SKILL.md` ≤ 9 KB, any reference ≤ 16 KB. Put detail in `references/`, and repeated rules in exactly one place.
- Repo and directory names are kebab-case. Stdlib-only for skill scripts (Python 3.11+).
- Every change to a skill or the reviewer updates the root `README.md` table and, where it applies, a changelog entry.

## Don't

- Don't read `agents/sdd-pr-reviewer/.venv/` or `dist/` (vendored and generated; they contain unrelated `SKILL.md` files).
- Don't commit `config.yaml`, `.env*`, `sdd-pr-review.yml`, or `.adk/` (gitignored local state).
