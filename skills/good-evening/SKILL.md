---
name: good-evening
description: >-
  End-of-day programming close-out for x-ruiz. Reads the pinned "📋 Daily checklist"
  GitHub issue (rebuilt each morning by the cloud routine), checks off the TODOs the user
  ticked in their source PR/issue bodies, reports PRs handled today, sweeps local repos
  for loose ends (uncommitted work, unpushed commits, stashes), and posts a day summary
  on the checklist issue. Use when the user says "good evening", "close out my day",
  "end of day", "wrap up", or invokes /good-evening.
---

# Good Evening: Close Out the Programming Day

Counterpart of the **morning routine** (cloud routine "x-ruiz open PRs & TODO digest"), which rebuilds the pinned checklist issue in `x-ruiz/playground-ai-engineering` (label `daily-checklist`) every morning and pings the user's phone. During the day the user ticks what they finished. This skill closes those items out.

All logic lives in `scripts/daily_checklist.py` (stdlib + `gh`, REST only). In the commands below, `S` is that script's path inside this skill directory. `<key>` is your bot key from the `github-bot-identity` skill (`claude` for Claude Code, `agy` for Antigravity).

## Workflow

1. **Plan (read-only, run in parallel):**
   ```bash
   python3 "$S" close                 # dry run: what would be closed
   python3 "$S" local                 # local repo loose ends (~/Documents/repositories/x-ruiz)
   ```
2. **Confirm before writing.** Show the user one compact list:
   - **TODOs to check off** (`todos_closed`): item text + source link.
   - **PRs handled** (`prs_handled`): title + current state (open/merged/closed).
   - **Couldn't match** (`todos_missing`): already checked or edited at the source; nothing to do.
   - **Still open:** counts only (`still_open_todos`, `still_open_prs`). They carry over automatically tomorrow.

   Ask once: "Close these out?" If nothing is ticked, skip straight to step 4.
3. **Apply** (only after a yes), writing as your bot:
   ```bash
   python3 "$S" --gh-write "gh-bot <key>" close --apply
   ```
   This flips exactly the matching `- [ ]` lines to `- [x]` in each source PR/issue body. It never merges, closes, or comments on PRs.
4. **Local loose ends.** From the `local` output, surface only repos with `days_since_last_commit` ≤ 2 (today's work) as bullets: uncommitted files, unpushed commits, local-only branches, stashes. Collapse everything older into one line, e.g. `+6 older repos with long-standing uncommitted changes`. Mention `skipped` repos briefly (likely offloaded to iCloud). **Never** commit, push, stash, drop, or delete anything here: report only, and offer to help if something looks unintentional (e.g. unpushed work on a feature branch).
5. **Post the day summary** as a comment on the checklist issue (as your bot):
   ```bash
   gh-bot <key> issue comment <checklist-number> -R x-ruiz/playground-ai-engineering --body-file <summary.md>
   ```
   Contents (short): date, ✅ TODOs closed, ✅ PRs handled, ⏭ carried over (counts), 🧹 local loose ends from today's repos.
6. **Chat reply:** 3–5 lines max: closed counts, the one or two loose ends worth acting on, and the issue link. No full report in chat.

## Rules

- The checklist is the source of truth for intent: only close what the user ticked, plus what they explicitly confirm in step 2.
- If `gh-bot` fails, follow `github-bot-identity`: don't silently fall back to the user's identity for writes. Ask first.
- Don't edit the checklist body yourself; the morning routine rebuilds it (ticked TODOs disappear once they're `[x]` at the source, and unticked items carry over).
- If no checklist issue exists, tell the user the morning routine hasn't run yet; `python3 "$S" --gh-write "gh-bot <key>" sync` creates/rebuilds it on demand.
