"""Tests for `sdd-pr-review onboard` (Spec 02, TC-001..TC-010) against an in-memory fake GitHub."""

from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from sdd_pr_reviewer.cli import main, onboard_main
from sdd_pr_reviewer.discovery import discover_specs_local
from sdd_pr_reviewer.onboard import (
    CALLER_WORKFLOW_PATH,
    ONBOARDING_BRANCH,
    SECRET_NAMES,
    CommandResult,
    OnboardError,
    OnboardOptions,
    OnboardResult,
    format_plan,
    render_caller_workflow,
    run_onboarding,
    scaffold_files,
)

REPO = "x-ruiz/demo"
GEMINI = "AIza-test-gemini-value"
PEM = "-----BEGIN RSA PRIVATE KEY-----\nTESTPEMVALUE\n-----END RSA PRIVATE KEY-----\n"
_WRITE_PREFIXES = (("gh", "label"), ("gh", "secret"), ("gh", "repo"), ("git",), ("gh", "pr"), ("gh-bot",))


class FakeGitHub:
    """Minimal stand-in for `gh` / `gh-bot` / `git` against one repository."""

    def __init__(self, *, admin: bool = True, default_files: dict[str, str] | None = None) -> None:
        self.admin = admin
        self.labels: set[str] = set()
        self.secrets: dict[str, str] = {}
        self.default_files = dict(default_files or {})
        self.branch_files: dict[str, str] | None = None
        self.open_pr: dict | None = None
        self.pr_author: str | None = None
        self.pushed_refs: list[str] = []
        self.calls: list[list[str]] = []
        self.fail_on: str | None = None
        self._staged: list[str] = []

    def writes(self) -> list[list[str]]:
        return [
            c for c in self.calls
            if c[:2] != ["gh", "api"] and not (c[0] == "gh-bot" and c[-1] == "whoami")
        ]

    def _api(self, path: str) -> CommandResult:
        base, _, query = path.partition("?")
        ref = dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("ref")
        if base == f"repos/{REPO}":
            return _ok({"default_branch": "main", "permissions": {"admin": self.admin}})
        if base == f"repos/{REPO}/labels/sdd-review":
            return _ok({"name": "sdd-review"}) if "sdd-review" in self.labels else _404()
        if base == f"repos/{REPO}/actions/secrets":
            return _ok({"secrets": [{"name": n} for n in self.secrets]})
        if base == f"repos/{REPO}/pulls":
            return _ok([self.open_pr] if self.open_pr else [])
        if base.startswith(f"repos/{REPO}/contents/"):
            rel = base.removeprefix(f"repos/{REPO}/contents/")
            files = self.branch_files if ref == ONBOARDING_BRANCH else self.default_files
            if files is None:
                return _404()
            if rel in files:
                return _ok({"encoding": "base64", "content": base64.b64encode(files[rel].encode()).decode()})
            children = [{"name": p[len(rel) + 1 :]} for p in files if p.startswith(rel + "/") and "/" not in p[len(rel) + 1 :]]
            return _ok(children) if children else _404()
        return _404()

    def __call__(self, args: Sequence[str], *, input_text: str | None = None, cwd: str | None = None) -> CommandResult:
        args = list(args)
        self.calls.append(args)
        if self.fail_on and self.fail_on in " ".join(args):
            return CommandResult(1, "", "simulated failure")
        if args[:2] == ["gh", "api"]:
            return self._api(args[2])
        if args[0] == "gh-bot" and args[-1] == "whoami":
            return CommandResult(0 if args[1] == "claude" else 1, "x-ruiz-claude[bot]")
        if args[:3] == ["gh", "label", "create"]:
            self.labels.add(args[3])
            return CommandResult(0)
        if args[:3] == ["gh", "secret", "set"]:
            self.secrets[args[3]] = input_text or ""
            return CommandResult(0)
        if args[:3] == ["gh", "repo", "clone"]:
            Path(args[4]).mkdir(parents=True)
            return CommandResult(0)
        if args[0] == "git":
            if args[1] == "add":
                self._staged = args[2:]
            if args[1] == "push":
                self.pushed_refs.append(args[-1])
                assert cwd is not None
                base = dict(self.branch_files or self.default_files)
                base.update({p: (Path(cwd) / p).read_text(encoding="utf-8") for p in self._staged})
                self.branch_files = base
            return CommandResult(0)
        if "pr" in args and "create" in args:
            self.pr_author = args[1] if args[0] == "gh-bot" else "operator"
            self.open_pr = {"number": 1, "html_url": f"https://github.com/{REPO}/pull/1"}
            return CommandResult(0, f"https://github.com/{REPO}/pull/1\n")
        raise AssertionError(f"unexpected command {args}")


def _ok(payload: object) -> CommandResult:
    return CommandResult(0, json.dumps(payload))


