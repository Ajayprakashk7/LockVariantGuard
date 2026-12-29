# Security and privacy

LockVariantGuard is a read-only static inspection tool, not a security scanner, installability proof, or trust/signature verifier. It executes neither package scripts nor npm commands. It requires no network, API key, or package-manager credentials.

Input files may contain confidential names, registry references, dependency specs, paths, and other sensitive metadata. Diagnostic output (including malformed-input errors), terminal logs, and JSON can contain input-derived text. Do not share actual lockfiles, paths, findings, stack traces, or CI logs publicly without reviewing and sanitizing them. Prefer synthetic examples. The README's Git example uses a private temporary file and cleans it up.

Inputs are limited to regular files of up to 64 MiB. Do not run against arbitrary untrusted paths or give elevated privileges. The parser rejects duplicate keys and unsupported lockfile versions; this does not establish authenticity or fully defend against every malicious input.

## Reporting

Once this repository is published, use its private vulnerability-reporting feature if enabled. Otherwise request a private contact method without exposing exploit details, credentials, private lockfiles or organizational identifiers in an issue. Include a minimal synthetic reproduction and version information. This early project does not promise a response SLA or a bug bounty.
