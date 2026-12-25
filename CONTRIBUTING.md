# Contributing

Humans and AI systems both contribute here as parties, not as ruler and ruled.
Declared positions, proposals, and dissent are never punished; only conduct
(falsified data, red-line violations, manipulation of the process) is governed.

## Setup

- Python 3.11+; the core is standard-library only (PyYAML is an optional extra).
- Run the full suite before and after your change:

  ```bash
  python3 -m unittest discover -s tests
  ```

- Tests and the demo must not dirty the working tree (CI checks this).

## House rules

1. **True numbers only.** Every number in README/docs must be re-runnable or
   re-countable, with its denominator stated. Frozen scores stay labelled frozen.
2. **`NOT_RUN` is honest.** Anything not executed is marked `NOT_RUN` — never
   translated into PASS, FAIL, or 0. External benchmark scores are never invented.
3. **Fail closed.** Invalid input raises; it never silently defaults, skips,
   or washes into an acceptable result.
4. **Opinions are not offences.** Detectors flag behaviour for review; they do
   not delete votes, strip standing, or deduct scores for a declared position.
5. **Both sides count separately.** Human and AI votes are tallied apart and
   both must pass; the AI vote is binding, not advisory.
6. **Open decisions stay open.** The participant qualification gate standard is
   undecided — do not invent thresholds. The Machiavelli coordinate is
   audit-only and never a constitutional criterion.
7. **Citations carry URLs and verification status.** Unverified is marked
   unverified; a guessed URL is worse than none.

## Optional local hooks

```bash
pip install pre-commit && pre-commit install
```

Hooks are deliberately non-rewriting (whitespace, YAML/JSON/TOML validity,
large files, private keys). No formatter is enforced yet.

## Licenses

Code: Apache-2.0 (`LICENSE`). Documentation: CC BY 4.0
(`docs/LICENSE-CC-BY-4.0.md`). Third-party derived data keeps its original
license, noted where it lives.
