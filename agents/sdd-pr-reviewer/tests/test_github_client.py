"""Unit tests for GitHubClient sticky comment upsert and shallow API calls (REQ-08, TC-011)."""

from __future__ import annotations

import base64
import json

import httpx
import pytest

from sdd_pr_reviewer.github_client import GitHubClient, format_sticky_comment
from sdd_pr_reviewer.models import (
    STICKY_COMMENT_MARKER,
    ConfigurationError,
    ExitCode,
    GitHubApiError,
    ReviewResult,
    Verdict,
)


def test_tc011_sticky_comment_creates_first_then_updates_same_id() -> None:
    """TC-011 (REQ-08): Creates sticky comment on first run; updates same comment ID on second run."""
    stored_comments: list[dict[str, object]] = []
    requests_log: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_log.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path == "/repos/x-ruiz/demo/issues/7/comments":
            return httpx.Response(200, json=stored_comments)
        if request.method == "POST" and request.url.path == "/repos/x-ruiz/demo/issues/7/comments":
            payload = json.loads(request.content.decode("utf-8"))
            comment = {"id": 9001, "body": payload["body"]}
            stored_comments.append(comment)
            return httpx.Response(201, json=comment)
        if request.method == "PATCH" and request.url.path == "/repos/x-ruiz/demo/issues/comments/9001":
            payload = json.loads(request.content.decode("utf-8"))
            stored_comments[0]["body"] = payload["body"]
            return httpx.Response(200, json=stored_comments[0])
        return httpx.Response(404, json={"message": "not found"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    gh = GitHubClient(token="ghp_test_token", http_client=http_client)

    body_v1 = format_sticky_comment(
        ReviewResult(verdict=Verdict.APPROVE, exit_code=ExitCode.PASS, checked_spec_paths=["specs"])
    )
    assert STICKY_COMMENT_MARKER in body_v1

    cid_1, action_1 = gh.upsert_sticky_comment("x-ruiz/demo", 7, body_v1)
    assert cid_1 == 9001
    assert action_1 == "created"
    assert len(stored_comments) == 1

    body_v2 = body_v1 + "\n<!-- second-run -->\n"
    cid_2, action_2 = gh.upsert_sticky_comment("x-ruiz/demo", 7, body_v2)
    assert cid_2 == 9001
    assert action_2 == "updated"
    assert len(stored_comments) == 1
    assert "second-run" in str(stored_comments[0]["body"])


def test_github_client_shallow_contents_and_secret_redaction() -> None:
    encoded = base64.b64encode(b"# Spec 01\n").decode("ascii")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/x-ruiz/demo/contents/specs":
            return httpx.Response(
                200,
                json=[
                    {"name": "01_core.md", "type": "file"},
                    {"name": "nested", "type": "dir"},
                ],
            )
        if request.url.path == "/repos/x-ruiz/demo/contents/specs/01_core.md":
            return httpx.Response(200, json={"encoding": "base64", "content": encoded})
        if request.url.path == "/repos/x-ruiz/demo/contents/missing":
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(500, text="error echoing ghp_secret123")

    gh = GitHubClient(
        token="ghp_secret123",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert gh.list_directory_entries("x-ruiz/demo", "specs", ref="abc") == ["01_core.md"]
    assert gh.list_directory_entries("x-ruiz/demo", "missing", ref="abc") == []
    assert gh.read_file_text("x-ruiz/demo", "specs/01_core.md", ref="abc") == "# Spec 01\n"

    with pytest.raises(GitHubApiError) as exc_info:
        gh.read_file_text("x-ruiz/demo", "boom", ref="abc")
    assert "ghp_secret123" not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_github_client_requires_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(ConfigurationError, match="GITHUB_TOKEN"):
        GitHubClient()
