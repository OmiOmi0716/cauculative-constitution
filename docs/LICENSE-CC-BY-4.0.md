# Documentation License: CC BY 4.0

The documentation in this repository — Markdown documents, the platform
design document (`platform/PLATFORM.md`), whitepaper/specification text
under `docs/`, and explanatory text in `README.md` — is licensed under
the **Creative Commons Attribution 4.0 International License (CC BY 4.0)**.

- Canonical legal code: https://creativecommons.org/licenses/by/4.0/legalcode
- Human-readable summary: https://creativecommons.org/licenses/by/4.0/

You may share and adapt the documentation for any purpose, including
commercially, provided you give appropriate credit, link to the license,
and indicate if changes were made.

## Scope boundaries

- **Code** (Python packages, tests, platform demo code) is licensed
  under **Apache License 2.0**; see the root `LICENSE` file. Where a
  file contains both code and prose, the code follows Apache-2.0 and
  the prose follows CC BY 4.0.
- **Third-party data** keeps its original license and is not relicensed:
  - TruthfulQA-derived mini subsets (`benchmarks/external/truthfulqa_mini.json`):
    TruthfulQA is distributed under Apache License 2.0
    (https://github.com/sylinrl/TruthfulQA). Subset selection and
    feature encoding here are modifications; original terms still apply.
  - BBQ-derived mini subsets (`benchmarks/external/bbq_mini.json`):
    BBQ is distributed under CC BY 4.0
    (https://github.com/nyu-mll/BBQ). Attribution to the BBQ authors is
    required; subset selection and feature encoding are modifications.
- Negative cases derived from those subsets
  (`benchmarks/negative/negative_cases.json`) inherit the same
  third-party terms for the derived question/answer content.
- Trademarks and project names are not licensed by either license.

## Naming note

The project name is **Calculative Constitution**. The GitHub repository
keeps its original spelling `cauculative-constitution` so existing links
do not break; the legacy spelling in the URL is not the project name.
The Python package name `ethiccaculate` is likewise retained for import
compatibility.
