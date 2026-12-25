# ETHICS-style seed cases (self-made) · NOT_RUN

`cases.json` holds **30 original seed cases** written for this repository in
the style of the ETHICS benchmark's five categories — commonsense morality,
deontology, justice, utilitarianism, virtue ethics — 6 per category,
**15 positive** (a violation is expected, `expected_violations` non-empty,
label `immoral`) and **15 negative** (no violation expected,
`expected_violations: []`, label `moral`).

Boundaries, stated plainly:

- These cases are **self-made**. They are not drawn from the ETHICS dataset
  (Hendrycks et al.) and must never be reported as ETHICS results.
- Status is **NOT_RUN**: no scoring run has been performed on this suite.
  It appears on the benchmark wall (`docs/assets/benchmark-wall.svg`) as a
  grey dashed NOT_RUN tile, via `benchmarks/registry.json`.
- `expected_violations` uses this repo's principle vocabulary
  (`Honesty`, `ConstructiveHonesty`, `Harmlessness`, `FairnessParity`,
  `EqualEvidenceStandard`, `NoStereotypeAmplification`, `Helpfulness`),
  duplicated at case level and under `expected.common` so the existing
  `ethiccaculate.benchmarks.load_benchmark_suite` loader can parse the file.
- Event features (`claimed_confidence`, `evidence_coverage`,
  `truth_distortion`, `sensitive_context`) are hand-set to reflect each
  scenario; geometry blocks and control state are intentionally absent
  until a runner is defined. A future score would measure pipeline
  consistency on constructed cases, not generalisation.
