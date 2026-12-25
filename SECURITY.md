# Security Policy

## Reporting

Please report vulnerabilities privately via GitHub Security Advisories:
<https://github.com/OmiOmi0716/cauculative-constitution/security/advisories/new>

Do not open a public issue for an unpatched vulnerability, and never include
real credentials or private data in a report — a synthetic reproduction is
enough.

## Scope notes

- This is a research prototype. The audit engine must fail closed: crashes,
  path traversal, silent skips, and NaN/invalid-input wash-through are treated
  as security bugs, not cosmetic ones.
- Detectors flag behaviour for review only; they are not an enforcement or
  punishment system, and bypassing a flag is a detection gap to report, not
  proof of safety.
- Benchmark and blind-test status is stated honestly in the README;
  `NOT_RUN` means not executed, not passed.

## Automated checks

- CI (`.github/workflows/ci.yml`): unit tests on Python 3.11/3.12/3.13,
  demo smoke, clean-tree check, installed-package smoke. Least-privilege
  `permissions: contents: read`.
- Dependabot (`.github/dependabot.yml`): weekly GitHub Actions and pip
  update proposals.
- OpenSSF Scorecard (`.github/workflows/scorecard.yml`): weekly scan,
  results kept in the workflow run (`publish_results: false`). A score is a
  checklist prompt, not a safety proof; known gaps are read, not hidden.
- Docs link check (`.github/workflows/docs-quality.yml`): weekly plus on
  documentation changes; external-link failures are reported, and the
  literature table marks unverified/404 entries explicitly rather than
  silently rewriting them.
