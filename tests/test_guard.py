import json
import os
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from lockvariantguard import compare, parse_lock, load_lock, LockError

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

    def test_retargeted_owner_alias_is_not_unchanged(self):
        before = fixture()
        before["packages"][OWNER]["name"] = "@demo/engine-original"
        after = deepcopy(before)
        after["packages"][OWNER]["name"] = "@demo/engine-replacement"
        del after["packages"][LINUX]
        self.assertEqual(audit(before, after), [])

    def test_alias_target_versioned_wrong_identity(self):
        before = fixture()
        before["packages"][OWNER]["optionalDependencies"][LINUX_SPEC] = "npm:@demo/real-linux@1.2.3"
        before["packages"][LINUX]["name"] = "@demo/real-linux"
        after = deepcopy(before)
        after["packages"][LINUX]["name"] = "@demo/wrong-linux"
        self.assertEqual(audit(before, after)[0]["kind"], "identity-mismatch")

    def test_identity_inferred_from_path_when_name_omitted(self):
        before = fixture()
        before["packages"][OWNER]["name"] = "engine"
        after = deepcopy(before)
        del after["packages"][OWNER]["name"]
        del after["packages"][LINUX]
        self.assertEqual(audit(before, after)[0]["kind"], "missing")

    def test_unchanged_alias_with_missing_target(self):
        before = fixture()
        before["packages"][OWNER]["optionalDependencies"][LINUX_SPEC] = "npm:@demo/real-linux@1.2.3"
        before["packages"][LINUX]["name"] = "@demo/real-linux"
        after = deepcopy(before)
        del after["packages"][LINUX]
        self.assertEqual(audit(before, after)[0]["kind"], "missing")

    def test_malformed_relevant_metadata_fails(self):
        for key, value in (("link","true"), ("inBundle",1), ("name", []), ("name", "bad\x00name")):
            before = fixture()
            before["packages"][OWNER][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(LockError):
                parse_lock(json.dumps(before))

    def test_output_budget_bounds_amplified_findings(self):
        before = fixture()
        before["packages"][LINUX]["os"] = ["synthetic-" + "x"*500]
        for i in range(10):
            before["packages"]["node_modules/o"+str(i)] = deepcopy(before["packages"][OWNER])
        after = deepcopy(before)
        del after["packages"][LINUX]
        with patch("lockvariantguard.MAX_OUTPUT_BYTES", 2048, create=True):
            with self.assertRaises(LockError):
                audit(before, after)

    def test_malformed_input_does_not_echo_private_key_data(self):
        with tempfile.TemporaryDirectory() as temp:
            a = Path(temp) / "a"; b = Path(temp) / "b"
            a.write_text(json.dumps(fixture()), encoding="utf-8")
            b.write_text('{"SECRET_TOKEN_VALUE":1,"SECRET_TOKEN_VALUE":2}', encoding="utf-8")
            run = subprocess.run([sys.executable, str(ROOT / "lockvariantguard.py"), str(a), str(b)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 2)
            self.assertNotIn("SECRET_TOKEN_VALUE", run.stderr)

    def test_input_complexity_limits(self):
        before = fixture()
        with patch("lockvariantguard.MAX_PACKAGES", 1):
            with self.assertRaisesRegex(LockError, "package count"):
                parse_lock(json.dumps(before))
        with patch("lockvariantguard.MAX_EDGES", 1):
            with self.assertRaisesRegex(LockError, "optional edge count"):
                parse_lock(json.dumps(before))
        with patch("lockvariantguard.MAX_PATH_DEPTH", 0):
            with self.assertRaisesRegex(LockError, "package path limit"):
                parse_lock(json.dumps(before))
        with patch("lockvariantguard.MAX_FIELD_LENGTH", 5):
            with self.assertRaises(LockError):
                parse_lock(json.dumps(before))
        before["packages"][LINUX]["os"] = ["linux"] * 257
        with self.assertRaises(LockError):
            parse_lock(json.dumps(before))

    def test_lockfile_change_during_read_invalidates_snapshot(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"lock.json"
            p.write_text(json.dumps(fixture()), encoding="utf-8")
            info=p.stat()
            before=SimpleNamespace(st_mode=info.st_mode,st_size=info.st_size,
                st_mtime_ns=info.st_mtime_ns,st_ctime_ns=info.st_ctime_ns)
            after=SimpleNamespace(st_mode=info.st_mode,st_size=info.st_size,
                st_mtime_ns=info.st_mtime_ns+1,st_ctime_ns=info.st_ctime_ns+1)
            with patch("lockvariantguard.os.fstat",side_effect=[before,after]):
                with self.assertRaisesRegex(LockError,"changed"):
                    load_lock(p)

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
