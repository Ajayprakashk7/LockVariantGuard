# Problem validation and positioning
Research check: 2026-12-30 IST.

## Primary evidence

- [npm/cli #4828](https://github.com/npm/cli/issues/4828) documents omitted platform-specific optional dependencies after reinstalling with an existing node_modules folder, notably SWC. Affected lockfiles can fail on another platform.
- [npm/cli #7961](https://github.com/npm/cli/issues/7961) documents OS/CPU entries being pruned, including Rollup, when lockfile generation runs on one architecture.
- [npm/cli #8320](https://github.com/npm/cli/issues/8320) reports a missing Rollup Linux binary in CI.
- [npm/cli #9342](https://github.com/npm/cli/issues/9342) reports versionless entries for platform variants with non-default registry behavior.
- [Nx #34194](https://github.com/nrwl/nx/issues/34194) reports analogous missing Rspack bindings across Windows and Linux; a participant reports successful resolution with a newer npm. Some historical cases are fixed in newer versions. No claim that all current npm versions exhibit this bug.
- [npm lockfile spec](https://docs.npmjs.com/cli/configuring-npm/package-lock-json/): versioned package data, package paths and OS/CPU metadata; versionless entries can be legitimate in some cases, so only a previously versioned, platform-restricted unchanged optional edge is assessed.
- [npm package.json docs](https://docs.npmjs.com/cli/configuring-npm/package-json/): OS/CPU/libc constraints.

## Alternatives

- [lockfile-lint](https://www.npmjs.com/package/lockfile-lint) exposes dependency-source and integrity policy checks. Its documented goal is different from baseline-vs-candidate regression detection.
- [pnpm supported architectures](https://pnpm.io/settings#supportedarchitectures) provides cross-platform install configuration for projects choosing pnpm; migration is a bigger intervention than a read-only npm PR check.
- Update npm and regenerate the lockfile with the appropriate workflow. This fixes some root causes but doesn't replace PR review of legacy or custom-registry lockfiles. Multi-platform npm CI tests final install behavior with greater confidence.
- Manual Git diff inspection requires following package ownership and hoisting; this guard automates the narrow comparison.

Search found concrete user pain and distinct positioning, but did not establish universal novelty, current adoption demand, or exhaustive competitor absence. The approach has not been validated with affected maintainers (no external contact occurred).

## Design choice

1. Broad single-lockfile scanner: catches more cases but cannot infer which optional dependencies are expected without registry/platform assumptions.
2. Lockfile repairer: risky because versions, resolution, integrity and package-manager semantics require authoritative data.
3. Conservative baseline comparison (chosen): no registry or mutation, precise evidence of loss in stable optional edges; deliberately misses some real problems. This is complementary to install checks.

No real package was downloaded or executed. Examples are synthetic and deliberately resemble the structural failure reports, not a live npm defect reproduction.
