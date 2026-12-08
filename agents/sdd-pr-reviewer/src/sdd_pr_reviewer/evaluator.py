"""Single-shot Gemini Developer API evaluator returning structured JSON findings (REQ-06)."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

from google import genai
from google.genai import types
from pydantic import ValidationError

from sdd_pr_reviewer.models import (
    DEFAULT_MODEL,
    ConfigurationError,
    EvaluatorError,
    EvaluatorPayload,
    FilteredDiff,
    Finding,
    SpecDocument,
    TokenUsage,
    redact_secrets,
)

_SYSTEM_INSTRUCTION = (
    "You are a strict Staff Software & Platform Engineer performing a Spec-Driven Development (SDD) "
    "pull request review. Compare the PR diff against the governing SDD specification(s) and active "
    "rubric profiles. Report EXCEPTIONS ONLY—never pad output with praise or passing items. "
    "Every finding must cite an exact file location, spec_ref (REQ-*, TC-*, §N, or Invariant), "
    "concise issue description, and expected contract behavior. Also return a `rationale`: at most "
    "4 plain sentences naming the specs and REQ-*/TC-* IDs you compared against the diff and why the "
    "verdict follows; this never relaxes the exceptions-only rule for findings. Return valid JSON "
    "matching the provided schema."
)


class SingleShotEvaluatorProtocol(Protocol):
    """Protocol implemented by GeminiSingleShotEvaluator and deterministic test fakes."""

    def evaluate(
        self,
        *,
        specs: Sequence[SpecDocument],
        filtered_diff: FilteredDiff,
        rubrics: Mapping[str, str],
        precheck_findings: Sequence[Finding],
        model: str = DEFAULT_MODEL,
        prior_findings: Sequence[Finding] = (),
        incremental: bool = False,
    ) -> tuple[EvaluatorPayload, TokenUsage]: ...


def build_review_prompt(
    *,
    specs: Sequence[SpecDocument],
    filtered_diff: FilteredDiff,
    rubrics: Mapping[str, str],
    precheck_findings: Sequence[Finding],
    prior_findings: Sequence[Finding] = (),
    incremental: bool = False,
) -> str:
    """Assemble the single-shot prompt from specs, active rubrics, pre-checks, and filtered diff."""
    sections: list[str] = ["## Active Review Rubrics"]
    for name, text in rubrics.items():
        sections.append(f"### Rubric: {name}\n{text.strip()}")

    sections.append("## Governing SDD Specifications")
    for spec in specs:
        sections.append(f"### Spec: {spec.path}\n{spec.content.strip()}")

    if precheck_findings:
        pre_lines = [
            f"- [{f.severity.value}] {f.location} ({f.spec_ref}): {f.issue}"
            for f in precheck_findings
        ]
        sections.append(
            "## Deterministic Pre-Checks Already Recorded (Do Not Duplicate)\n"
            + "\n".join(pre_lines)
        )

    if prior_findings:
        prior_lines = [
            f"- [{f.severity.value}] {f.location} ({f.spec_ref}): {f.issue}" for f in prior_findings
        ]
        sections.append(
            "## Findings From The Previous Review In Files Changed Below\n"
            "Re-report each one only if the changes below leave it unresolved.\n"
            + "\n".join(prior_lines)
        )

    diff_header = (
        "## Incremental Diff Since The Last Reviewed Commit (earlier changes were already reviewed)"
        if incremental
        else "## Pull Request Unified Diff"
    )
    if filtered_diff.truncated:
        diff_header += (
            f" (TRUNCATED from {filtered_diff.original_chars} to {filtered_diff.final_chars} chars)"
        )
    if filtered_diff.excluded_files:
        diff_header += f"\nExcluded lockfiles/binaries: {', '.join(filtered_diff.excluded_files)}"

    sections.append(f"{diff_header}\n```diff\n{filtered_diff.diff_text}\n```")
    return "\n\n".join(sections)


def _extract_token_usage(response: Any) -> TokenUsage:
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return TokenUsage(llm_calls=1)
    prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
    total_tokens = int(getattr(usage, "total_token_count", 0) or (prompt_tokens + output_tokens))
    return TokenUsage(
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        llm_calls=1,
    )


def _parse_evaluator_payload(response: Any) -> EvaluatorPayload:
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, EvaluatorPayload):
        return parsed
    if isinstance(parsed, dict):
        return EvaluatorPayload.model_validate(parsed)

    raw_text = getattr(response, "text", None)
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise EvaluatorError("Gemini returned an empty response body.")
    try:
        return EvaluatorPayload.model_validate_json(raw_text)
    except ValidationError as exc:
        raise EvaluatorError(
            f"Gemini returned malformed structured JSON payload: {exc.error_count()} validation error(s)."
        ) from exc


class GeminiSingleShotEvaluator:
    """Single-shot evaluator backed strictly by Gemini Developer API (`GEMINI_API_KEY`)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        client_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self._explicit_api_key = api_key
        self._client_factory = client_factory or (lambda key: genai.Client(api_key=key))

    def _resolve_api_key(self) -> str:
        key = self._explicit_api_key if self._explicit_api_key is not None else os.environ.get("GEMINI_API_KEY", "")
        key = key.strip()
        if not key:
            raise ConfigurationError(
                "GEMINI_API_KEY environment variable is missing. Set GEMINI_API_KEY to run LLM evaluation."
            )
        return key

    def evaluate(
        self,
        *,
        specs: Sequence[SpecDocument],
        filtered_diff: FilteredDiff,
        rubrics: Mapping[str, str],
        precheck_findings: Sequence[Finding],
        model: str = DEFAULT_MODEL,
        prior_findings: Sequence[Finding] = (),
        incremental: bool = False,
    ) -> tuple[EvaluatorPayload, TokenUsage]:
        """Issue exactly one stateless Gemini Developer API request for structured findings."""
        api_key = self._resolve_api_key()
        prompt = build_review_prompt(
            specs=specs,
            filtered_diff=filtered_diff,
            rubrics=rubrics,
            precheck_findings=precheck_findings,
            prior_findings=prior_findings,
            incremental=incremental,
        )

        try:
            client = self._client_factory(api_key)
            config = types.GenerateContentConfig(
                system_instruction=_SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=EvaluatorPayload,
                temperature=0.0,
            )
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config,
            )
        except EvaluatorError:
            raise
        except Exception as exc:
            safe_msg = redact_secrets(str(exc), extra_secrets=(api_key,))
            raise EvaluatorError(f"Gemini Developer API evaluation failed: {safe_msg}") from exc

        try:
            payload = _parse_evaluator_payload(response)
        except EvaluatorError:
            raise
        except Exception as exc:
            safe_msg = redact_secrets(str(exc), extra_secrets=(api_key,))
            raise EvaluatorError(f"Failed to parse Gemini evaluation payload: {safe_msg}") from exc

        return payload, _extract_token_usage(response)
