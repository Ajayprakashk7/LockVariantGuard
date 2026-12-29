# Changelog

## 0.2.0

- Add installable Python distribution with a console command, dynamic single-source version and zero runtime dependencies.
- Provide a copy-ready, commit-pinned GitHub Actions consumer workflow that compares the exact PR merge result to its verified base, fails closed and suppresses sensitive details in CI.
- Add synthetic Git merge integration tests and a clean-wheel-install smoke test; document wheel/sdist builds and offline installation.

## 0.1.1

- Compare npm aliases by actual package name as well as installation folder and version. A retargeted owner is no longer treated as unchanged. A versioned target with a different actual package name is reported as `identity-mismatch`.
- Fail on malformed inspected alias and link/bundle flags.
- Bound package/edge/path/field complexity and amplified findings output.
- Avoid echoing raw malformed JSON keys and local input filenames in error diagnostics; regular findings remain sensitive.
- Extend regression fixtures, including npm v2/v3, aliases, resource and privacy paths.

## 0.1.0

Initial optional platform variant missing/versionless detector.
