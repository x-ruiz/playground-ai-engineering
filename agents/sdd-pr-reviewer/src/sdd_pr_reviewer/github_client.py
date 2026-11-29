"""GitHub PR REST client and idempotent sticky comment renderer/upserter (REQ-08)."""

from __future__ import annotations

import base64
import os
from typing import Any

import httpx

from sdd_pr_reviewer.models import (
    OVERRIDE_HIGH_LABEL,
    STICKY_COMMENT_MARKER,
    ConfigurationError,
    ExitCode,
    GitHubApiError,
    PullRequestContext,
    ReviewResult,
    Severity,
    redact_secrets,
)

_DEFAULT_API_BASE = "https://api.github.com"
_SEVERITY_ORDER = {
    Severity.CRITICAL: 0,
    Severity.HIGH: 1,
    Severity.MINOR: 2,
    Severity.NIT: 3,
}


def format_sticky_comment(result: ReviewResult) -> str:
    """Render the single idempotent Markdown sticky PR comment (REQ-08)."""
    gate_status = "PASS (merge allowed)" if result.exit_code == ExitCode.PASS else "BLOCKED (merge gated)"
    lines: list[str] = [
        STICKY_COMMENT_MARKER,
        f"## SDD Staff PR Review — `{result.verdict.value}` ({gate_status})",
        "",
    ]

    if result.critical_blocked_override:
        lines.append(
            f"> **Gate Notice:** `{OVERRIDE_HIGH_LABEL}` label is present, but **`Critical` findings "
            "cannot be overridden** and continue to block merge."
        )
        lines.append("")
    elif result.override_high_applied:
        lines.append(
            f"> **Override Active:** `{OVERRIDE_HIGH_LABEL}` label is present on this PR; "
            "`High` findings are audited below and allowed to pass."
        )
        lines.append("")

    checked = ", ".join(f"`{p}`" for p in result.checked_spec_paths) or "_none_"
    discovered = (
        ", ".join(f"`{p}`" for p in result.discovered_specs)
        if result.discovered_specs
        else "_none (0 `NN_*.md` specs found)_"
    )
    profiles = ", ".join(f"`{p}`" for p in result.profiles_applied) or "_none (zero-token fast-fail)_"
    usage = result.token_usage
    token_summary = (
        f"`{usage.llm_calls}` LLM call(s) · "
        f"`{usage.prompt_tokens}` in / `{usage.output_tokens}` out / `{usage.total_tokens}` total tokens"
    )

    lines.extend(
        [
            "| Metadata | Value |",
            "| :--- | :--- |",
            f"| **Checked Spec Paths** | {checked} |",
            f"| **Discovered Specs** | {discovered} |",
            f"| **Profiles Applied** | {profiles} |",
            f"| **Token Usage** | {token_summary} |",
            "",
        ]
    )

    if result.diff_truncated or result.excluded_files:
        notices: list[str] = []
        if result.diff_truncated:
            notices.append("Diff exceeded `--max-diff-chars` and was deterministically truncated.")
        if result.excluded_files:
            excluded_str = ", ".join(f"`{f}`" for f in result.excluded_files[:10])
            suffix = f" (+{len(result.excluded_files) - 10} more)" if len(result.excluded_files) > 10 else ""
            notices.append(f"Excluded lockfiles/binaries: {excluded_str}{suffix}.")
        lines.append(f"> **Diff Budget Notice:** {' '.join(notices)}")
        lines.append("")

    sorted_findings = sorted(
        result.findings,
        key=lambda f: (_SEVERITY_ORDER.get(f.severity, 99), f.location, f.spec_ref),
    )
    if sorted_findings:
        lines.extend(
            [
                "### Findings",
                "",
                "| Severity | Location | Spec Ref | Issue | Expected |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for f in sorted_findings:
            issue = f.issue.replace("|", "\\|").replace("\n", " ")
            expected = f.expected.replace("|", "\\|").replace("\n", " ")
            location = f.location.replace("|", "\\|")
            spec_ref = f.spec_ref.replace("|", "\\|")
            lines.append(
                f"| **{f.severity.value}** | `{location}` | `{spec_ref}` | {issue} | {expected} |"
            )
        lines.append("")
    else:
        lines.extend(["### Findings", "", "No blocking or advisory findings detected.", ""])

    if result.coverage_gaps:
        lines.extend(
            [
                "### Spec Coverage Gaps",
                "",
                "| ID | Status | Reason |",
                "| :--- | :--- | :--- |",
            ]
        )
        for gap in result.coverage_gaps:
            reason = gap.reason.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| `{gap.id}` | `{gap.status.value}` | {reason} |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


class GitHubClient:
    """Thin GitHub REST v3 client for PR metadata, shallow contents, and sticky comments."""

    def __init__(
        self,
        *,
        token: str | None = None,
        api_base: str = _DEFAULT_API_BASE,
        http_client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        resolved_token = token if token is not None else os.environ.get("GITHUB_TOKEN", "")
        resolved_token = resolved_token.strip()
        if not resolved_token:
            raise ConfigurationError(
                "GITHUB_TOKEN environment variable is required for GitHub PR mode."
            )
        self._token = resolved_token
        self._api_base = api_base.rstrip("/")
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            base_url=self._api_base,
            timeout=timeout,
            headers=self._default_headers(),
        )

    def _default_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "sdd-pr-reviewer/0.1",
        }

    def __enter__(self) -> GitHubClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        allow_404: bool = False,
    ) -> httpx.Response:
        merged_headers = self._default_headers()
        if headers:
            merged_headers.update(headers)
        url = path if path.startswith("http") else f"{self._api_base}{path}"
        try:
            response = self._client.request(
                method,
                url,
                headers=merged_headers,
                params=params,
                json=json_body,
            )
        except httpx.HTTPError as exc:
            safe_msg = redact_secrets(str(exc), extra_secrets=(self._token,))
            raise GitHubApiError(f"GitHub API request failed ({method} {path}): {safe_msg}") from exc

        if allow_404 and response.status_code == 404:
            return response

        if response.status_code >= 400:
            body_preview = redact_secrets(response.text[:300], extra_secrets=(self._token,))
            raise GitHubApiError(
                f"GitHub API returned {response.status_code} for {method} {path}: {body_preview}"
            )
        return response

    def fetch_pull_request(self, repo: str, pr_number: int) -> PullRequestContext:
        """Fetch PR metadata, labels, changed filenames, and unified diff."""
        pr_resp = self._request("GET", f"/repos/{repo}/pulls/{pr_number}")
        pr_data = pr_resp.json()

        diff_resp = self._request(
            "GET",
            f"/repos/{repo}/pulls/{pr_number}",
            headers={"Accept": "application/vnd.github.v3.diff"},
        )

        changed_files: list[str] = []
        page = 1
        while True:
            files_resp = self._request(
                "GET",
                f"/repos/{repo}/pulls/{pr_number}/files",
                params={"per_page": 100, "page": page},
            )
            batch = files_resp.json()
            if not batch:
                break
            for item in batch:
                filename = item.get("filename")
                if isinstance(filename, str):
                    changed_files.append(filename)
            if len(batch) < 100:
                break
            page += 1

        labels = [
            lbl["name"]
            for lbl in pr_data.get("labels", [])
            if isinstance(lbl, dict) and isinstance(lbl.get("name"), str)
        ]

        return PullRequestContext(
            repo=repo,
            pr_number=pr_number,
            title=str(pr_data.get("title", "")),
            head_sha=str(pr_data.get("head", {}).get("sha", "")),
            base_ref=str(pr_data.get("base", {}).get("ref", "")),
            labels=labels,
            diff=diff_resp.text,
            changed_files=changed_files,
        )

    def list_directory_entries(self, repo: str, dir_path: str, *, ref: str) -> list[str]:
        """Shallowly list immediate file names inside `dir_path` at `ref` (no recursive repo scan)."""
        clean_dir = dir_path.strip("/")
        resp = self._request(
            "GET",
            f"/repos/{repo}/contents/{clean_dir}",
            params={"ref": ref} if ref else None,
            allow_404=True,
        )
        if resp.status_code == 404:
            return []
        payload = resp.json()
        if not isinstance(payload, list):
            return []
        return [
            item["name"]
            for item in payload
            if isinstance(item, dict)
            and item.get("type") == "file"
            and isinstance(item.get("name"), str)
        ]

    def read_file_text(self, repo: str, file_path: str, *, ref: str) -> str:
        """Read UTF-8 file text from a repository path at `ref`."""
        clean_path = file_path.strip("/")
        resp = self._request(
            "GET",
            f"/repos/{repo}/contents/{clean_path}",
            params={"ref": ref} if ref else None,
        )
        data = resp.json()
        if isinstance(data, dict) and data.get("encoding") == "base64" and isinstance(data.get("content"), str):
            raw_bytes = base64.b64decode(data["content"])
            return raw_bytes.decode("utf-8")
        raise GitHubApiError(f"Unexpected GitHub contents payload for '{clean_path}'.")

    def upsert_sticky_comment(self, repo: str, pr_number: int, body: str) -> tuple[int, str]:
        """Create or update the single sticky PR comment identified by STICKY_COMMENT_MARKER (REQ-08)."""
        existing_id: int | None = None
        page = 1
        while True:
            resp = self._request(
                "GET",
                f"/repos/{repo}/issues/{pr_number}/comments",
                params={"per_page": 100, "page": page},
            )
            comments = resp.json()
            if not comments:
                break
            for comment in comments:
                comment_body = comment.get("body", "")
                if isinstance(comment_body, str) and STICKY_COMMENT_MARKER in comment_body:
                    existing_id = int(comment["id"])
                    break
            if existing_id is not None or len(comments) < 100:
                break
            page += 1

        if existing_id is not None:
            patch_resp = self._request(
                "PATCH",
                f"/repos/{repo}/issues/comments/{existing_id}",
                json_body={"body": body},
            )
            updated_id = int(patch_resp.json().get("id", existing_id))
            return updated_id, "updated"

        create_resp = self._request(
            "POST",
            f"/repos/{repo}/issues/{pr_number}/comments",
            json_body={"body": body},
        )
        created_id = int(create_resp.json()["id"])
        return created_id, "created"
