"""CLI entrypoint (`sdd-pr-review`) for GitHub Actions CI gating and local dry runs."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import ValidationError

from sdd_pr_reviewer.engine import run_github_review, run_local_review
from sdd_pr_reviewer.models import (
    DEFAULT_MAX_DIFF_CHARS,
    DEFAULT_MODEL,
    DEFAULT_SPEC_DIRS,
    ConfigurationError,
    ExitCode,
    OperationalError,
    ReviewRequest,
    ReviewResult,
    redact_secrets,
)


def _parse_spec_dirs(raw_values: Sequence[str] | None) -> tuple[str, ...]:
    if not raw_values:
        return DEFAULT_SPEC_DIRS
    parsed: list[str] = []
    for raw in raw_values:
        for item in raw.split(","):
            cleaned = item.strip().strip("/")
            if cleaned and cleaned not in parsed:
                parsed.append(cleaned)
    return tuple(parsed) if parsed else DEFAULT_SPEC_DIRS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdd-pr-review",
        description="Single-shot Staff SDD PR Reviewer CLI & GitHub Actions merge gate.",
    )
    parser.add_argument(
        "--repo",
        type=str,
        default=None,
        help="GitHub repository slug in 'owner/name' format (required in GitHub mode).",
    )
    parser.add_argument(
        "--pr",
        type=int,
        default=None,
        help="Positive pull request number (required in GitHub mode).",
    )
    parser.add_argument(
        "--spec-dirs",
        nargs="+",
        default=None,
        help="Repo-relative spec directories checked via shallow listing (default: specs).",
    )
    parser.add_argument(
        "--profiles",
        type=str,
        default="auto",
        help="Rubric profiles: 'auto' or comma list of terraform-terragrunt,java,python.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=os.environ.get("SDD_REVIEW_MODEL", DEFAULT_MODEL),
        help=f"Gemini Developer API model ID (default: {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--max-diff-chars",
        type=int,
        default=DEFAULT_MAX_DIFF_CHARS,
        help=f"Hard upper bound on filtered diff chars sent to Gemini (default: {DEFAULT_MAX_DIFF_CHARS}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print sticky comment and exit decision without posting to GitHub.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="output_json",
        help="Emit the compact Spec 01 §4.5 JSON summary instead of Markdown.",
    )
    parser.add_argument(
        "--local-repo",
        type=Path,
        default=None,
        help="Optional local repository root for offline/local diff reviews.",
    )
    parser.add_argument(
        "--diff-file",
        type=Path,
        default=None,
        help="Unified diff file path paired with --local-repo.",
    )
    return parser


def _emit_error(error_type: str, message: str) -> None:
    payload = {"error": error_type, "message": redact_secrets(message)}
    print(json.dumps(payload), file=sys.stderr)


def main(
    argv: Sequence[str] | None = None,
    *,
    github_runner: Callable[[ReviewRequest], ReviewResult] = run_github_review,
) -> int:
    """Execute the CLI and return Spec 01 §4.3 ExitCode (`0`, `1`, or `2`)."""
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else int(ExitCode.OPERATIONAL_ERROR)
        return 0 if code == 0 else int(ExitCode.OPERATIONAL_ERROR)

    try:
        request = ReviewRequest(
            repo=args.repo,
            pr_number=args.pr,
            spec_dirs=_parse_spec_dirs(args.spec_dirs),
            profiles=args.profiles,
            model=args.model,
            max_diff_chars=args.max_diff_chars,
            dry_run=bool(args.dry_run),
        )

        if args.local_repo is not None:
            if args.diff_file is None or not args.diff_file.is_file():
                raise ConfigurationError("--diff-file must point to an existing file when using --local-repo.")
            diff_text = args.diff_file.read_text(encoding="utf-8")
            result = run_local_review(request, repo_root=args.local_repo, diff=diff_text)
        else:
            if not request.repo or request.pr_number is None:
                raise ConfigurationError("Both --repo and --pr are required unless --local-repo is used.")
            result = github_runner(request)

    except ValidationError as exc:
        _emit_error("ValidationError", str(exc))
        return int(ExitCode.OPERATIONAL_ERROR)
    except OperationalError as exc:
        _emit_error(type(exc).__name__, str(exc))
        return int(ExitCode.OPERATIONAL_ERROR)

    if args.output_json:
        print(json.dumps(result.to_contract_json(), indent=2))
    else:
        print(result.sticky_comment)
        if request.dry_run:
            print(f"[dry-run] exit_code={int(result.exit_code)} verdict={result.verdict.value}")

    return int(result.exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