def _404() -> CommandResult:
    return CommandResult(1, "", "gh: Not Found (HTTP 404)")


@pytest.fixture()
def bot_root(tmp_path: Path) -> Path:
    d = tmp_path / "gh-bot" / "sdd-reviewer"
    d.mkdir(parents=True)
    (d / "app.json").write_text(json.dumps({"app_id": 5974064}), encoding="utf-8")
    (d / "private-key.pem").write_text(PEM, encoding="utf-8")
    return tmp_path / "gh-bot"


def _run(gh: FakeGitHub, bot_root: Path, prompt: str = GEMINI, **opts: object) -> OnboardResult:
    return run_onboarding(
        OnboardOptions(repo=REPO, **opts),  # type: ignore[arg-type]
        runner=gh,
        env={},
        prompt_secret=lambda _msg: prompt,
        which=lambda tool: f"/usr/bin/{tool}",
        bot_config_root=bot_root,
    )


def _status(result: OnboardResult) -> dict[str, str]:
    return {s.name: s.status for s in result.steps}


def test_tc001_plan_mode_on_fresh_repo_makes_no_writes(bot_root: Path) -> None:
    """TC-001 (REQ-02): every step planned as `create`; zero write calls."""
    gh = FakeGitHub()
    result = _run(gh, bot_root)
    assert _status(result) == {"label": "create", "secrets": "create", "caller_workflow": "create", "specs_template": "create"}
    assert gh.writes() == []
    assert "re-run with --apply" in format_plan(result)


def test_tc002_apply_on_fresh_repo_provisions_everything(bot_root: Path) -> None:
    """TC-002 (REQ-04..REQ-07): label, secrets, and one PR with workflow + template."""
    gh = FakeGitHub()
    result = _run(gh, bot_root, apply=True)

    assert gh.labels == {"sdd-review"}
    assert gh.secrets == {"GEMINI_API_KEY": GEMINI, "SDD_REVIEWER_APP_ID": "5974064", "SDD_REVIEWER_APP_PRIVATE_KEY": PEM}
    assert gh.branch_files is not None
    assert gh.branch_files[CALLER_WORKFLOW_PATH] == render_caller_workflow("main", "specs")
    assert "specs/_spec_template.md" in gh.branch_files
    assert result.pr_url == f"https://github.com/{REPO}/pull/1"
    assert result.completed == ["label", "secrets", "pull_request"]


def test_tc003_rerun_after_apply_is_idempotent(bot_root: Path) -> None:
    """TC-003 (REQ-03): second run reports exists/pending and performs no writes."""
    gh = FakeGitHub()
    _run(gh, bot_root, apply=True)
    gh.calls.clear()

    result = _run(gh, bot_root, apply=True)
    assert _status(result) == {"label": "exists", "secrets": "exists", "caller_workflow": "exists", "specs_template": "exists"}
    assert "pending in PR #1" in dict((s.name, s.detail) for s in result.steps)["caller_workflow"]
    assert gh.writes() == []
    assert result.pr_url == f"https://github.com/{REPO}/pull/1"


def test_tc004_repo_with_numbered_specs_skips_template(bot_root: Path) -> None:
    """TC-004 (REQ-07): existing NN_*.md specs -> template skipped, PR carries only the workflow."""
    gh = FakeGitHub(default_files={"specs/01_feature.md": "# Spec 01"})
    result = _run(gh, bot_root, apply=True, skip_secrets=True)
    assert _status(result)["specs_template"] == "skip"
    assert gh.branch_files is not None
    assert "specs/_spec_template.md" not in gh.branch_files


def test_tc005_scaffold_never_satisfies_the_spec_gate(tmp_path: Path) -> None:
    """TC-005 (REQ-07): scaffold files are not NN_*.md, so the reviewer still finds zero specs."""
    for rel, content in scaffold_files("specs").items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(content, encoding="utf-8")
    assert discover_specs_local(tmp_path, spec_dirs=("specs",)).has_specs is False


def test_tc006_existing_secrets_skipped_unless_rotated(bot_root: Path) -> None:
    """TC-006 (REQ-05): existing secrets untouched by default; overwritten with --rotate-secrets."""
    gh = FakeGitHub()
    gh.secrets = {name: "old" for name in SECRET_NAMES}
    gh.labels.add("sdd-review")

    result = _run(gh, bot_root, apply=True)
    assert _status(result)["secrets"] == "exists"
    assert not any(c[:3] == ["gh", "secret", "set"] for c in gh.calls)

    result = _run(gh, bot_root, apply=True, rotate_secrets=True)
    assert _status(result)["secrets"] == "rotate"
    assert gh.secrets["GEMINI_API_KEY"] == GEMINI


def test_tc007_non_admin_fails_before_any_write(bot_root: Path) -> None:
    """TC-007 (REQ-01): preflight rejects missing admin with zero mutation."""
    gh = FakeGitHub(admin=False)
    with pytest.raises(OnboardError, match="Admin access"):
        _run(gh, bot_root, apply=True)
    assert gh.writes() == []


