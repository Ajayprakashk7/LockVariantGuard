# Contributing

Issues and small pull requests are welcome once the repository is published. Please describe expected and actual behavior, npm and Python versions, and a minimal sanitized pair of lockfiles.

Do not include credentials, private registry URLs, internal paths, proprietary code, or personal data. Prefer synthetic fixtures. Existing lockfiles can reveal package names and registry URLs; review and redact before sharing.

Run the offline tests:

```sh
python3 -m unittest discover -s tests -v
```

Add a regression test for every bug fix. Keep exit codes and JSON schema backward compatible within the current major schema. Favor meaningful, bounded, reproducible findings over adding speculative checks. Do not add dependencies or network access without an explicit design discussion. Never claim multi-platform installability based on a passing static check.

High-value work: evaluate against sanitized public before/after diffs, test more npm layouts and Python versions, clarify workspace semantics, and gather authentic feedback. Do not add synthetic popularity metrics or solicitation spam.

## Build and verify the distribution

Use a trusted build environment. The project declares its build backend in `pyproject.toml` (setuptools 77+); it is not a runtime dependency.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install build
python -m build --sdist --wheel
python scripts/smoke-install.py dist/lockvariantguard-0.2.0-py3-none-any.whl --version 0.2.0
```

The smoke test creates a temporary fresh environment, installs the wheel with `--no-index --no-deps`, checks its metadata and version, and runs the installed command from outside the source tree with documented exit codes. For an offline build, preinstall a trusted compatible `build` and setuptools and use `python -m build --no-isolation --sdist --wheel`. Build commands reproduce the distributions but do not imply byte-identical archives across toolchain versions. Do not publish to a package registry without maintainer authorization.
