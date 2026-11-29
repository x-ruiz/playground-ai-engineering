"""GitHub PR REST client: PR metadata, shallow contents, compare diffs, prior state, reviews (REQ-08)."""

from __future__ import annotations

import base64
import os
from typing import Any

import httpx

from sdd_pr_reviewer.models import (
    ConfigurationError,
    GitHubApiError,
    PriorReviewState,
    PullRequestContext,
    ReviewEvent,
    redact_secrets,
)
from sdd_pr_reviewer.review import ReviewAttempt, decode_state_marker

_DEFAULT_API_BASE = "https://api.github.com"
class GitHubClient:
    """Thin GitHub REST v3 client for PR metadata, shallow contents, and PR reviews."""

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
                f"GitHub API returned {response.status_code} for {method} {path}: {body_preview}",
                status_code=response.status_code,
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

    def find_prior_review_state(
        self, repo: str, pr_number: int, *, reviewer_login: str
    ) -> PriorReviewState | None:
        """Return state from the latest marker-bearing review authored by `reviewer_login` (REQ-08)."""
        latest: PriorReviewState | None = None
        page = 1
        while True:
            resp = self._request(
                "GET",
                f"/repos/{repo}/pulls/{pr_number}/reviews",
                params={"per_page": 100, "page": page},
            )
            batch = resp.json()
            if not batch:
                break
            for review in batch:
                author = (review.get("user") or {}).get("login", "")
                body = review.get("body") or ""
                if author != reviewer_login or not isinstance(body, str):
                    continue
                state = decode_state_marker(body)
                if state is not None:
                    latest = state
            if len(batch) < 100:
                break
            page += 1
        return latest

    def fetch_compare_diff(self, repo: str, base_sha: str, head_sha: str) -> str | None:
        """Return the `base...head` unified diff, or None when `base` is not an ancestor (REQ-11)."""
        path = f"/repos/{repo}/compare/{base_sha}...{head_sha}"
        meta = self._request("GET", path, params={"per_page": 1}, allow_404=True)
        if meta.status_code == 404 or meta.json().get("status") not in ("ahead", "identical"):
            return None
        return self._request("GET", path, headers={"Accept": "application/vnd.github.v3.diff"}).text

    def submit_review(
        self,
        repo: str,
        pr_number: int,
        *,
        commit_sha: str,
        attempts: list[ReviewAttempt],
    ) -> tuple[int, ReviewEvent]:
        """Submit the first attempt GitHub accepts, falling back on `422` (TC-015)."""
        last_error: GitHubApiError | None = None
        for attempt in attempts:
            payload: dict[str, Any] = {
                "commit_id": commit_sha,
                "event": attempt.event.value,
                "body": attempt.body,
            }
            if attempt.comments:
                payload["comments"] = [
                    {"path": c.path, "line": c.line, "side": "RIGHT", "body": c.body}
                    for c in attempt.comments
                ]
            try:
                resp = self._request(
                    "POST", f"/repos/{repo}/pulls/{pr_number}/reviews", json_body=payload
                )
            except GitHubApiError as exc:
                if exc.status_code != 422:
                    raise
                last_error = exc
                continue
            return int(resp.json()["id"]), attempt.event
        raise last_error or GitHubApiError("No review submission attempts were provided.")