def test_tc008_bot_opens_pr_and_default_branch_is_never_pushed(bot_root: Path) -> None:
    """TC-008 (REQ-06): operator pushes the onboarding branch; the bot authors the PR."""
    gh = FakeGitHub()
    _run(gh, bot_root, apply=True, bot="claude", skip_secrets=True)
    assert gh.pushed_refs == [f"HEAD:refs/heads/{ONBOARDING_BRANCH}"]
    assert gh.pr_author == "claude"
    assert gh.default_files == {}
    assert not any(c[0] == "git" and "--force" in c for c in gh.calls)


def test_tc009_secret_values_never_leak(bot_root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """TC-009 (REQ-05): values never appear in plan output, command args, or errors."""
    gh = FakeGitHub()
    result = _run(gh, bot_root, apply=True)
    rendered = format_plan(result)
    args_blob = json.dumps(gh.calls)
    for value in (GEMINI, "TESTPEMVALUE"):
        assert value not in rendered
        assert value not in args_blob

    gh = FakeGitHub()
    gh.fail_on = "secret set SDD_REVIEWER_APP_ID"
    with pytest.raises(OnboardError) as exc_info:
        _run(gh, bot_root, apply=True)
    assert GEMINI not in str(exc_info.value)
    assert exc_info.value.completed == ["label"]
    assert exc_info.value.remaining == ["secrets", "pull_request"]


def test_missing_gemini_key_fails_before_mutation(bot_root: Path) -> None:
    gh = FakeGitHub()
    with pytest.raises(OnboardError, match="GEMINI_API_KEY"):
        _run(gh, bot_root, prompt="", apply=True)
    assert gh.writes() == []


def test_tc010_cli_subcommand_skill_and_legacy_review_mode(capsys: pytest.CaptureFixture[str]) -> None:
    """TC-010 (REQ-08, REQ-09): `onboard` delegates to the onboarding runner; no-subcommand stays review."""
    seen: list[OnboardOptions] = []

    def fake(options: OnboardOptions) -> OnboardResult:
        seen.append(options)
        return OnboardResult(steps=[])

    assert onboard_main(["--repo", REPO, "--bot", "claude", "--spec-dir", "docs/specs/"], onboarding_runner=fake) == 0
    assert seen[0] == OnboardOptions(repo=REPO, bot="claude", spec_dir="docs/specs")

    def failing(_options: OnboardOptions) -> OnboardResult:
        raise OnboardError("boom", completed=["label"], remaining=["secrets", "pull_request"])

    assert onboard_main(["--repo", REPO], onboarding_runner=failing) == 2
    err = capsys.readouterr().err
    assert "completed: label; remaining: secrets, pull_request" in err

    # Legacy review mode (no subcommand) still parses review flags rather than onboarding.
    assert main(["--repo", "x-ruiz/demo"]) == 2  # missing --pr in GitHub mode -> config error

    skill = Path(__file__).resolve().parents[3] / "skills" / "sdd-reviewer-onboarding" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "sdd-pr-review onboard" in text
    assert "--apply" in text


@pytest.mark.parametrize("repo", ["x-ruiz/playground-data-engineering", "x-ruiz/PLAYGROUND-ai"])
def test_spec03_tc001_tc002_playground_repos_are_refused_case_insensitively(repo: str, bot_root: Path) -> None:
    """Spec 03 TC-001/TC-002 (REQ-01): playground-* repos are refused before any call."""
    gh = FakeGitHub()
    with pytest.raises(OnboardError, match="graduated"):
        run_onboarding(
            OnboardOptions(repo=repo, apply=True),
            runner=gh,
            env={},
            prompt_secret=lambda _msg: GEMINI,
            which=lambda tool: f"/usr/bin/{tool}",
            bot_config_root=bot_root,
        )
    assert gh.calls == []  # Spec 03 TC-004 (REQ-02): zero GitHub and git calls


def test_spec03_tc003_graduated_repo_proceeds_to_the_plan(bot_root: Path) -> None:
    """Spec 03 TC-003 (REQ-01): a non-playground repo still produces the Spec 02 plan."""
    assert _status(_run(FakeGitHub(), bot_root))["label"] == "create"


def test_spec03_tc005_docs_state_the_graduated_only_scope() -> None:
    """Spec 03 TC-005 (REQ-03): README and skill both state the scope."""
    root = Path(__file__).resolve().parents[1]
    skill = Path(__file__).resolve().parents[3] / "skills" / "sdd-reviewer-onboarding" / "SKILL.md"
    assert "graduated" in (root / "README.md").read_text(encoding="utf-8").lower()
    assert "graduated" in skill.read_text(encoding="utf-8").lower()
