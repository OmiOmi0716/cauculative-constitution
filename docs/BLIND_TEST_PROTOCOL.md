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
