#!/usr/bin/env bash
# PR review watch + desktop notification helper for spec-driven-implementation.
#
#   pr_watch.sh listen <pr-url> [timeout]   exec `gh event listen` for review/state events (default 30m)
#   pr_watch.sh notify <pr-url> <ready|fixed|replied>   macOS alert + open PR (best-effort, always exits 0)
#
# Run `listen` first (as a background task), then `notify`, so no early review event is missed.
set -euo pipefail

cmd="${1:-}"
url="${2:-}"
[[ -n "$cmd" && -n "$url" ]] || { echo "usage: pr_watch.sh listen|notify <pr-url> [timeout|ready|fixed|replied]" >&2; exit 2; }

case "$cmd" in
  listen)
    exec gh event listen \
      --resource "$url" \
      --event com.github.pull_request.review.submitted.v1,com.github.pull_request.state.changed.v1 \
      --timeout "${3:-30m}"
    ;;
  notify)
    kind="${3:-ready}"
    case "$kind" in
      ready)   title="PR Ready for Review"; msg="Listening for review comments..." ;;
      fixed)   title="PR Fixes Pushed";     msg="Review feedback addressed — listening for next review" ;;
      replied) title="PR Replied — Input Needed"; msg="Replied on PR — waiting for your review" ;;
      *) echo "unknown notify kind: $kind" >&2; exit 2 ;;
    esac
    if [[ "$(uname -s)" == "Darwin" ]]; then
      sub="$(printf '%s' "$url" | sed -E 's#https?://github.com/([^/]+/[^/]+)/pull/([0-9]+).*#\1 \##\2#')"
      osascript -e 'on run argv' \
        -e 'display notification (item 1 of argv) with title (item 2 of argv) subtitle (item 3 of argv) sound name "Glass"' \
        -e 'end run' -- "$msg" "$title" "$sub" 2>/dev/null || true
      open "$url" 2>/dev/null || true
    fi
    ;;
  *) echo "unknown command: $cmd" >&2; exit 2 ;;
esac
