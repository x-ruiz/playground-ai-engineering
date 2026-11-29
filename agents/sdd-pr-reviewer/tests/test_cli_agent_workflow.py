"""Tests for CLI flags/exit codes, thin Google ADK wrapper, and reusable GitHub workflow schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from sdd_pr_reviewer.agent import build_agent, root_agent
from sdd_pr_reviewer.cli import main
from sdd_pr_reviewer.models import (
    ConfigurationError,
    ExitCode,
    ReviewRequest,
    ReviewResult,
    TokenUsage,
    Verdict,
)


def _find_repo_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / ".github" / "workflows" / "sdd-pr-review.yml").is_file():
            return parent
    raise AssertionError("Could not locate .github/workflows/sdd-pr-review.yml from test directory.")


def test_tc012_adk_agent_delegates_to_shared_engine() -> None:
    """TC-012 (REQ-10): ADK review_pull_request tool delegates directly to the shared core engine."""
    captured_requests: list[ReviewRequest] = []

    def fake_runner(req: ReviewRequest) -> ReviewResult:
        captured_requests.append(req)
        return ReviewResult(
            verdict=Verdict.APPROVE,
            exit_code=ExitCode.PASS,
            checked_spec_paths=list(req.spec_dirs),
            discovered_specs=["specs/01_sdd_pr_reviewer.md"],
            profiles_applied=["sdd-core", "python"],
            token_usage=TokenUsage(prompt_tokens=100, output_tokens=20, total_tokens=120, llm_calls=1),
            review_body="## OK\n",
        )

    agent = build_agent(model="gemini-3.8-flash", review_runner=fake_runner)
    assert agent.name == "sdd_pr_reviewer"
    assert root_agent.name == "sdd_pr_reviewer"

    tool_fn = agent.tools[0]
    assert callable(tool_fn)
    assert tool_fn.__name__ == "review_pull_request"

    output: dict[str, Any] = tool_fn(
        repo="x-ruiz/playground-ai-engineering",
        pr_number=7,
        spec_dirs=["agents/sdd-pr-reviewer/specs"],
        profiles="python",
        dry_run=True,
    )

    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert req.repo == "x-ruiz/playground-ai-engineering"
    assert req.pr_number == 7
    assert req.spec_dirs == ("agents/sdd-pr-reviewer/specs",)
    assert req.profiles == "python"
    assert req.dry_run is True

    assert output["verdict"] == "APPROVE"
    assert output["exit_code"] == 0
    assert output["profiles_applied"] == ["sdd-core", "python"]
    assert output["token_usage"]["llm_calls"] == 1
    assert output["review_body"] == "## OK\n"
    assert output["review_event"] is None


def test_tc012_reusable_github_workflow_schema_is_valid() -> None:
    """TC-012 (REQ-09): .github/workflows/sdd-pr-review.yml validates cleanly against Spec 01 §4.5."""
    workflow_path = _find_repo_root() / ".github" / "workflows" / "sdd-pr-review.yml"
    data = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))

    assert isinstance(data, dict)
    # PyYAML parses unquoted `on:` as boolean True in YAML 1.1
    triggers = data.get("on") or data.get(True)
    assert isinstance(triggers, dict)
    assert "workflow_call" in triggers

    wc = triggers["workflow_call"]
    inputs = wc["inputs"]
    for key in ("profiles", "spec_dirs", "model", "max_diff_chars", "dry_run"):
        assert key in inputs
    assert inputs["profiles"]["default"] == "auto"
    assert inputs["spec_dirs"]["default"] == "specs"
    assert inputs["model"]["default"] == "gemini-3.8-flash"

    secrets = wc["secrets"]
    assert "GEMINI_API_KEY" in secrets
    assert secrets["GEMINI_API_KEY"]["required"] is True
    assert secrets["SDD_REVIEWER_APP_ID"]["required"] is False
    assert secrets["SDD_REVIEWER_APP_PRIVATE_KEY"]["required"] is False

    perms = data["permissions"]
    assert perms["contents"] == "read"
    assert perms["pull-requests"] == "write"

    jobs = data["jobs"]
    assert "review" in jobs
    steps = jobs["review"]["steps"]
    checkout_step = next(s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@"))
    assert checkout_step["with"]["repository"] == "${{ job.workflow_repository }}"
    assert checkout_step["with"]["ref"] == "${{ job.workflow_sha }}"
    run_scripts = "\n".join(str(step.get("run", "")) for step in steps)
    assert "sdd-pr-review" in run_scripts
    assert "--force" in run_scripts


def test_tc016_workflow_mints_app_token_with_github_token_fallback() -> None:
    """TC-016 (REQ-12): App token when both secrets exist; otherwise github.token + github-actions[bot]."""
    workflow_path = _find_repo_root() / ".github" / "workflows" / "sdd-pr-review.yml"
    job = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))["jobs"]["review"]

    has_app = job["env"]["HAS_REVIEWER_APP"]
    assert "secrets.SDD_REVIEWER_APP_ID != ''" in has_app
    assert "secrets.SDD_REVIEWER_APP_PRIVATE_KEY != ''" in has_app

    steps = job["steps"]
    mint = next(s for s in steps if str(s.get("uses", "")).startswith("actions/create-github-app-token@"))
    assert mint["id"] == "app-token"
    assert mint["if"] == "env.HAS_REVIEWER_APP == 'true'"
    assert mint["with"]["app-id"] == "${{ secrets.SDD_REVIEWER_APP_ID }}"
    assert mint["with"]["private-key"] == "${{ secrets.SDD_REVIEWER_APP_PRIVATE_KEY }}"
    assert steps.index(mint) < next(i for i, s in enumerate(steps) if "sdd-pr-review" in str(s.get("run", "")))

    run_env = next(s for s in steps if "sdd-pr-review" in str(s.get("run", "")))["env"]
    assert run_env["GITHUB_TOKEN"] == "${{ steps.app-token.outputs.token || github.token }}"
    assert "steps.app-token.outputs.app-slug" in run_env["SDD_REVIEWER_LOGIN"]
    assert "'github-actions[bot]'" in run_env["SDD_REVIEWER_LOGIN"]
    assert "PRIVATE_KEY" not in str(run_env)


def test_cli_dry_run_and_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    def fake_runner(req: ReviewRequest) -> ReviewResult:
        assert req.repo == "x-ruiz/demo"
        assert req.pr_number == 9
        assert req.spec_dirs == ("specs", "sub/specs")
        assert req.dry_run is True
        return ReviewResult(
            verdict=Verdict.APPROVE,
            exit_code=ExitCode.PASS,
            checked_spec_paths=["specs", "sub/specs"],
            profiles_applied=["sdd-core"],
            review_body="## PASS\n",
        )

    code = main(
        [
            "--repo",
            "x-ruiz/demo",
            "--pr",
            "9",
            "--spec-dirs",
            "specs,sub/specs",
            "--dry-run",
            "--json",
        ],
        github_runner=fake_runner,
    )
    assert code == int(ExitCode.PASS)
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["verdict"] == "APPROVE"
    assert parsed["checked_spec_paths"] == ["specs", "sub/specs"]


def test_cli_operational_error_exits_2_without_secret_leak(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "AIzaCliSecretDoNotLeak"
    monkeypatch.setenv("GEMINI_API_KEY", secret)

    def failing_runner(_req: ReviewRequest) -> ReviewResult:
        raise ConfigurationError(f"GEMINI_API_KEY rejected: {secret}")

    code = main(["--repo", "x-ruiz/demo", "--pr", "1"], github_runner=failing_runner)
    assert code == int(ExitCode.OPERATIONAL_ERROR)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert secret not in captured.err
    err_payload = json.loads(captured.err)
    assert err_payload["error"] == "ConfigurationError"
    assert "[REDACTED]" in err_payload["message"]


def test_cli_local_repo_missing_specs_requests_changes_but_exits_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    diff_file = tmp_path / "pr.diff"
    diff_file.write_text("diff --git a/a.py b/a.py\n+x = 1\n", encoding="utf-8")

    code = main(
        [
            "--local-repo",
            str(tmp_path),
            "--diff-file",
            str(diff_file),
            "--dry-run",
        ]
    )
    assert code == int(ExitCode.PASS)
    captured = capsys.readouterr()
    assert "<!-- sdd-pr-reviewer:review state=" in captured.out
    assert "`REQUEST_CHANGES`" in captured.out
    assert "[dry-run] exit_code=0 verdict=REQUEST_CHANGES" in captured.out


def test_cli_force_flag_reaches_review_request() -> None:
    seen: list[ReviewRequest] = []

    def fake_runner(req: ReviewRequest) -> ReviewResult:
        seen.append(req)
        return ReviewResult(verdict=Verdict.APPROVE, review_body="ok\n")

    assert main(["--repo", "x-ruiz/demo", "--pr", "2", "--force"], github_runner=fake_runner) == 0
    assert seen[0].force is True
