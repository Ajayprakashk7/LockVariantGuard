import json
import os
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from lockvariantguard import compare, parse_lock, LockError

ROOT = Path(__file__).resolve().parents[1]
OWNER = "node_modules/engine"
LINUX = "node_modules/@demo/engine-linux-x64"
MAC = "node_modules/@demo/engine-darwin-arm64"
LINUX_SPEC = "@demo/engine-linux-x64"

def fixture():
    return {"lockfileVersion": 3, "packages": {
        "": {"name": "demo"},
        OWNER: {"version": "1.2.3", "optionalDependencies": {
            LINUX_SPEC: "1.2.3", "@demo/engine-darwin-arm64": "1.2.3"}},
        LINUX: {"version": "1.2.3", "optional": True, "os": ["linux"], "cpu": ["x64"], "libc": ["glibc"]},
        MAC: {"version": "1.2.3", "optional": True, "os": ["darwin"], "cpu": ["arm64"]},
    }}

def audit(before, after):
    return compare(parse_lock(json.dumps(before)), parse_lock(json.dumps(after)))

class GuardTests(unittest.TestCase):
    def test_missing_linux(self):
        before = fixture(); after = deepcopy(before); del after["packages"][LINUX]
        findings = audit(before, after)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["kind"], "missing")
        self.assertEqual(findings[0]["dependency"], LINUX_SPEC)

    def test_placeholder(self):
        before = fixture(); after = deepcopy(before)
        after["packages"][LINUX].pop("version")
        self.assertEqual(audit(before, after)[0]["kind"], "versionless")

    def test_unchanged(self):
        self.assertEqual(audit(fixture(), fixture()), [])

    def test_nonplatform_package(self):
        before = fixture(); before["packages"][LINUX].pop("os"); before["packages"][LINUX].pop("cpu"); before["packages"][LINUX].pop("libc")
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_baseline_placeholder(self):
        before = fixture(); before["packages"][LINUX].pop("version")
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_owner_removed(self):
        before = fixture(); after = deepcopy(before)
        del after["packages"][OWNER]; del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_owner_upgraded(self):
        before = fixture(); after = deepcopy(before)
        after["packages"][OWNER]["version"] = "2.0.0"; del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_edge_removed(self):
        before = fixture(); after = deepcopy(before)
        del after["packages"][OWNER]["optionalDependencies"][LINUX_SPEC]; del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_edge_changed(self):
        before = fixture(); after = deepcopy(before)
        after["packages"][OWNER]["optionalDependencies"][LINUX_SPEC] = "2.0.0"; del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_relocated_variant(self):
        before = fixture(); after = deepcopy(before)
        after["packages"][OWNER + "/" + LINUX] = after["packages"].pop(LINUX)
        self.assertEqual(audit(before, after), [])

    def test_nested_scoped_owner(self):
        before = fixture()
        owner = "node_modules/a/node_modules/@scope/owner"
        before["packages"][owner] = before["packages"].pop(OWNER)
        target = "node_modules/a/" + LINUX
        before["packages"][target] = before["packages"].pop(LINUX)
        after = deepcopy(before); del after["packages"][target]
        self.assertEqual(audit(before, after)[0]["baseline_path"], target)

    def test_nested_shadowing(self):
        before = fixture(); after = deepcopy(before)
        after["packages"][OWNER + "/" + LINUX] = {"optional": True}
        self.assertEqual(audit(before, after)[0]["kind"], "versionless")

    def test_multiple_owners_reported(self):
        before = fixture(); before["packages"]["node_modules/other"] = deepcopy(before["packages"][OWNER])
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(len(audit(before, after)), 2)

    def test_root_direct_edge(self):
        before = fixture()
        before["packages"][""]["optionalDependencies"] = {LINUX_SPEC: "1.2.3"}
        del before["packages"][OWNER]
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(audit(before, after)[0]["owner_path"], "")

    def test_usable_new_version(self):
        before = fixture(); after = deepcopy(before)
        after["packages"][LINUX]["version"] = "1.2.4"
        self.assertEqual(audit(before, after), [])

    def test_link_out_of_scope(self):
        before = fixture(); after = deepcopy(before)
        after["packages"][LINUX] = {"link": True, "resolved": "workspace/pkg"}
        self.assertEqual(audit(before, after), [])

    def test_workspace_owner_out_of_scope(self):
        before = fixture(); before["packages"]["workspace/pkg"] = before["packages"].pop(OWNER)
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_bundled_target_out_of_scope(self):
        before = fixture(); before["packages"][LINUX]["inBundle"] = True
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_libc_only_platform(self):
        before = fixture()
        del before["packages"][LINUX]["os"]; del before["packages"][LINUX]["cpu"]
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(audit(before, after)[0]["platform"], {"libc": ["glibc"]})

    def test_deterministic_order(self):
        before = fixture(); after = deepcopy(before)
        del after["packages"][LINUX]; del after["packages"][MAC]
        reversed_before = deepcopy(before)
        reversed_before["packages"] = dict(reversed(list(before["packages"].items())))
        self.assertEqual(audit(before, after), audit(reversed_before, after))
        self.assertEqual(len(audit(before, after)), 2)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO test requires mkfifo")
    def test_fifo_does_not_hang(self):
        with tempfile.TemporaryDirectory() as temp:
            fifo = Path(temp) / "fifo"
            os.mkfifo(fifo)
            path = Path(temp) / "lock.json"; path.write_text(json.dumps(fixture()), encoding="utf-8")
            result = subprocess.run([sys.executable, str(ROOT / "lockvariantguard.py"), str(fifo), str(path)],
                                    capture_output=True, timeout=3)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"regular file", result.stderr)

    def test_bounded_file(self):
        from lockvariantguard import MAX_BYTES
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "large"
            with path.open("wb") as f:
                f.truncate(MAX_BYTES + 1)
            result = subprocess.run([sys.executable, str(ROOT / "lockvariantguard.py"), str(path), str(path)],
                                    capture_output=True, timeout=3)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"64 MiB", result.stderr)

    def test_utf8_bom_and_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "lock"
            path.write_text(json.dumps(fixture()), encoding="utf-8-sig")
            cmd = [sys.executable, str(ROOT / "lockvariantguard.py"), str(path), str(path)]
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            path.write_bytes(b"\xff")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)

    def test_v2(self):
        before = fixture(); before["lockfileVersion"] = 2
        after = deepcopy(before); del after["packages"][LINUX]
        self.assertEqual(len(audit(before, after)), 1)

    def test_bad_input(self):
        for raw in ("{}", "null", '{"lockfileVersion":1,"packages":{}}', '{"lockfileVersion":3,"packages":[]}', '{"lockfileVersion":3,"packages":{"":42}}',
                    '{"lockfileVersion":3,"packages":{"":{},"":{}}}', '{"lockfileVersion":3,"packages":{"":{"optionalDependencies":[]}}}',
                    '{"lockfileVersion":3,"packages":{"":{"os":"linux"}}}', '{"lockfileVersion":3,"packages":{"":{"version":7}}}'):
            with self.subTest(raw=raw), self.assertRaises(LockError):
                parse_lock(raw)

    def test_nonstandard_json(self):
        with self.assertRaises(LockError):
            parse_lock('{"lockfileVersion":3,"packages":{"": {"other":NaN}}}')

    def test_cli(self):
        before = fixture(); after = deepcopy(before); del after["packages"][LINUX]
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / n for n in ("base.json", "proposed.json")]
            paths[0].write_text(json.dumps(before), encoding="utf-8")
            paths[1].write_text(json.dumps(after), encoding="utf-8")
            cmd = [sys.executable, str(ROOT / "lockvariantguard.py"), str(paths[0]), str(paths[1]), "--json"]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(json.loads(result.stdout)["findings"][0]["kind"], "missing")
            paths[1].write_text(json.dumps(before), encoding="utf-8")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            paths[1].write_text("bad", encoding="utf-8")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)

if __name__ == "__main__":
    unittest.main()
