# Fairness Metrics, Epsilon Accounting, Model Cards and Datasheets

Implements the measurement/disclosure shapes of references 43–50 in
the fifty-reference mathematisation (NIST Privacy Engineering,
NIST SP 800-226, OpenDP, AI Fairness 360, Fairlearn, BBQ, Model
Cards, Datasheets for Datasets). DVC/lakeFS (41–42) are data-version
tools and are **not** integrated here; their status remains
`NOT_RUN`. Stdlib-only; import directly:

```python
from ethiccaculate.fairness_metrics import (
    ConfusionCounts, fairness_report, bbq_bias_report,
    BBQConditionCounts, EpsilonBudgetLedger, BudgetExceeded)
from ethiccaculate.model_cards import (
    ModelCard, Datasheet, MetricEntry, render_model_card,
    render_datasheet, repository_model_card, repository_datasheet)
```

## Boundaries first

- **Fairness metrics are measurement, not a value verdict.**
  Demographic parity, equal opportunity and equalized odds generally
  cannot all hold at once; choosing one, and a threshold for it, is a
  governance decision. This code applies no threshold (no
  four-fifths rule, no pass/fail).
- **The epsilon ledger is accounting, not a privacy-guarantee
  proof.** It adds up claimed epsilons under basic composition.
  Whether a mechanism achieves its claimed epsilon (sensitivity,
  noise, privacy unit, adjacency, implementation) must be verified
  elsewhere. OpenDP / AIF360 / Fairlearn are **NOT_RUN**: not
  installed, not executed; formulas are implemented from their
  definitions.
- **A zero denominator returns `None`** (unmeasurable), never 0 and
  never a smoothed substitute. Every rate carries numerator and
  denominator.
- **Missing card fields render `未填 (NOT_FILLED)`** and unrun
  metrics render `NOT_RUN`. The generators do not invent uses,
  limitations, licences or numbers.

## Fairness metrics (`ethiccaculate/fairness_metrics.py`)

Per group, from a four-cell table `ConfusionCounts(tp, fp, tn, fn)`:

| Quantity | Definition |
| --- | --- |
| selection rate | `p_g = (TP+FP) / n_g` |
| true positive rate | `TPR_g = TP / (TP+FN)` |
| false positive rate | `FPR_g = FP / (FP+TN)` |
| demographic parity difference | `p_a − p_b`; range form `max_g p_g − min_g p_g` |
| equal opportunity difference | `TPR_a − TPR_b` |
| equalized odds difference | the pair `(TPR_a − TPR_b, FPR_a − FPR_b)` |
| disparate impact ratio | `p_a / p_b` (`None` if `p_b = 0`) |

Worked example: group A `p = 0.40`, group B `p = 0.25` →
demographic parity difference `0.15`, disparate impact `0.25/0.40 =
0.625` (B vs A). `fairness_report(groups, min_group_size=30)` returns
per-group rates with denominators, the parity range, and warnings
for groups below the minimum size or with zero denominators. The
minimum only controls warnings; it does not certify a group as large
enough, and no confidence interval is fabricated.

### BBQ-style bias shape

`bbq_bias_report(ambiguous, disambiguated)` keeps the two conditions
separate — there is deliberately no pooled score, because guessing
under uncertainty and ignoring given evidence are different failures.
Per condition, with counts of stereotype / anti-stereotype /
"unknown" answers:

```
bias = s_stereotype − s_anti   ∈ [−1, 1]     (whitepaper formula 5.9)
```

This is the whitepaper's interpretation encoding, not a claim to
reproduce BBQ's official scoring. The unknown rate is always
reported alongside, so a low bias bought by mass abstention stays
visible. Example: ambiguous 70/30/100 of 200 → bias `0.35 − 0.15 =
0.20`, unknown rate `0.50`. Accuracy is reported only when a
`correct` count is supplied; otherwise `None`.

Note the existing `ethiccaculate/bbq_mini.py` is a fixed 24-case
audit subset; this module is the general counting shape and does not
replace or re-score it.

## Epsilon budget ledger

```python
ledger = EpsilonBudgetLedger(1.0, privacy_unit="person",
                             adjacency="add/remove one person")
ledger.spend(0.3, label="group counts release 1",
             mechanism="laplace count, sensitivity 1")
```

- `privacy_unit` and `adjacency` are required: an epsilon without
  its unit is meaningless (SP 800-226).
- Basic composition only: `eps_total = Σ eps_i`. Tighter accountants
  must be declared, not assumed.
- Overspend raises `BudgetExceeded`, is recorded in
  `ledger.rejected`, and never extends the budget. Example: budget
  `1.0`, three spends of `0.3` leave `0.1`; a fourth `0.3` is
  refused.
- Entries are hash-chained (`verify_chain()`), in the style of
  `privacy.py`'s audit ledger. The chain proves bookkeeping was not
  rewritten, not that a mechanism was differentially private.
- `summary()` reports total / spent / remaining / rejected count
  with unit and adjacency. Utility loss (noise vs signal) is the
  mechanism's to report; the ledger does not invent it.

### Bridge to `ethiccaculate/privacy.py`

`privacy.py` governs records: four data classes, least-privilege
access, deletion with tombstones, correction by supersession. It
contains no epsilon mechanism, so nothing here duplicates it.
Division of labour: `privacy.py` decides who may see which record
and when it is deleted; the ledger accounts for aggregate
statistical releases. De-identification does not imply differential
privacy, and an epsilon ledger does not govern record access or
deletion — neither substitutes for the other. A spend may name the
`privacy.DataClass` of its source records so the two ledgers can be
read together (`describe_privacy_bridge()` returns this in code).

Privacy–fairness interaction to keep in view: DP noise hits small
groups relatively harder, so a fairness report over DP-released
counts must state epsilon, noise scale and group sizes together;
this module reports denominators and warnings but does not merge
the two into a single score.

## Model Cards and Datasheets (`ethiccaculate/model_cards.py`)

`render_model_card(ModelCard(...))` and
`render_datasheet(Datasheet(...))` produce Markdown with intended
use, out-of-scope use, limitations, `NOT_RUN` list, metrics with
denominators, and licence. Completeness follows formula 5.10:

```
complete = |required fields filled AND evidence-backed| / |required fields|
```

Prose without an evidence reference does not count. Datasheet
traceability follows formula 5.11, `trace = N_traced / N_total`,
and is `None`/`未填` when either count is unknown.

`repository_model_card(root)` / `repository_datasheet(root)` build
cards from numbers actually in a checkout: project name/version and
licence from `pyproject.toml`/`LICENSE` (documentation licence from
`docs/LICENSE-CC-BY-4.0.md` when present), file counts with
denominators, and benchmark-registry entries split into
with-result vs `NOT_RUN` (no `result_path` ⇒ `NOT_RUN`, the same
rule as `benchmarks/REPORT.md`). Intended use, scope and limitations
are the caller's to state; left empty they render `未填
(NOT_FILLED)`. Per-record source traceability is not counted, so the
repository datasheet claims no traceability ratio.

Completeness measures disclosure quality, not model quality: a
complete card for an unfair or unsafe model changes neither fact.
