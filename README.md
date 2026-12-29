# LockVariantGuard

**Catch missing npm platform variants before a lockfile change reaches another developer or CI.**

npm users have reported that optional native bindings disappear from a lockfile when it is regenerated on a different platform, or are retained without a version. A Linux runner may then be missing a package after an apparently successful Mac installation. LockVariantGuard compares a proposed lockfile to a baseline and reports regressions in a deliberately narrow case, without contacting a registry or running npm.

## Try it

Requirements: Python 3.10 or newer on a POSIX system such as macOS or Linux (standard library only). No install step, API key, telemetry, or network access.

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

This is an early MVP. A baseline can already be incomplete. Newly added dependency edges, upgraded or moved owner packages, workspace/link/bundled owners and targets, Yarn/pnpm formats, optional peers not declared in optionalDependencies, other malformed-but-versioned resolutions, semver correctness, integrity verification, and platform metadata drift are outside the detection contract. Version presence is not proof that a publishable artifact exists. Intentional platform restriction changes can warrant a flagged exception. A zero result cannot replace an actual test matrix. This tool does not modify files, run npm, use network, or fix npm. Inputs and findings are bounded; see [SECURITY.md](SECURITY.md). Python 3.14.3 was tested on macOS; other runtimes/OSes need verification.

If a finding is unexpected, inspect the PR diff and supported platforms first; verify the npm version and regenerate a lockfile with the intended npm workflow if appropriate, then run CI on the affected platform. Never blindly patch a lockfile or delete work based on this report.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licensed.
