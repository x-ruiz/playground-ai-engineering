"""Idempotent single-repository onboarding for the SDD PR reviewer (Spec 02)."""

from __future__ import annotations

import base64
import getpass
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from sdd_pr_reviewer.models import SDD_REVIEW_LABEL, OperationalError

ONBOARDING_BRANCH = "chore/sdd-reviewer-onboarding"
CALLER_WORKFLOW_PATH = ".github/workflows/sdd-pr-review.yml"
SECRET_NAMES: tuple[str, ...] = (
    "GEMINI_API_KEY",
    "SDD_REVIEWER_APP_ID",
    "SDD_REVIEWER_APP_PRIVATE_KEY",
)
REVIEWER_BOT_KEY = "sdd-reviewer"
_SPEC_NAME_RE = re.compile(r"^[0-9]{2}_.+\.md$")
PLAYGROUND_PREFIX = "playground-"
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_TEMPLATES = Path(__file__).parent / "templates"
_LABEL_COLOR = "5319e7"
_LABEL_DESCRIPTION = "Run the SDD PR Reviewer"


class OnboardError(OperationalError):
    """Preflight or apply failure; carries the steps completed before it."""

    def __init__(self, message: str, *, completed: Sequence[str] = (), remaining: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.completed = list(completed)
        self.remaining = list(remaining)


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


Runner = Callable[..., CommandResult]


def subprocess_runner(args: Sequence[str], *, input_text: str | None = None, cwd: str | None = None) -> CommandResult:
    proc = subprocess.run(  # noqa: S603 - fixed tool names, no shell
        list(args), input=input_text, cwd=cwd, capture_output=True, text=True, check=False
    )
    return CommandResult(proc.returncode, proc.stdout, proc.stderr)


@dataclass(frozen=True)
class OnboardOptions:
    repo: str
    apply: bool = False
    bot: str | None = None
    workflow_ref: str = "main"
    spec_dir: str = "specs"
    skip_secrets: bool = False
    rotate_secrets: bool = False


@dataclass(frozen=True)
class StepPlan:
    name: str
    status: str
    detail: str = ""


@dataclass
class OnboardResult:
    steps: list[StepPlan]
    applied: bool = False
    completed: list[str] = field(default_factory=list)
    pr_url: str | None = None


def render_caller_workflow(workflow_ref: str, spec_dir: str) -> str:
    text = (_TEMPLATES / "caller_workflow.yml").read_text(encoding="utf-8")
    return text.replace("__WORKFLOW_REF__", workflow_ref).replace("__SPEC_DIR__", spec_dir)


def scaffold_files(spec_dir: str) -> dict[str, str]:
    """Spec scaffold: never contains an `NN_*.md` file (Spec 02 invariant: no fake specs)."""
    return {
        f"{spec_dir}/README.md": (_TEMPLATES / "specs_README.md").read_text(encoding="utf-8"),
        f"{spec_dir}/_spec_template.md": (_TEMPLATES / "spec_template.md").read_text(encoding="utf-8"),
    }


class Onboarder:
    """Plans and applies onboarding steps; all GitHub/git access goes through `runner`."""

    def __init__(
        self,
        options: OnboardOptions,
        *,
        runner: Runner = subprocess_runner,
        env: dict[str, str] | None = None,
        prompt_secret: Callable[[str], str] = getpass.getpass,
        which: Callable[[str], str | None] = shutil.which,
        bot_config_root: Path | None = None,
    ) -> None:
        if not _REPO_RE.match(options.repo):
            raise OnboardError(f"--repo must be 'owner/name', got {options.repo!r}.")
        if options.repo.split("/", 1)[1].lower().startswith(PLAYGROUND_PREFIX):
            raise OnboardError(
                f"{options.repo} is a playground repository: the SDD reviewer applies to graduated "
                "repositories only. Graduate the project into its own repository first."
            )
        self.o = options
        self._run = runner
        self._env = os.environ if env is None else env
        self._prompt = prompt_secret
        self._which = which
        root = bot_config_root or Path(self._env.get("GH_BOT_CONFIG", Path.home() / ".config" / "gh-bot"))
        self._reviewer_dir = Path(root) / REVIEWER_BOT_KEY
        self.default_branch = ""
        self._open_pr: dict | None = None
        self._missing_secrets: list[str] = []
        self._secret_values: dict[str, str] = {}

    # --- GitHub read helpers --------------------------------------------------------------

    def _gh_api(self, path: str) -> object | None:
        res = self._run(["gh", "api", path])
        if res.returncode != 0:
            if "404" in res.stderr or "Not Found" in res.stderr:
                return None
            raise OnboardError(f"gh api {path} failed: {res.stderr.strip()[:200]}")
        return json.loads(res.stdout or "null")

    def _file_text(self, path: str, ref: str) -> str | None:
        data = self._gh_api(f"repos/{self.o.repo}/contents/{path}?ref={ref}")
        if not isinstance(data, dict) or data.get("encoding") != "base64":
            return None
        return base64.b64decode(data.get("content", "")).decode("utf-8")

    # --- Preflight (REQ-01) ---------------------------------------------------------------

    def preflight(self) -> None:
        for tool in ("gh", "git"):
            if self._which(tool) is None:
                raise OnboardError(f"Required tool '{tool}' is not on PATH.")
        repo = self._gh_api(f"repos/{self.o.repo}")
        if not isinstance(repo, dict):
            raise OnboardError(f"Repository {self.o.repo} not found or not accessible.")
        if not (repo.get("permissions") or {}).get("admin"):
            raise OnboardError(f"Admin access to {self.o.repo} is required (labels and Actions secrets).")
        self.default_branch = str(repo.get("default_branch") or "main")
        if self.o.bot and (
            self._which("gh-bot") is None or self._run(["gh-bot", self.o.bot, "whoami"]).returncode != 0
        ):
            raise OnboardError(f"Bot '{self.o.bot}' is not configured; see skills/github-bot-identity/README.md.")
        if not self.o.skip_secrets and not (
            (self._reviewer_dir / "app.json").is_file() and (self._reviewer_dir / "private-key.pem").is_file()
        ):
            raise OnboardError(
                f"Reviewer App credentials not found in {self._reviewer_dir}; create the App or pass --skip-secrets."
            )

    # --- Plan (REQ-02, REQ-03) ------------------------------------------------------------

    def plan(self) -> list[StepPlan]:
        repo = self.o.repo
        steps: list[StepPlan] = []

        label = self._gh_api(f"repos/{repo}/labels/{SDD_REVIEW_LABEL}")
        steps.append(StepPlan("label", "exists" if label else "create", SDD_REVIEW_LABEL))

        if self.o.skip_secrets:
            steps.append(StepPlan("secrets", "skip", "--skip-secrets"))
        else:
            listing = self._gh_api(f"repos/{repo}/actions/secrets?per_page=100") or {}
            present = {s.get("name") for s in listing.get("secrets", [])} if isinstance(listing, dict) else set()
            self._missing_secrets = [n for n in SECRET_NAMES if n not in present]
            if self.o.rotate_secrets:
                steps.append(StepPlan("secrets", "rotate", ", ".join(SECRET_NAMES)))
            elif self._missing_secrets:
                steps.append(StepPlan("secrets", "create", ", ".join(self._missing_secrets)))
            else:
                steps.append(StepPlan("secrets", "exists", ", ".join(SECRET_NAMES)))

        owner = repo.split("/")[0]
        pulls = self._gh_api(f"repos/{repo}/pulls?state=open&head={owner}:{ONBOARDING_BRANCH}") or []
        self._open_pr = pulls[0] if isinstance(pulls, list) and pulls else None
        pr_note = f" (pending in PR #{self._open_pr['number']})" if self._open_pr else ""

        desired = render_caller_workflow(self.o.workflow_ref, self.o.spec_dir)
        current = self._file_text(CALLER_WORKFLOW_PATH, self.default_branch)
        on_branch = self._file_text(CALLER_WORKFLOW_PATH, ONBOARDING_BRANCH) if self._open_pr else None
        if current == desired:
            steps.append(StepPlan("caller_workflow", "exists", CALLER_WORKFLOW_PATH))
        elif on_branch == desired:
            steps.append(StepPlan("caller_workflow", "exists", CALLER_WORKFLOW_PATH + pr_note))
        else:
            steps.append(
                StepPlan("caller_workflow", "create" if current is None else "update", CALLER_WORKFLOW_PATH)
            )

        entries = self._gh_api(f"repos/{repo}/contents/{self.o.spec_dir}?ref={self.default_branch}")
        names = [e.get("name", "") for e in entries] if isinstance(entries, list) else []
        if any(_SPEC_NAME_RE.match(n) for n in names):
            steps.append(StepPlan("specs_template", "skip", f"`{self.o.spec_dir}/` already has NN_*.md specs"))
        else:
            template_path = f"{self.o.spec_dir}/_spec_template.md"
            have = "_spec_template.md" in names or (
                self._open_pr is not None and self._file_text(template_path, ONBOARDING_BRANCH) is not None
            )
            steps.append(
                StepPlan("specs_template", "exists" if have else "create", template_path + (pr_note if have else ""))
            )
        return steps

    # --- Apply (REQ-04 .. REQ-07) ---------------------------------------------------------

    def _load_secret_values(self, names: Sequence[str]) -> None:
        if "GEMINI_API_KEY" in names:
            key = self._env.get("GEMINI_API_KEY", "").strip() or self._prompt("GEMINI_API_KEY (input hidden): ").strip()
            if not key:
                raise OnboardError("GEMINI_API_KEY is required for the secrets step.")
            self._secret_values["GEMINI_API_KEY"] = key
        app = json.loads((self._reviewer_dir / "app.json").read_text(encoding="utf-8"))
        self._secret_values["SDD_REVIEWER_APP_ID"] = str(app["app_id"])
        self._secret_values["SDD_REVIEWER_APP_PRIVATE_KEY"] = (self._reviewer_dir / "private-key.pem").read_text(
            encoding="utf-8"
        )

    def apply(self, steps: list[StepPlan]) -> OnboardResult:
        by_name = {s.name: s for s in steps}
        secrets_step = by_name["secrets"]
        secret_names = (
            list(SECRET_NAMES) if secrets_step.status == "rotate" else
            self._missing_secrets if secrets_step.status == "create" else []
        )
        if secret_names:
            self._load_secret_values(secret_names)  # before any mutation

        result = OnboardResult(steps=steps, applied=True)
        order = ["label", "secrets", "pull_request"]
        try:
            if by_name["label"].status == "create":
                self._must(
                    ["gh", "label", "create", SDD_REVIEW_LABEL, "--repo", self.o.repo,
                     "--color", _LABEL_COLOR, "--description", _LABEL_DESCRIPTION],
                    "create label",
                )
            result.completed.append("label")

            for name in secret_names:
                self._must(
                    ["gh", "secret", "set", name, "--repo", self.o.repo],
                    f"set secret {name}",
                    input_text=self._secret_values[name],
                )
            result.completed.append("secrets")

            files: dict[str, str] = {}
            if by_name["caller_workflow"].status in ("create", "update"):
                files[CALLER_WORKFLOW_PATH] = render_caller_workflow(self.o.workflow_ref, self.o.spec_dir)
            if by_name["specs_template"].status == "create":
                files.update(scaffold_files(self.o.spec_dir))
            if files:
                result.pr_url = self._push_and_open_pr(files)
            elif self._open_pr:
                result.pr_url = self._open_pr.get("html_url")
            result.completed.append("pull_request")
        except OnboardError as exc:
            remaining = [s for s in order if s not in result.completed]
            raise OnboardError(str(exc), completed=result.completed, remaining=remaining) from exc
        finally:
            self._secret_values.clear()
        return result

    def _must(self, args: list[str], what: str, *, input_text: str | None = None, cwd: str | None = None) -> str:
        res = self._run(args, input_text=input_text, cwd=cwd)
        if res.returncode != 0:
            raise OnboardError(f"Failed to {what}: {res.stderr.strip()[:200]}")
        return res.stdout

    def _push_and_open_pr(self, files: dict[str, str]) -> str:
        with tempfile.TemporaryDirectory(prefix="sdd-onboard-") as tmp:
            work = str(Path(tmp) / "repo")
            self._must(["gh", "repo", "clone", self.o.repo, work, "--", "--depth", "1"], "clone repository")
            if self._open_pr:
                self._must(["git", "fetch", "--depth", "1", "origin", ONBOARDING_BRANCH], "fetch branch", cwd=work)
                self._must(["git", "checkout", "-B", ONBOARDING_BRANCH, "FETCH_HEAD"], "checkout branch", cwd=work)
            else:
                self._must(["git", "checkout", "-b", ONBOARDING_BRANCH], "create branch", cwd=work)
            for rel, content in files.items():
                target = Path(work) / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            self._must(["git", "add", *files], "stage files", cwd=work)
            self._must(
                ["git", "commit", "-m", "chore: onboard SDD PR reviewer", "-m", "Generated by `sdd-pr-review onboard` (Spec 02)."],
                "commit",
                cwd=work,
            )
            # Pushed with the operator's credentials; never the default branch, never forced.
            self._must(["git", "push", "origin", f"HEAD:refs/heads/{ONBOARDING_BRANCH}"], "push branch", cwd=work)

        if self._open_pr:
            return str(self._open_pr.get("html_url"))
        gh = ["gh-bot", self.o.bot] if self.o.bot else ["gh"]
        body = (
            "Onboards this repository to the SDD PR Reviewer.\n\n"
            "- Adds the caller workflow; label a PR `sdd-review` (or comment `/review`) to get a review.\n"
            + ("- Adds a `specs/` template. Reviews report missing specs until a real `NN_*.md` spec exists.\n"
               if any(p.endswith("_spec_template.md") for p in files) else "")
            + "\nGenerated by `sdd-pr-review onboard` (Spec 02)."
        )
        out = self._must(
            [*gh, "pr", "create", "--repo", self.o.repo, "--base", self.default_branch, "--head",
             ONBOARDING_BRANCH, "--title", "chore: onboard SDD PR reviewer", "--body", body],
            "open pull request",
        )
        return out.strip().splitlines()[-1] if out.strip() else ""


def run_onboarding(options: OnboardOptions, **kwargs: object) -> OnboardResult:
    """Preflight, plan, and (with `--apply`) apply onboarding for one repository."""
    onboarder = Onboarder(options, **kwargs)  # type: ignore[arg-type]
    onboarder.preflight()
    steps = onboarder.plan()
    if not options.apply:
        return OnboardResult(steps=steps)
    return onboarder.apply(steps)


def format_plan(result: OnboardResult) -> str:
    width = max((len(s.name) for s in result.steps), default=0)
    lines = [f"{s.name.ljust(width)}  {s.status.ljust(7)}  {s.detail}".rstrip() for s in result.steps]
    if not result.applied:
        lines.append("[plan] no changes made; re-run with --apply to execute.")
    elif result.pr_url:
        lines.append(f"[applied] onboarding PR: {result.pr_url}")
    else:
        lines.append("[applied] nothing to change.")
    return "\n".join(lines)
