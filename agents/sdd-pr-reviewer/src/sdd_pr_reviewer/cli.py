"""CLI entrypoint (`sdd-pr-review`) for advisory GitHub PR reviews and local dry runs."""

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
from sdd_pr_reviewer.onboard import (
    OnboardError,
    OnboardOptions,
    OnboardResult,
    format_plan,
    run_onboarding,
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
        description="Single-shot Staff SDD PR Reviewer CLI submitting advisory GitHub PR reviews.",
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
        help="Print the review body, event, and inline comments without submitting to GitHub.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore prior review state: review the full PR diff even if this commit was already reviewed.",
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


def build_onboard_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdd-pr-review onboard",
        description="Plan (default) or apply SDD reviewer onboarding for one repository (Spec 02).",
    )
    parser.add_argument("--repo", required=True, help="Target repository slug 'owner/name'.")
    parser.add_argument("--apply", action="store_true", help="Execute the plan (default: plan only).")
    parser.add_argument("--bot", default=None, help="gh-bot key used to open the PR (default: operator).")
    parser.add_argument("--workflow-ref", default="main", help="Ref the caller pins the reviewer workflow to.")
    parser.add_argument("--spec-dir", default="specs", help="Spec directory to check and scaffold.")
    parser.add_argument("--skip-secrets", action="store_true", help="Skip the interim secrets step.")
    parser.add_argument("--rotate-secrets", action="store_true", help="Overwrite existing reviewer secrets.")
    return parser


def onboard_main(
    argv: Sequence[str],
    *,
    onboarding_runner: Callable[[OnboardOptions], OnboardResult] = run_onboarding,
) -> int:
    """`sdd-pr-review onboard`: returns 0 on plan/success, 2 on preflight or step failure."""
    try:
        args = build_onboard_parser().parse_args(list(argv))
    except SystemExit as exc:
        return 0 if exc.code == 0 else int(ExitCode.OPERATIONAL_ERROR)
    options = OnboardOptions(
        repo=args.repo,
        apply=bool(args.apply),
        bot=args.bot,
        workflow_ref=args.workflow_ref,
        spec_dir=args.spec_dir.strip("/") or "specs",
        skip_secrets=bool(args.skip_secrets),
        rotate_secrets=bool(args.rotate_secrets),
    )
    try:
        result = onboarding_runner(options)
    except OnboardError as exc:
        _emit_error("OnboardError", str(exc))
        if exc.completed or exc.remaining:
            print(f"completed: {', '.join(exc.completed) or 'none'}; remaining: {', '.join(exc.remaining)}", file=sys.stderr)
        return int(ExitCode.OPERATIONAL_ERROR)
    except OperationalError as exc:
        _emit_error(type(exc).__name__, str(exc))
        return int(ExitCode.OPERATIONAL_ERROR)
    print(format_plan(result))
    return int(ExitCode.PASS)


def _emit_error(error_type: str, message: str) -> None:
    payload = {"error": error_type, "message": redact_secrets(message)}
    print(json.dumps(payload), file=sys.stderr)


def main(
    argv: Sequence[str] | None = None,
    *,
    github_runner: Callable[[ReviewRequest], ReviewResult] = run_github_review,
) -> int:
    """Execute the CLI and return Spec 01 §4.3 ExitCode (`0` on any completed review, `2` on errors)."""
    raw_args = list(argv) if argv is not None else sys.argv[1:]
    if raw_args and raw_args[0] == "onboard":
        return onboard_main(raw_args[1:])
    parser = build_parser()
    try:
        args = parser.parse_args(raw_args)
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
            force=bool(args.force),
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
        print(result.review_body)
        if request.dry_run and not result.skipped:
            for comment in result.inline_comments:
                print(f"[inline] {comment.path}:{comment.line} {comment.body.splitlines()[0]}")
            print(f"[dry-run] exit_code={int(result.exit_code)} verdict={result.verdict.value}")

    return int(result.exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
