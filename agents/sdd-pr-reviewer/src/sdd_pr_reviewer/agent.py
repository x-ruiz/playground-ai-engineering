"""Thin Google ADK agent wrapper exposing the shared SDD PR review engine (REQ-10)."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from google.adk.agents import LlmAgent

from sdd_pr_reviewer.engine import run_github_review
from sdd_pr_reviewer.models import (
    DEFAULT_MAX_DIFF_CHARS,
    DEFAULT_MODEL,
    DEFAULT_SPEC_DIRS,
    ReviewRequest,
    ReviewResult,
)

_AGENT_INSTRUCTION = """You are an interactive Staff Software & Platform Engineer SDD PR Reviewer.

When the user asks to review a GitHub pull request or inspect SDD compliance:
1. Call `review_pull_request` with the target `repo` (`owner/name`) and `pr_number` (defaulting `dry_run=True` unless the user explicitly asks to submit the PR review on GitHub).
2. Summarize the advisory verdict, inline comments, checked spec paths, active stack profiles, token usage, and any `Critical`/`High`/`Minor`/`Nit` findings or `TC-*` coverage gaps returned by the core engine.
3. Answer follow-up questions about how to resolve findings or satisfy missing spec invariants without fabricating code or downplaying `Critical` findings.
"""


def build_agent(
    *,
    model: str | None = None,
    review_runner: Callable[[ReviewRequest], ReviewResult] = run_github_review,
) -> LlmAgent:
    """Create a thin Google ADK LlmAgent delegating PR review execution to the shared core engine."""

    def review_pull_request(
        repo: str,
        pr_number: int,
        spec_dirs: list[str] | None = None,
        profiles: str = "auto",
        model_id: str = DEFAULT_MODEL,
        max_diff_chars: int = DEFAULT_MAX_DIFF_CHARS,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        """Run the shared SDD PR review engine against a GitHub pull request.

        Args:
            repo: Repository slug in 'owner/name' format.
            pr_number: Positive GitHub pull request number.
            spec_dirs: Optional list of repo-relative spec directories (defaults to ['specs']).
            profiles: 'auto' or comma-separated stack profiles ('terraform-terragrunt', 'java', 'python').
            model_id: Gemini Developer API model ID for the single-shot evaluator.
            max_diff_chars: Maximum filtered diff character budget sent to Gemini.
            dry_run: When True, returns the rendered review without submitting it to GitHub.
        """
        resolved_dirs = tuple(spec_dirs) if spec_dirs else DEFAULT_SPEC_DIRS
        request = ReviewRequest(
            repo=repo,
            pr_number=pr_number,
            spec_dirs=resolved_dirs,
            profiles=profiles,
            model=model_id,
            max_diff_chars=max_diff_chars,
            dry_run=dry_run,
        )
        result = review_runner(request)
        return {
            **result.to_contract_json(),
            "exit_code": int(result.exit_code),
            "discovered_specs": list(result.discovered_specs),
            "reviewed_sha": result.reviewed_sha,
            "incremental_base_sha": result.incremental_base_sha,
            "skipped": result.skipped,
            "diff_truncated": result.diff_truncated,
            "token_usage": result.token_usage.model_dump(mode="json"),
            "review_id": result.review_id,
            "review_event": result.review_event.value if result.review_event else None,
            "inline_comments": [c.model_dump(mode="json") for c in result.inline_comments],
            "review_body": result.review_body,
        }

    resolved_model = model or os.environ.get("SDD_REVIEW_MODEL", DEFAULT_MODEL)
    return LlmAgent(
        name="sdd_pr_reviewer",
        model=resolved_model,
        description=(
            "Interactive Staff SDD PR Reviewer wrapping the shared single-shot "
            "Gemini Developer API review engine."
        ),
        instruction=_AGENT_INSTRUCTION,
        tools=[review_pull_request],
    )


root_agent = build_agent()
