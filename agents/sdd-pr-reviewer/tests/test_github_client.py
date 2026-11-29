"""Unit tests for GitHubClient review state, compare diffs, review submission, and run_github_review."""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping, Sequence

import httpx
import pytest

from sdd_pr_reviewer.engine import run_github_review
from sdd_pr_reviewer.github_client import GitHubClient
from sdd_pr_reviewer.models import (
    ConfigurationError,
    EvaluatorPayload,
    FilteredDiff,
    Finding,
    GitHubApiError,
    InlineComment,
    PriorReviewState,
    PullRequestContext,
    ReviewEvent,
    ReviewRequest,
    Severity,
    SpecDocument,
    TokenUsage,
    Verdict,
)
from sdd_pr_reviewer.review import ReviewAttempt, encode_state_marker

_BOT = "x-ruiz-sdd-reviewer[bot]"
_HEAD = "head000000001"
_PR_DIFF = (
    "diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n"
    "@@ -0,0 +1,2 @@\n+a = 1\n+b = 2\n"
)


def _client(handler: object) -> GitHubClient:
    return GitHubClient(token="ghp_test_token", http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_tc011_prior_state_only_trusts_own_marker_reviews() -> None:
    """TC-011 (REQ-08): Marker reviews by other authors are ignored; the latest own review wins."""
    finding = Finding(severity=Severity.HIGH, location="src/app.py:L1", spec_ref="REQ-01", issue="x", expected="y")
    reviews = [
        {"user": {"login": _BOT}, "body": "old\n" + encode_state_marker("sha-old", Verdict.APPROVE, [])},
        {"user": {"login": _BOT}, "body": "new\n" + encode_state_marker("sha-new", Verdict.REQUEST_CHANGES, [finding])},
        {"user": {"login": "mallory"}, "body": encode_state_marker(_HEAD, Verdict.APPROVE, [])},
        {"user": {"login": _BOT}, "body": "plain human-looking review without marker"},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/x-ruiz/demo/pulls/7/reviews"
        return httpx.Response(200, json=reviews)

    state = _client(handler).find_prior_review_state("x-ruiz/demo", 7, reviewer_login=_BOT)
    assert state == PriorReviewState(sha="sha-new", verdict=Verdict.REQUEST_CHANGES, llm_findings=[finding])
    assert _client(handler).find_prior_review_state("x-ruiz/demo", 7, reviewer_login="nobody[bot]") is None


@pytest.mark.parametrize(
    ("status_code", "payload", "expected"),
    [
        (200, {"status": "ahead"}, "DIFF"),
        (200, {"status": "diverged"}, None),
        (404, {"message": "Not Found"}, None),
    ],
)
def test_tc014_compare_diff_only_when_prior_sha_is_ancestor(
    status_code: int, payload: dict[str, str], expected: str | None
) -> None:
    """TC-014 (REQ-11): Rewritten history (diverged / missing base) returns None -> full review."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/x-ruiz/demo/compare/base1...head1"
        if "diff" in request.headers.get("Accept", ""):
            return httpx.Response(200, text="DIFF")
        return httpx.Response(status_code, json=payload)

    assert _client(handler).fetch_compare_diff("x-ruiz/demo", "base1", "head1") == expected


def test_tc015_submit_review_falls_back_to_body_only_then_comment() -> None:
    """TC-015 (REQ-08): 422 on inline anchors -> body-only; 422 on event -> COMMENT; reports event used."""
    posted: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/repos/x-ruiz/demo/pulls/7/reviews"
        body = json.loads(request.content.decode("utf-8"))
        posted.append(body)
        if len(posted) < 3:
            return httpx.Response(422, json={"message": "Unprocessable"})
        return httpx.Response(200, json={"id": 555})

    attempts = [
        ReviewAttempt(ReviewEvent.REQUEST_CHANGES, "inline", (InlineComment(path="a.py", line=1, body="c"),)),
        ReviewAttempt(ReviewEvent.REQUEST_CHANGES, "body-only"),
        ReviewAttempt(ReviewEvent.COMMENT, "comment"),
    ]
    review_id, event = _client(handler).submit_review("x-ruiz/demo", 7, commit_sha=_HEAD, attempts=attempts)

    assert (review_id, event) == (555, ReviewEvent.COMMENT)
    assert [p["event"] for p in posted] == ["REQUEST_CHANGES", "REQUEST_CHANGES", "COMMENT"]
    assert posted[0]["comments"] == [{"path": "a.py", "line": 1, "side": "RIGHT", "body": "c"}]
    assert "comments" not in posted[1]
    assert all(p["commit_id"] == _HEAD for p in posted)


def test_submit_review_does_not_retry_non_422_errors() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(403, json={"message": "Resource not accessible by integration"})

    with pytest.raises(GitHubApiError) as exc_info:
        _client(handler).submit_review(
            "x-ruiz/demo", 7, commit_sha=_HEAD, attempts=[ReviewAttempt(ReviewEvent.APPROVE, "b")] * 3
        )
    assert exc_info.value.status_code == 403
    assert len(calls) == 1


class _StubClient:
    """In-memory stand-in for GitHubClient used to drive run_github_review."""

    def __init__(self, *, prior: PriorReviewState | None, compare: str | None, files: Sequence[str]) -> None:
        self.prior = prior
        self.compare = compare
        self.files = list(files)
        self.submitted: list[list[ReviewAttempt]] = []

    def fetch_pull_request(self, repo: str, pr_number: int) -> PullRequestContext:
        return PullRequestContext(repo=repo, pr_number=pr_number, head_sha=_HEAD, diff=_PR_DIFF, changed_files=self.files)

    def find_prior_review_state(self, repo: str, pr_number: int, *, reviewer_login: str) -> PriorReviewState | None:
        assert reviewer_login == _BOT
        return self.prior

    def fetch_compare_diff(self, repo: str, base_sha: str, head_sha: str) -> str | None:
        return self.compare

    def list_directory_entries(self, repo: str, dir_path: str, *, ref: str) -> list[str]:
        return ["01_demo.md"] if dir_path == "specs" else []

    def read_file_text(self, repo: str, file_path: str, *, ref: str) -> str:
        return "# Spec 01\n"

    def submit_review(
        self, repo: str, pr_number: int, *, commit_sha: str, attempts: list[ReviewAttempt]
    ) -> tuple[int, ReviewEvent]:
        self.submitted.append(attempts)
        return 1, attempts[0].event

    def close(self) -> None:
        pass


class _Evaluator:
    def __init__(self) -> None:
        self.calls: list[tuple[FilteredDiff, bool]] = []

    def evaluate(
        self,
        *,
        specs: Sequence[SpecDocument],
        filtered_diff: FilteredDiff,
        rubrics: Mapping[str, str],
        precheck_findings: Sequence[Finding],
        model: str = "gemini-2.5-flash",
        prior_findings: Sequence[Finding] = (),
        incremental: bool = False,
    ) -> tuple[EvaluatorPayload, TokenUsage]:
        self.calls.append((filtered_diff, incremental))
        return EvaluatorPayload(verdict=Verdict.APPROVE), TokenUsage(llm_calls=1)


def test_tc011_already_reviewed_head_is_skipped_without_llm_or_submission() -> None:
    """TC-011 (REQ-08): Same head SHA already reviewed by own login -> skipped, 0 LLM calls, no review."""
    stub = _StubClient(prior=PriorReviewState(sha=_HEAD), compare=None, files=["src/app.py"])
    evaluator = _Evaluator()

    result = run_github_review(
        ReviewRequest(repo="x-ruiz/demo", pr_number=7), github_client=stub, evaluator=evaluator, reviewer_login=_BOT
    )

    assert result.skipped is True
    assert evaluator.calls == []
    assert stub.submitted == []


def test_force_reviews_full_diff_even_when_head_was_reviewed() -> None:
    stub = _StubClient(prior=PriorReviewState(sha=_HEAD), compare="unused", files=["src/app.py"])
    evaluator = _Evaluator()

    result = run_github_review(
        ReviewRequest(repo="x-ruiz/demo", pr_number=7, force=True),
        github_client=stub,
        evaluator=evaluator,
        reviewer_login=_BOT,
    )

    assert result.skipped is False
    assert evaluator.calls[0][1] is False
    assert len(stub.submitted) == 1


def test_tc013_run_github_review_restricts_compare_diff_to_pr_files() -> None:
    """TC-013 (REQ-11): Compare diff is limited to PR files (base-branch merge noise dropped)."""
    noise = "diff --git a/docs/from-main.md b/docs/from-main.md\n@@ -0,0 +1 @@\n+merged from main\n"
    stub = _StubClient(prior=PriorReviewState(sha="older00000001"), compare=_PR_DIFF + noise, files=["src/app.py"])
    evaluator = _Evaluator()

    result = run_github_review(
        ReviewRequest(repo="x-ruiz/demo", pr_number=7), github_client=stub, evaluator=evaluator, reviewer_login=_BOT
    )

    filtered, incremental = evaluator.calls[0]
    assert incremental is True
    assert filtered.changed_files == ["src/app.py"]
    assert "merged from main" not in filtered.diff_text
    assert result.incremental_base_sha == "older00000001"


def test_tc014_run_github_review_falls_back_to_full_diff_when_not_ancestor() -> None:
    """TC-014 (REQ-11): Prior SHA not an ancestor -> full PR diff reviewed, nothing carried forward."""
    prior_finding = Finding(severity=Severity.HIGH, location="src/old.py:L1", spec_ref="REQ-01", issue="x", expected="y")
    stub = _StubClient(
        prior=PriorReviewState(sha="rewritten0001", llm_findings=[prior_finding]), compare=None, files=["src/app.py"]
    )
    evaluator = _Evaluator()

    result = run_github_review(
        ReviewRequest(repo="x-ruiz/demo", pr_number=7), github_client=stub, evaluator=evaluator, reviewer_login=_BOT
    )

    assert evaluator.calls[0][1] is False
    assert result.incremental_base_sha is None
    assert result.carried_forward == []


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
