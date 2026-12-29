"""Run the exact copied workflow shell against synthetic local PR merge commits."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / "examples/github-actions.yml"
RUN = textwrap.dedent(WORKFLOW.read_text().split("        run: |\n", 1)[1])
BASE = (ROOT / "examples/baseline.json").read_bytes()
MISSING = (ROOT / "examples/missing-linux.json").read_bytes()
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "project"
        self.repo.mkdir()
        self.git("init", "-qb", "main")
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                           ("core.hooksPath", "/dev/null"), ("commit.gpgsign", "false")):
            self.git("config", key, value)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       env=ENV, stderr=subprocess.DEVNULL).decode().strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message, "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def create_merge(self, before=BASE, after=BASE, symlink=False, oversized=False):
        lock = self.repo / "package-lock.json"
        if before is not None:
            lock.write_bytes(before)
        base = self.commit("base")
        self.git("checkout", "-qb", "pr")
        if lock.exists():
            lock.unlink()
        if symlink:
            lock.symlink_to("target.json")
            (self.repo / "target.json").write_bytes(BASE)
        elif oversized:
            with lock.open("wb") as handle:
                handle.truncate(64 * 1024 * 1024 + 1)
        elif after is not None:
            lock.write_bytes(after)
        head = self.commit("proposed")
        self.git("checkout", "-q", "main")
        self.git("merge", "--no-ff", "-qm", "merge", "pr")
        return dict(BASE_SHA=base, HEAD_SHA=head, MERGE_SHA=self.git("rev-parse", "HEAD"))

    def run_workflow(self, revisions, expected, **changes):
        env = dict(ENV, PROJECT_DIR=str(self.repo), GUARD_DIR=str(ROOT),
                   LOCKFILE="package-lock.json", **revisions)
        env.update(changes)
        result = subprocess.run(["bash", "-c", RUN], cwd=self.repo, env=env,
                                text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, expected, (result.stdout, result.stderr))
        return result.stdout + result.stderr

    def test_pass_uses_committed_blobs_not_working_tree(self):
        revisions = self.create_merge()
        (self.repo / "package-lock.json").write_bytes(b"not JSON")
        self.assertIn("no supported regressions", self.run_workflow(revisions, 0))

    def test_regression_blocks_without_leaking_details(self):
        revisions = self.create_merge(after=MISSING)
        result = self.run_workflow(revisions, 1)
        self.assertIn("supported regression detected", result)
        self.assertNotIn("engine-linux", result)

    def test_malformed_blocks(self):
        self.assertIn("analysis failed", self.run_workflow(self.create_merge(after=b"not JSON"), 2))

    def test_missing_baseline_blocks(self):
        self.assertIn("missing or is not", self.run_workflow(self.create_merge(before=None), 2))

    def test_deleted_candidate_blocks(self):
        self.assertIn("missing or is not", self.run_workflow(self.create_merge(after=None), 2))

    def test_candidate_symlink_blocks(self):
        self.assertIn("missing or is not", self.run_workflow(self.create_merge(symlink=True), 2))

    def test_size_limit_blocks_before_extraction(self):
        self.assertIn("exceeds supported size", self.run_workflow(self.create_merge(oversized=True), 2))

    def test_wrong_event_parents_block(self):
        revisions = self.create_merge()
        self.assertIn("do not match", self.run_workflow(revisions, 2, BASE_SHA=revisions["HEAD_SHA"]))

    def test_invalid_sha_blocks(self):
        self.assertIn("invalid event commit", self.run_workflow(self.create_merge(), 2, HEAD_SHA="main"))

    def test_path_mismatch_blocks(self):
        self.assertIn("missing or is not", self.run_workflow(self.create_merge(), 2,
                                                            LOCKFILE="other/package-lock.json"))

    def test_workflow_policy(self):
        text = WORKFLOW.read_text()
        self.assertIn("  pull_request:", text)
        self.assertNotIn("pull_request_target:", text)
        self.assertNotIn("continue-on-error:", text)
        self.assertIn("contents: read", text)
        self.assertEqual(text.count("persist-credentials: false"), 2)
        self.assertIn("ref: fb09d8465a7beaa4561406ec3fd07a5b2e84c496", text)


if __name__ == "__main__":
    unittest.main()
