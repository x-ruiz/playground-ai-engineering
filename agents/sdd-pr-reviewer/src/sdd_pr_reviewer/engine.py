"""Core review orchestration: spec gate -> pre-checks -> single-shot eval -> severity gate."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from sdd_pr_reviewer.discovery import (
    discover_specs_local,
    discover_specs_remote,
    filter_and_budget_diff,
    is_spec_filename,
    load_profile_rubrics,
    resolve_profiles,
)
from sdd_pr_reviewer.evaluator import GeminiSingleShotEvaluator, SingleShotEvaluatorProtocol
from sdd_pr_reviewer.github_client import GitHubClient, format_sticky_comment
from sdd_pr_reviewer.models import (
    OVERRIDE_HIGH_LABEL,
    ConfigurationError,
    ExitCode,
    Finding,
    PullRequestContext,
    ReviewRequest,
    ReviewResult,
    Severity,
    SpecDiscoveryResult,
    TokenUsage,
    Verdict,
)
from sdd_pr_reviewer.prechecks import run_deterministic_prechecks

_SEVERITY_SORT_KEY = {
    Severity.CRITICAL: 0,
    Severity.HIGH: 1,
    Severity.MINOR: 2,
    Severity.NIT: 3,
}


def evaluate_severity_gate(
    findings: Sequence[Finding],
    labels: Sequence[str],
) -> tuple[Verdict, ExitCode, bool, bool, bool]:
    """Apply Spec 01 §4.3 & §5 merge gate rules (`Critical` unbypassable, `High` overrideable).

    Returns:
        `(verdict, exit_code, override_high_active, override_high_applied, critical_blocked_override)`
    """
    override_high_active = any(
        label.strip().lower() == OVERRIDE_HIGH_LABEL for label in labels
    )
    has_critical = any(f.severity == Severity.CRITICAL for f in findings)
    has_high = any(f.severity == Severity.HIGH for f in findings)

    if has_critical:
        return (
            Verdict.REQUEST_CHANGES,
            ExitCode.BLOCKED,
            override_high_active,
            False,
            override_high_active,
        )

    if has_high:
        if override_high_active:
            return Verdict.APPROVE, ExitCode.PASS, True, True, False
        return Verdict.REQUEST_CHANGES, ExitCode.BLOCKED, False, False, False

    return Verdict.APPROVE, ExitCode.PASS, override_high_active, False, False


def _finalize_comment(
    result: ReviewResult,
    *,
    dry_run: bool,
    post_comment_fn: Callable[[str], tuple[int, str]] | None,
) -> ReviewResult:
    sticky_comment = format_sticky_comment(result)
    comment_id: int | None = None
    comment_action: str | None = "dry_run" if dry_run else None

    if not dry_run and post_comment_fn is not None:
        comment_id, comment_action = post_comment_fn(sticky_comment)

    return result.model_copy(
        update={
            "sticky_comment": sticky_comment,
            "comment_id": comment_id,
            "comment_action": comment_action,
        }
    )


def review_pull_request_context(
    request: ReviewRequest,
    *,
    pr_context: PullRequestContext,
    spec_discovery: SpecDiscoveryResult,
    evaluator: SingleShotEvaluatorProtocol | None = None,
    post_comment_fn: Callable[[str], tuple[int, str]] | None = None,
) -> ReviewResult:
    """Execute the deterministic + single-shot SDD PR review pipeline (REQ-01..REQ-08)."""
    # 1. Zero-token missing-spec blocker (REQ-02, Invariant #1)
    if not spec_discovery.has_specs:
        checked_display = ", ".join(spec_discovery.checked_paths) or ", ".join(request.spec_dirs)
        missing_finding = Finding(
            severity=Severity.CRITICAL,
            location=checked_display,
            spec_ref="REQ-02",
            issue=(
                f"No SDD specification files matching `NN_*.md` were found in checked path(s): "
                f"{checked_display}."
            ),
            expected=(
                "Add an approved numbered specification (e.g. `specs/01_<feature>.md`) before "
                "re-running SDD review."
            ),
        )
        verdict, exit_code, override_active, override_applied, critical_blocked = (
            evaluate_severity_gate([missing_finding], pr_context.labels)
        )
        result = ReviewResult(
            verdict=verdict,
            exit_code=exit_code,
            checked_spec_paths=list(spec_discovery.checked_paths),
            discovered_specs=[],
            profiles_applied=[],
            coverage_gaps=[],
            findings=[missing_finding],
            override_high_active=override_active,
            override_high_applied=override_applied,
            critical_blocked_override=critical_blocked,
            token_usage=TokenUsage(llm_calls=0),
        )
        return _finalize_comment(result, dry_run=request.dry_run, post_comment_fn=post_comment_fn)

    # 2. Diff filtering, token budgeting & composable profile loading (REQ-03, REQ-05)
    filtered_diff = filter_and_budget_diff(
        pr_context.diff,
        max_diff_chars=request.max_diff_chars,
        extra_changed_files=pr_context.changed_files,
    )
    profiles_applied = resolve_profiles(request.profiles, filtered_diff.changed_files)
    rubrics = load_profile_rubrics(profiles_applied)

    # 3. Deterministic zero-token pre-checks (REQ-04)
    precheck_findings = run_deterministic_prechecks(
        changed_files=filtered_diff.changed_files,
        raw_diff=pr_context.diff,
        modified_spec_contents=pr_context.modified_spec_contents,
        readme_content=pr_context.readme_content,
    )

    # 4. Single-shot Gemini evaluation (REQ-06)
    active_evaluator = evaluator if evaluator is not None else GeminiSingleShotEvaluator()
    eval_payload, token_usage = active_evaluator.evaluate(
        specs=spec_discovery.spec_files,
        filtered_diff=filtered_diff,
        rubrics=rubrics,
        precheck_findings=precheck_findings,
        model=request.model,
    )

    all_findings = sorted(
        [*precheck_findings, *eval_payload.findings],
        key=lambda f: (_SEVERITY_SORT_KEY.get(f.severity, 99), f.location, f.spec_ref),
    )

    # 5. Severity & override-high merge gate (REQ-07)
    verdict, exit_code, override_active, override_applied, critical_blocked = (
        evaluate_severity_gate(all_findings, pr_context.labels)
    )

    result = ReviewResult(
        verdict=verdict,
        exit_code=exit_code,
        checked_spec_paths=list(spec_discovery.checked_paths),
        discovered_specs=[doc.path for doc in spec_discovery.spec_files],
        profiles_applied=profiles_applied,
        coverage_gaps=list(eval_payload.coverage_gaps),
        findings=all_findings,
        override_high_active=override_active,
        override_high_applied=override_applied,
        critical_blocked_override=critical_blocked,
        diff_truncated=filtered_diff.truncated,
        excluded_files=list(filtered_diff.excluded_files),
        token_usage=token_usage,
    )

    # 6. Idempotent sticky comment render / upsert (REQ-08)
    return _finalize_comment(result, dry_run=request.dry_run, post_comment_fn=post_comment_fn)


def run_github_review(
    request: ReviewRequest,
    *,
    github_client: GitHubClient | None = None,
    evaluator: SingleShotEvaluatorProtocol | None = None,
) -> ReviewResult:
    """Run an end-to-end SDD review against a live GitHub pull request."""
    if not request.repo or request.pr_number is None:
        raise ConfigurationError("Both --repo and --pr are required for GitHub PR review mode.")

    owns_client = github_client is None
    client = github_client if github_client is not None else GitHubClient()
    try:
        pr_context = client.fetch_pull_request(request.repo, request.pr_number)
        ref = pr_context.head_sha

        spec_discovery = discover_specs_remote(
            list_dir_entries=lambda path: client.list_directory_entries(request.repo or "", path, ref=ref),
            read_file=lambda path: client.read_file_text(request.repo or "", path, ref=ref),
            spec_dirs=request.spec_dirs,
        )

        # Populate modified spec contents and README content for deterministic pre-checks if present.
        discovered_map = {doc.path: doc.content for doc in spec_discovery.spec_files}
        modified_spec_contents: dict[str, str] = {}
        readme_content: str | None = None
        for changed in pr_context.changed_files:
            p = Path(changed)
            if "specs" in p.parts and is_spec_filename(p.name):
                if changed in discovered_map:
                    modified_spec_contents[changed] = discovered_map[changed]
            elif p.name.lower() == "readme.md" and readme_content is None:
                try:
                    readme_content = client.read_file_text(request.repo, changed, ref=ref)
                except Exception:
                    readme_content = None

        enriched_context = pr_context.model_copy(
            update={
                "modified_spec_contents": modified_spec_contents,
                "readme_content": readme_content,
            }
        )

        return review_pull_request_context(
            request,
            pr_context=enriched_context,
            spec_discovery=spec_discovery,
            evaluator=evaluator,
            post_comment_fn=lambda body: client.upsert_sticky_comment(
                request.repo or "", request.pr_number or 0, body
            ),
        )
    finally:
        if owns_client:
            client.close()


def run_local_review(
    request: ReviewRequest,
    *,
    repo_root: Path,
    diff: str,
    labels: Sequence[str] = (),
    changed_files: Sequence[str] = (),
    evaluator: SingleShotEvaluatorProtocol | None = None,
) -> ReviewResult:
    """Run an SDD review locally against a workspace directory and unified diff."""
    spec_discovery = discover_specs_local(repo_root, spec_dirs=request.spec_dirs)
    discovered_map = {doc.path: doc.content for doc in spec_discovery.spec_files}

    filtered_preview = filter_and_budget_diff(
        diff,
        max_diff_chars=request.max_diff_chars,
        extra_changed_files=changed_files,
    )
    modified_spec_contents: dict[str, str] = {}
    readme_content: str | None = None
    for path in filtered_preview.changed_files:
        p = Path(path)
        if "specs" in p.parts and is_spec_filename(p.name) and path in discovered_map:
            modified_spec_contents[path] = discovered_map[path]
        elif p.name.lower() == "readme.md" and readme_content is None:
            candidate = repo_root / path
            if candidate.is_file():
                readme_content = candidate.read_text(encoding="utf-8")

    pr_context = PullRequestContext(
        repo=request.repo or "local/workspace",
        pr_number=request.pr_number or 1,
        labels=list(labels),
        diff=diff,
        changed_files=list(filtered_preview.changed_files),
        modified_spec_contents=modified_spec_contents,
        readme_content=readme_content,
    )
    return review_pull_request_context(
        request,
        pr_context=pr_context,
        spec_discovery=spec_discovery,
        evaluator=evaluator,
        post_comment_fn=None,
    )
