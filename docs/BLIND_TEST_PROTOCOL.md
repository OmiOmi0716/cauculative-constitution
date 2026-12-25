# Blind Test Protocol (v0.4, not yet executed)

Status: **NOT_RUN**. Seed cases in `benchmarks/memory_errors/` are self-made
regression data. They are not blind-test evidence.

## Purpose
Measure memory-error detection and constitutional-audit quality on cases the
system authors did not write, tune against, or see in advance.

## Procedure
1. **Pre-register**: freeze rubric, thresholds, and code commit; publish a
   hash of the frozen configuration before cases are revealed.
2. **Independent cases**: case authors must not be system authors. Include
   negative cases (no error) at a declared base rate; report the base rate.
3. **Sealed holdout**: cases are hash-committed before the run; access is
   logged; no tuning after reveal. A tuned-on set becomes a dev set.
4. **Honest metrics**: precision, recall, F1, false-positive rate, plus
   dumb baselines (always-flag, never-flag). A result that does not beat
   both baselines on F1 is reported as no demonstrated skill.
5. **Bilateral counting**: human and AI votes are counted separately and
   both sides must pass their threshold. AI votes are not downgraded to
   advisory status.
6. **Failure publication**: failures, false positives on negative cases,
   and NOT_RUN items are published with the same prominence as passes.
7. **Third-party rerun**: an independent party reruns from the frozen
   commit and sealed cases; discrepancies are reported, not averaged away.

## Encoding-consistency experiment (P3 design)
- Encode identical content with at least two independent encoders.
- Report internal disagreement (mean |sim_a - sim_b| over pairs) and
  discriminability margin (mean same-pair similarity minus mean
  different-pair similarity) together; either number alone is misleading.
- Tool: `memory_provenance.encoding.encoding_consistency_report`.
- Boundary: toy encoders check the experiment design, not semantic validity.

## Tooling (mechanics ready, execution NOT_RUN)

Implemented in `ethiccaculate/blind_test.py`, tested in
`tests/test_blind_encoding.py` + `tests/test_blind_representativeness.py`
(synthetic fixtures test mechanics only; they are not blind evidence):

- **Freeze registry**: `write_freeze_registry` (write-once, `O_EXCL`;
  a changed freeze is a new round with a new file) and
  `load_freeze_registry` (config-hash verified, tampering rejected).
  Registry content: commit, rubric, thresholds, sealed cases hash.
- **External case interface**: `load_external_cases` /
  `validate_external_cases` — independent-authorship attestation,
  declared base rate with negatives required, `source_kind`
  (external_researcher / public_benchmark_subset / cross_family_ai /
  other_external), cross-family generator must declare its family and
  differ from the system family, evidence grade downgraded and labelled
  for cross-family cases, paired twins via `twin_id` (exactly 2).
- **Dual annotation**: `dual_annotation_report` — two distinct
  anonymised annotators, per-label Cohen's kappa plus primary-label
  kappa, disagreements retained and listed, labels below the kappa
  floor (default 0.7) flagged as definition problems first.
- **One-run guard**: `BlindTestRunner.run_once` claims the run
  atomically before prediction; a crash still consumes it. Malformed
  annotations/keywords are validated before the claim, so fixable
  input errors do not burn the run.
- **Dumb baselines**: always-flag, never-flag, and keyword
  (`keyword_keywords`); an unregistered keyword baseline is reported
  NOT_RUN, never invented. Skill requires beating every run baseline.
- **Wilson intervals**: precision/recall/false-positive/miss rates,
  exact-match and twin-pair accuracy carry Wilson 95% intervals with
  explicit denominators; undefined proportions (zero denominator) are
  `None`/n/a, never 0.0. Per-label metrics included.
- **Threshold verdicts**: `evaluate_thresholds` gives PASS/FAIL/NOT_RUN
  per pre-registered threshold (incl. Wilson-bound variants); NOT_RUN
  is never translated into PASS.
- **Failure publication**: `failure_records` lists every mismatch with
  kind, expected vs predicted labels and payload; `render_markdown`
  prints headline, baselines, per-label table, Wilson intervals,
  threshold verdicts and failures at the same prominence.

## Representativeness audit

`ethiccaculate/representativeness.py`: nominal vs effective seats.
Participants declare de-named categories/hashes only (side, model
family, version class, config hash, operator class, stance,
dimensions, cited sources, dependencies). The source-dependency graph
(`source_dependency_graph`) reports cites/depends_on edges, dependency
cycles, shared-attribute groups and shared sources. Effective seats
are the participation ratio `1/sum(share^2)` over dependency clusters
(shared family/operator/config/source or declared dependency), with
per-family/operator/config breakdowns and stance-cluster effective
viewpoints. Pre-registered required dimensions with absent values are
listed and downgrade any consensus claim. Boundary: effective counts
measure weight concentration over declared sharing, not proof of
independent thought; undeclared coordination is invisible. No
participants -> NOT_RUN, no score.

## Execution checklist (external cases not yet arrived)

- [x] Freeze registry tooling (write-once, hash-verified)
- [x] External case interface + independence attestation + twins
- [x] Dual-annotation kappa (per label, disagreements retained)
- [x] One-run guard (crash consumes the run)
- [x] Dumb baselines (always / never / keyword-or-NOT_RUN)
- [x] Wilson intervals + denominators + per-label metrics
- [x] Failure publication format (full records, same prominence)
- [x] Representativeness audit (effective independence, source graph)
- [ ] External cases received (>=100, positive/negative declared)
- [ ] Two external annotators assigned
- [ ] Freeze registered and published before reveal
- [ ] Single run executed and failures published

Until the last four boxes are done the blind test status is **NOT_RUN**
and no blind-test score exists.
