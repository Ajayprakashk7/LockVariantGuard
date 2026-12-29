# LockVariantGuard

**Catch missing npm platform variants before a lockfile change reaches another developer or CI.**

npm users have reported that optional native bindings disappear from a lockfile when it is regenerated on a different platform, or are retained without a version. A Linux runner may then be missing a package after an apparently successful Mac installation. LockVariantGuard compares a proposed lockfile to a baseline and reports regressions in a deliberately narrow case, without contacting a registry or running npm.

## Try it

Requirements: Python 3.10 or newer on a POSIX system such as macOS or Linux (standard library only at runtime). Windows is not supported/tested. No API key, telemetry, or network access is needed to analyze lockfiles.

```sh
python3 lockvariantguard.py examples/baseline.json examples/missing-linux.json
```

Expected: exit status 1; one missing Linux variant, associated with its unchanged optional dependency edge.

```sh
python3 lockvariantguard.py examples/baseline.json examples/baseline.json
python3 lockvariantguard.py examples/baseline.json examples/versionless-linux.json --json
python3 -m unittest discover -s tests -v
```

To use on your own branch, run the script from its directory (or use its absolute path), passing two regular files:

```sh
(
  umask 077
  baseline=$(mktemp) || exit 2
  trap 'rm -f "$baseline"' EXIT
  git show origin/main:package-lock.json > "$baseline" || exit 2
  python3 /path/to/lockvariantguard.py "$baseline" /path/to/project/package-lock.json
)
```

Choose a baseline you know is valid. The example is synthetic, not an actual package installation. No npm install is performed.

## Install the CLI

From a trusted local checkout:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
lockvariantguard --help
lockvariantguard --version
lockvariantguard examples/baseline.json examples/missing-linux.json
```

This installs the distribution and its console command. It may download the setuptools build backend, but the resulting package has **zero runtime dependencies**. No PyPI release is implied. If you have a trusted, verified wheel, install it without registry access:

```sh
python -m pip install --no-index --no-deps /path/to/lockvariantguard-0.2.0-py3-none-any.whl
```

The original `python3 lockvariantguard.py baseline.json candidate.json` and `python3 -m lockvariantguard baseline.json candidate.json` entry points continue to work.

## GitHub Actions: check pull requests

Copy [examples/github-actions.yml](examples/github-actions.yml) to
`.github/workflows/lockvariantguard.yml` in your npm repository. Leave the guard repository/revision pinned to a reviewed commit; the example uses the already-published v0.1.1 detection engine (identical to v0.2.0 apart from packaging/version). Update the immutable SHA only after reviewing the new release. Set `LOCKFILE` to your repository-relative path if it is not `package-lock.json`.

The workflow checks the exact GitHub-generated PR merge result against the event's base commit. It verifies both merge parents, requires an existing regular lockfile at both revisions, and reads committed blobs rather than potentially dirty workspace files. Regression (exit 1) and input/tool/identity failures (exit 2) both fail the job; it never silently substitutes a different baseline. A missing initial lockfile requires establishing a reviewed baseline before enabling this as a required check.

It runs on `pull_request`, not `pull_request_target`, does not run npm or PR code, does not persist checkout credentials, and keeps detailed findings off shared CI logs. Run the CLI locally against the same revisions for details. Add the job as a required status check in your existing branch-protection policy if desired; the example does not configure that policy for you. A required status alone is not tamper-proof if a PR can edit the workflow or its contract; require trusted review of workflow and lockfile-policy changes, or enforce the check through a protected centralized workflow/ruleset. GitHub does not create an executable PR merge result for conflicted PRs; resolve conflicts before relying on the check. Installation and other platform checks still belong in your normal matrix.

For local reproduction (replace the two full revisions with the event base and merge commit):

```sh
(
  umask 077
  tmp=$(mktemp -d) || exit 2
  trap 'rm -rf "$tmp"' EXIT
  git show BASE_FULL_SHA:package-lock.json > "$tmp/baseline.json" || exit 2
  git show MERGE_FULL_SHA:package-lock.json > "$tmp/candidate.json" || exit 2
  lockvariantguard "$tmp/baseline.json" "$tmp/candidate.json"
)
```

## Output contract

- **0**: no regressions found within supported scope. This does NOT certify completeness or installability.
- **1**: at least one baseline optional edge lost a previously versioned platform-restricted package, or now resolves to a different package identity; the edge's owner version, installed path, actual package name and dependency spec did not change.
- **2**: unreadable, unsupported, oversized (>64 MiB), malformed input or analysis/output limit breach; never treat this as pass.

With `--json`, standard output is a JSON object containing `schema_version: 1` and a stable `findings` array. A finding includes owner package path (empty string for root), optional dependency name/spec, previous path/version/platform metadata, proposed path (or null), and kind (`missing`, `versionless`, or `identity-mismatch`). Identity-mismatch findings additionally identify the prior and current actual package names. Invalid inputs report errors on stderr. Treat output as potentially sensitive (including dependency specs, package names, and paths); see [SECURITY.md](SECURITY.md) before sharing.

## What it compares

- npm lockfile versions 2 and 3, using the `packages` map.
- Root and standard nested `node_modules` package owners; scoped packages supported.
- Exact unchanged owner version, actual package name and optional dependency specification, or root with unchanged optional specification.
- The nearest package location using a physical npm nested/hoisted path search.
- A baseline entry with a nonempty version and at least one of `os`, `cpu`, `libc`; catches missing or versionless candidate entries and replacement by a different actual package name. npm alias identity uses the package entry's `name` (if present), otherwise the installation folder name.
- If a versioned candidate is relocated from hoisted to nested, it is not called missing.
- Legitimately removed or modified optional edges, upgraded owners or retargeted owner aliases are not flagged.

## Why another tool?

This addresses a *change-review* problem, not installation or repair. Unlike broad lockfile security policies, this check uses the prior lockfile as evidence and highlights which previously versioned variant an unchanged edge lost. Existing npm fixes, fresh lockfile generation, and multi-platform CI are still essential. See [research notes](docs/RESEARCH.md) for concrete issue reports and alternatives.

## Limitations

This is an early MVP. A baseline can already be incomplete. Newly added dependency edges, upgraded or moved owner packages, workspace/link/bundled owners and targets, Yarn/pnpm formats, optional peers not declared in optionalDependencies, other malformed-but-versioned resolutions, semver correctness, integrity verification, and platform metadata drift are outside the detection contract. Version presence is not proof that a publishable artifact exists. Intentional platform restriction changes can warrant a flagged exception. A zero result cannot replace an actual test matrix. This tool does not modify files, run npm, use network, or fix npm. Inputs and findings are bounded; see [SECURITY.md](SECURITY.md). Python 3.14.3 was tested on macOS, and published v0.1.1 CI qualified the existing macOS/Linux matrix. The new workflow is exercised against local synthetic Git merges; hosted consumer-repository execution and Windows are not certified.

If a finding is unexpected, inspect the PR diff and supported platforms first; verify the npm version and regenerate a lockfile with the intended npm workflow if appropriate, then run CI on the affected platform. Never blindly patch a lockfile or delete work based on this report.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licensed.
