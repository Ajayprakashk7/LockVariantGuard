# Contributing

Issues and small pull requests are welcome once the repository is published. Please describe expected and actual behavior, npm and Python versions, and a minimal sanitized pair of lockfiles.

Do not include credentials, private registry URLs, internal paths, proprietary code, or personal data. Prefer synthetic fixtures. Existing lockfiles can reveal package names and registry URLs; review and redact before sharing.

Run the offline tests:

```sh
python3 -m unittest discover -s tests -v
```

Add a regression test for every bug fix. Keep exit codes and JSON schema backward compatible within the current major schema. Favor meaningful, bounded, reproducible findings over adding speculative checks. Do not add dependencies or network access without an explicit design discussion. Never claim multi-platform installability based on a passing static check.

High-value work: evaluate against sanitized public before/after diffs, test more npm layouts and Python versions, clarify workspace semantics, and gather authentic feedback. Do not add synthetic popularity metrics or solicitation spam.
