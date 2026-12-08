"""Core review orchestration: spec gate -> pre-checks -> single-shot eval -> advisory PR review."""

from __future__ import annotations

import os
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
from sdd_pr_reviewer.github_client import GitHubClient
from sdd_pr_reviewer.models import (
    DEFAULT_REVIEWER_LOGIN,
    ConfigurationError,
    CoverageGap,
    Finding,
    PullRequestContext,
    ReviewEvent,
    ReviewRequest,
    ReviewResult,
    Severity,
    SpecDiscoveryResult,
    TokenUsage,
    Verdict,
    normalize_rationale,
)
from sdd_pr_reviewer.prechecks import run_deterministic_prechecks
from sdd_pr_reviewer.review import (
    ReviewAttempt,
    build_review_attempts,
    diff_files,
    finding_path,
    restrict_diff_to_files,
    sort_findings,
)

SubmitReviewFn = Callable[[list[ReviewAttempt]], tuple[int, ReviewEvent]]


def decide_verdict(findings: Sequence[Finding]) -> Verdict:
    """Advisory verdict (REQ-07): any `Critical`/`High` requests changes; otherwise approve."""
    blocking = {Severity.CRITICAL, Severity.HIGH}
    return Verdict.REQUEST_CHANGES if any(f.severity in blocking for f in findings) else Verdict.APPROVE


def _finalize_review(
    result: ReviewResult,
    *,
    pr_diff: str,
    dry_run: bool,
    submit_fn: SubmitReviewFn | None,
) -> ReviewResult:
    attempts = build_review_attempts(result, pr_diff=pr_diff)
    preferred = attempts[0]
    review_id: int | None = None
    event: ReviewEvent | None = None
    if not dry_run and submit_fn is not None:
        review_id, event = submit_fn(attempts)
    return result.model_copy(
        update={
            "review_body": preferred.body,
            "inline_comments": list(preferred.comments),
            "review_id": review_id,
            "review_event": event,
        }
    )


def review_pull_request_context(
    request: ReviewRequest,
    *,
    pr_context: PullRequestContext,
    spec_discovery: SpecDiscoveryResult,
    evaluator: SingleShotEvaluatorProtocol | None = None,
    submit_fn: SubmitReviewFn | None = None,
    incremental_base_sha: str | None = None,
    delta_diff: str | None = None,
    prior_findings: Sequence[Finding] = (),
) -> ReviewResult:
    """Execute the deterministic + single-shot SDD PR review pipeline (REQ-01..REQ-08, REQ-11).

    When `delta_diff` is given, only that diff is evaluated and `prior_findings` in files the delta
    does not touch are carried forward unchanged.
    """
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
        result = ReviewResult(
            verdict=decide_verdict([missing_finding]),
            reviewed_sha=pr_context.head_sha,
            checked_spec_paths=list(spec_discovery.checked_paths),
            findings=[missing_finding],
            token_usage=TokenUsage(llm_calls=0),
        )
        return _finalize_review(
            result, pr_diff=pr_context.diff, dry_run=request.dry_run, submit_fn=submit_fn
        )

    incremental = delta_diff is not None
    review_diff = delta_diff if incremental else pr_context.diff

    # 2. Diff filtering, token budgeting & composable profile loading (REQ-03, REQ-05)
    filtered_diff = filter_and_budget_diff(
        review_diff or "",
        max_diff_chars=request.max_diff_chars,
        extra_changed_files=() if incremental else pr_context.changed_files,
    )
    profiles_applied = resolve_profiles(request.profiles, filtered_diff.changed_files)
    rubrics = load_profile_rubrics(profiles_applied)

    # 3. Deterministic zero-token pre-checks over the whole PR (REQ-04)
    precheck_findings = run_deterministic_prechecks(
        changed_files=pr_context.changed_files or filtered_diff.changed_files,
        raw_diff=pr_context.diff,
        modified_spec_contents=pr_context.modified_spec_contents,
        readme_content=pr_context.readme_content,
    )

    # 4. Carry forward earlier findings in untouched files (REQ-11)
    touched = diff_files(review_diff or "") if incremental else set()
    carried = [f for f in prior_findings if finding_path(f) not in touched] if incremental else []
    prior_touched = [f for f in prior_findings if finding_path(f) in touched] if incremental else []

    # 5. Single-shot Gemini evaluation (REQ-06); skipped when the delta has nothing reviewable
    llm_findings: list[Finding] = []
    rationale = ""
    coverage_gaps: list[CoverageGap] = []
    token_usage = TokenUsage(llm_calls=0)
    if filtered_diff.diff_text.strip():
        active_evaluator = evaluator if evaluator is not None else GeminiSingleShotEvaluator()
        eval_payload, token_usage = active_evaluator.evaluate(
            specs=spec_discovery.spec_files,
            filtered_diff=filtered_diff,
            rubrics=rubrics,
            precheck_findings=precheck_findings,
            model=request.model,
            prior_findings=prior_touched,
            incremental=incremental,
        )
        llm_findings = list(eval_payload.findings)
        coverage_gaps = list(eval_payload.coverage_gaps)
        rationale = normalize_rationale(eval_payload.rationale)
    else:
        carried = [*carried, *prior_touched]

    all_findings = sort_findings([*precheck_findings, *llm_findings, *carried])

    result = ReviewResult(
        verdict=decide_verdict(all_findings),
        reviewed_sha=pr_context.head_sha,
        incremental_base_sha=incremental_base_sha if incremental else None,
        checked_spec_paths=list(spec_discovery.checked_paths),
        discovered_specs=[doc.path for doc in spec_discovery.spec_files],
        profiles_applied=profiles_applied,
        coverage_gaps=coverage_gaps,
        findings=all_findings,
        llm_findings=llm_findings,
        rationale=rationale,
        carried_forward=carried,
        diff_truncated=filtered_diff.truncated,
        excluded_files=list(filtered_diff.excluded_files),
        token_usage=token_usage,
    )

    # 6. One PR review per head commit, inline where anchorable (REQ-08)
    return _finalize_review(result, pr_diff=pr_context.diff, dry_run=request.dry_run, submit_fn=submit_fn)


