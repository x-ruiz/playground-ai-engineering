#!/usr/bin/env bash
# Sync SDD PR Reviewer secrets into personal-account repositories (no GitHub org required).
#
# Secrets written to each repo:
#   GEMINI_API_KEY                 prompted (hidden) unless already exported
#   SDD_REVIEWER_APP_ID            from ~/.config/gh-bot/<bot>/app.json
#   SDD_REVIEWER_APP_PRIVATE_KEY   from ~/.config/gh-bot/<bot>/private-key.pem
#
# Usage:
#   sync_secrets.sh [--dry-run] [--bot sdd-reviewer] [--owner x-ruiz] [--with-specs] [owner/repo ...]
#
# With no repos listed, targets every non-archived, non-fork repo owned by --owner.
# --with-specs keeps only repos that have a top-level `specs/` directory.
# Values are piped to `gh secret set` via stdin and never echoed.
set -euo pipefail

DRY_RUN=0
BOT="sdd-reviewer"
OWNER="x-ruiz"
WITH_SPECS=0
REPOS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --bot) BOT="$2"; shift ;;
    --owner) OWNER="$2"; shift ;;
    --with-specs) WITH_SPECS=1 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    -*) echo "unknown flag: $1" >&2; exit 2 ;;
    *) REPOS+=("$1") ;;
  esac
  shift
done

CONFIG_DIR="${GH_BOT_CONFIG:-$HOME/.config/gh-bot}/$BOT"
APP_JSON="$CONFIG_DIR/app.json"
PEM="$CONFIG_DIR/private-key.pem"
if [[ ! -f "$APP_JSON" || ! -f "$PEM" ]]; then
  echo "Reviewer App '$BOT' is not configured at $CONFIG_DIR." >&2
  echo "Create it: python3 skills/github-bot-identity/scripts/create_app.py --bot $BOT --name x-ruiz-sdd-reviewer --preset sdd-reviewer" >&2
  exit 2
fi
APP_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["app_id"])' "$APP_JSON")"

if [[ ${#REPOS[@]} -eq 0 ]]; then
  while IFS= read -r repo; do REPOS+=("$repo"); done < <(
    gh repo list "$OWNER" --no-archived --source --limit 500 --json nameWithOwner --jq '.[].nameWithOwner'
  )
fi

if [[ $WITH_SPECS -eq 1 ]]; then
  FILTERED=()
  for repo in "${REPOS[@]}"; do
    if gh api "repos/$repo/contents/specs" --silent 2>/dev/null; then FILTERED+=("$repo"); fi
  done
  REPOS=("${FILTERED[@]+"${FILTERED[@]}"}")
fi

if [[ ${#REPOS[@]} -eq 0 ]]; then
  echo "No repositories matched." >&2
  exit 0
fi

echo "Target repositories (${#REPOS[@]}):"
printf '  %s\n' "${REPOS[@]}"
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[dry-run] would set GEMINI_API_KEY, SDD_REVIEWER_APP_ID ($APP_ID), SDD_REVIEWER_APP_PRIVATE_KEY"
  exit 0
fi

if [[ -z "${GEMINI_API_KEY:-}" ]]; then
  read -rsp "GEMINI_API_KEY (input hidden): " GEMINI_API_KEY
  echo
fi
[[ -n "$GEMINI_API_KEY" ]] || { echo "GEMINI_API_KEY is empty." >&2; exit 2; }

failures=0
for repo in "${REPOS[@]}"; do
  if printf %s "$GEMINI_API_KEY" | gh secret set GEMINI_API_KEY --repo "$repo" \
    && printf %s "$APP_ID" | gh secret set SDD_REVIEWER_APP_ID --repo "$repo" \
    && gh secret set SDD_REVIEWER_APP_PRIVATE_KEY --repo "$repo" < "$PEM"; then
    echo "synced  $repo"
  else
    echo "FAILED  $repo" >&2
    failures=$((failures + 1))
  fi
done
unset GEMINI_API_KEY
[[ $failures -eq 0 ]] || { echo "$failures repo(s) failed." >&2; exit 1; }
