#!/usr/bin/env python3
"""Install a built wheel without registry access and exercise its CLI."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import venv

ROOT = Path(__file__).resolve().parents[1]


def run(argv, cwd, expected=0):
    result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=60)
    if result.returncode != expected:
        raise RuntimeError(f"unexpected exit {result.returncode}, expected {expected}: {result.stderr}")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--version", required=True, help="Expected package and CLI version")
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        env = work / "venv"
        venv.EnvBuilder(with_pip=True).create(env)
        python = env / "bin" / "python"
        cli = env / "bin" / "lockvariantguard"
        run([str(python), "-m", "pip", "install", "--no-index", "--no-deps",
             "--disable-pip-version-check", str(wheel)], work)
        installed = run([str(python), "-c",
                         "import importlib.metadata as m; "
                         "print(m.version('lockvariantguard')); "
                         "print(m.requires('lockvariantguard') or [])"], work)
        if installed.strip().splitlines() != [args.version, "[]"]:
            raise RuntimeError("installed metadata/version/runtime dependencies mismatch")
        if run([str(cli), "--version"], work).strip() != args.version:
            raise RuntimeError("CLI version mismatch")
        if "baseline" not in run([str(cli), "--help"], work):
            raise RuntimeError("CLI help missing input contract")
        baseline = ROOT / "examples/baseline.json"
        run([str(cli), str(baseline), str(baseline)], work)
        if "missing" not in run([str(cli), str(baseline),
                                 str(ROOT / "examples/missing-linux.json"), "--json"], work, 1):
            raise RuntimeError("missing-variant smoke failed")
        if "versionless" not in run([str(cli), str(baseline),
                                     str(ROOT / "examples/versionless-linux.json"), "--json"], work, 1):
            raise RuntimeError("versionless-variant smoke failed")
        invalid = work / "invalid.json"
        invalid.write_text("not JSON", encoding="utf-8")
        run([str(cli), str(baseline), str(invalid)], work, 2)
        print("Wheel installation PASS: clean environment, zero runtime dependencies, help/version and exits 0/1/2.")


if __name__ == "__main__":
    main()
