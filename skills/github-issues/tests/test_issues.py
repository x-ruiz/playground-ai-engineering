"""Tests for issues.py (Spec 01 TC-002..TC-010); `run` is mocked, no network."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import issues  # noqa: E402

BRIEF = {
    "title": "Repo onboarder: central CI workflow repo",
    "type": "enhancement",
    "goal": "Onboarded repos reference shared workflows instead of copying them.",
    "context": "Spun out of PR #8.",
    "non_goals": ["Migrating existing repos"],
    "spec_impact": "New spec",
    "requirement_hints": ["Callers contain no copied job logic"],
}


def brief_file(d, **over):
    b = {**BRIEF, **over}
    b = {k: v for k, v in b.items() if v is not None}
    p = Path(d) / "brief.json"
    p.write_text(json.dumps(b))
    return str(p)


class IssuesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []

    def fake(self, responses):
        def run(cmd, stdin=None):
            self.calls.append((cmd, stdin))
            for key, val in responses.items():
                if key in " ".join(cmd):
                    if isinstance(val, Exception):
                        raise val
                    return val
            return ""
        return mock.patch.object(issues, "run", run)

    def test_tc002_dupes_ranked(self):
        listing = json.dumps([
            {"number": 1, "title": "Unrelated thing", "url": "u1", "body": ""},
            {"number": 2, "title": "Central CI workflow repo for onboarded repos", "url": "u2", "body": "shared workflows"},
        ])
        with self.fake({"issue list": listing}):
            res = issues.find_dupes("o/r", BRIEF)
        self.assertEqual(res[0]["number"], 2)

    def test_tc004_body_sections_in_order(self):
        body = issues.render_body({**BRIEF, "acceptance_hints": ["x"], "related": ["#1"]})
        heads = [l for l in body.splitlines() if l.startswith("## ")]
        self.assertEqual(heads, ["## Goal", "## Context", "## Non-Goals", "## Spec Impact",
                                 "## Requirement Hints", "## Acceptance Hints", "## Related"])

    def test_tc005_missing_goal_exit1_no_call(self):
        with self.fake({}):
            rc = issues.main(["create", "--repo", "o/r", "--bot", "claude",
                              "--brief", brief_file(self.tmp.name, goal=None)])
        self.assertEqual(rc, 1)
        self.assertEqual(self.calls, [])

    def test_repo_is_required(self):  # TC-001 (script side)
        self.assertEqual(issues.main(["create", "--bot", "claude", "--brief", "b.json"]), 1)

    def test_tc006_label_created_and_applied(self):
        with self.fake({"issue create": "https://github.com/o/r/issues/9\n"}):
            url = issues.create("o/r", "claude", BRIEF)
        cmds = [" ".join(c) for c, _ in self.calls]
        self.assertTrue(any("label create sdd" in c for c in cmds))
        self.assertIn("--label sdd", cmds[-1])
        self.assertIn("--label enhancement", cmds[-1])
        self.assertEqual(url, "https://github.com/o/r/issues/9")

    def test_label_failure_still_creates(self):
        with self.fake({"label create": issues.GhError("denied"), "issue create": "https://x/1"}):
            issues.create("o/r", "claude", BRIEF)
        self.assertNotIn("--label sdd", " ".join(self.calls[-1][0]))

    def test_tc007_writes_use_gh_bot(self):
        with self.fake({"issue create": "u"}):
            issues.create("o/r", "claude", BRIEF)
        self.assertTrue(all(c[0] == "gh-bot" for c, _ in self.calls))

    def test_tc008_bot_missing_exit2(self):
        with self.fake({"gh-bot": issues.GhError("gh-bot not found on PATH")}):
            rc = issues.main(["create", "--repo", "o/r", "--bot", "nope",
                              "--brief", brief_file(self.tmp.name)])
        self.assertEqual(rc, 2)

    def issue(self, **over):
        return json.dumps({"number": 5, "title": "T", "body": "## Goal\ng", "state": "OPEN",
                           "url": "https://x/5", "comments": [], **over})

    def test_tc009_pickup_brief(self):
        with self.fake({"issue view": self.issue()}):
            out = issues.pickup("o/r", 5, False)
        self.assertIn("## Goal", out)
        self.assertIn("Tracking Issue: #5", out)
        self.assertIn("Refs #5", out)

    def test_pickup_closed_needs_confirmation(self):
        with self.fake({"issue view": self.issue(state="CLOSED")}):
            with self.assertRaises(issues.UsageError):
                issues.pickup("o/r", 5, False)
            self.assertIn("Spec brief", issues.pickup("o/r", 5, True))

    def test_pickup_reports_existing_open_spec_pr(self):
        c = [{"body": issues.MARKER.format(url="https://x/pr/1")}]
        with self.fake({"issue view": self.issue(comments=c), "pr view": '{"state": "OPEN"}'}):
            self.assertIn("already has an open spec PR", issues.pickup("o/r", 5, False))

    def test_tc010_link_spec_idempotent(self):
        pr = "https://x/pr/1"
        with self.fake({"issue view": self.issue()}):
            self.assertTrue(issues.link_spec("o/r", "claude", 5, pr).startswith("linked"))
        c = [{"body": issues.MARKER.format(url=pr)}]
        with self.fake({"issue view": self.issue(comments=c)}):
            self.calls.clear()
            self.assertTrue(issues.link_spec("o/r", "claude", 5, pr).startswith("already"))
            self.assertFalse(any("issue comment" in " ".join(cmd) for cmd, _ in self.calls))


if __name__ == "__main__":
    unittest.main()
