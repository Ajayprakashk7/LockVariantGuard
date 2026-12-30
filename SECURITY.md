# Security and privacy

LockVariantGuard is a read-only static inspection tool, not a security scanner, installability proof, or trust/signature verifier. It executes neither package scripts nor npm commands. It requires no network, API key, or package-manager credentials.

Input files may contain confidential names, registry references, dependency specs, paths, and other sensitive metadata. Findings, terminal logs, and JSON can contain input-derived text. Malformed-input diagnostics identify the baseline/candidate and problem class rather than echoing raw keys, paths or values. Do not share actual lockfiles, paths, findings, stack traces, or CI logs publicly without reviewing and sanitizing them. Prefer synthetic examples. The README's Git example uses a private temporary file and cleans it up.

The reader verifies stable opened-file size and timestamps before accepting bytes. A changed input fails closed; trusted paths and committed blobs are still recommended, and this is not an atomic snapshot across two files. Inputs are limited to regular files of up to 64 MiB, 200,000 packages and 500,000 optional edges each, package paths of 4,096 characters and 128 separators, inspected metadata fields of 8,192 characters, and 256 entries per platform list. Compact JSON findings are limited to 16 MiB; overflow fails without a partial success report. Limits are defensive, not an OS memory/CPU sandbox. Do not run against arbitrary untrusted paths or give elevated privileges. The parser rejects duplicate keys and unsupported lockfile versions; this does not establish authenticity or fully defend against every malicious input.

## Reporting

Use the repository's private vulnerability-reporting feature if enabled. Otherwise request a private contact method without exposing exploit details, credentials, private lockfiles or organizational identifiers in an issue. Include a minimal synthetic reproduction and version information. This early project does not promise a response SLA or a bug bounty.

## Consumer CI

The example uses an immutable guard commit and separately checked-out PR merge commit, read-only GitHub token permissions, no credential persistence, and no execution of candidate code. It rejects missing, oversized or nonregular committed lockfile entries and mismatched event parents. Findings are captured privately and only the result category is printed; local detailed reports are still sensitive. Do not switch the workflow to `pull_request_target`, execute a PR-controlled guard script, weaken error handling, or pass tokens into the analyzer. Initial missing baselines fail closed rather than allowing the check to be bypassed. A PR-editable workflow is not itself a tamper-proof policy; protect workflow and contract changes with trusted review or a centrally governed required workflow/ruleset.