def run_github_review(
    request: ReviewRequest,
    *,
    github_client: GitHubClient | None = None,
    evaluator: SingleShotEvaluatorProtocol | None = None,
    reviewer_login: str | None = None,
) -> ReviewResult:
    """Run an end-to-end SDD review against a live GitHub pull request."""
    if not request.repo or request.pr_number is None:
        raise ConfigurationError("Both --repo and --pr are required for GitHub PR review mode.")
    repo, pr_number = request.repo, request.pr_number
    login = reviewer_login or os.environ.get("SDD_REVIEWER_LOGIN", "").strip() or DEFAULT_REVIEWER_LOGIN

    owns_client = github_client is None
    client = github_client if github_client is not None else GitHubClient()
    try:
        pr_context = client.fetch_pull_request(repo, pr_number)
        ref = pr_context.head_sha

        # Per-commit skip and incremental delta (REQ-08, REQ-11)
        prior = None if request.force else client.find_prior_review_state(
            repo, pr_number, reviewer_login=login
        )
        if prior is not None and prior.sha == ref:
            return ReviewResult(
                verdict=prior.verdict,
                reviewed_sha=ref,
                skipped=True,
                review_body=f"Skipped: `{ref[:7]}` was already reviewed by `{login}`.\n",
            )
        delta_diff: str | None = None
        if prior is not None:
            compare = client.fetch_compare_diff(repo, prior.sha, ref)
            if compare is not None:
                delta_diff = restrict_diff_to_files(compare, pr_context.changed_files)

        spec_discovery = discover_specs_remote(
            list_dir_entries=lambda path: client.list_directory_entries(repo, path, ref=ref),
            read_file=lambda path: client.read_file_text(repo, path, ref=ref),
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
                    readme_content = client.read_file_text(repo, changed, ref=ref)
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
            submit_fn=lambda attempts: client.submit_review(
                repo, pr_number, commit_sha=ref, attempts=attempts
            ),
            incremental_base_sha=prior.sha if delta_diff is not None and prior is not None else None,
            delta_diff=delta_diff,
            prior_findings=prior.llm_findings if delta_diff is not None and prior is not None else (),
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
        submit_fn=None,
    )
