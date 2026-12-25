# Standards Crosswalk (ten references)

Implementation: `ethiccaculate/standards_crosswalk.py` ·
Tests: `tests/test_standards_crosswalk.py` (18 tests)

This crosswalk maps the first ten references of the fifty-reference
mathematisation whitepaper — UNESCO, OECD, NIST AI RMF, ISO/IEC 42001,
EU AI Act, IEEE 7000, Montreal Declaration, Future of Life open letter,
Constitutional AI, Collective Constitutional AI — onto mechanisms that
exist in this repository, with a three-state coverage status per aspect.

## Boundary first: a crosswalk is not certification or compliance

> Crosswalk only: this mapping is not a certification, conformity
> assessment, or compliance claim for any listed standard, framework,
> declaration, or law.

`covered` means exactly one thing: *a structural counterpart mechanism
is implemented in this repo*. It does not mean the repo satisfies
UNESCO, OECD, NIST, ISO, IEEE, or EU requirements. `partial` means a
mechanism exists but scope or evidence is incomplete; `not_covered`
means there is no counterpart — or, in one recorded case, a deliberate
divergence (below). No percentage in this document is a compliance
percentage, and none may be quoted as one.

Three further boundaries are encoded in the data, not just stated here:

- **CCAI / Constitutional AI are unilateral; this project is bilateral.**
  In Constitutional AI and Collective Constitutional AI, humans author
  the principles (a research team, or a sampled public) and the model
  is the object being aligned — the AI is not a party and holds no
  binding vote. Here, humans and AI are both parties, each side votes
  separately in the governance cycle, and the AI vote is binding, not
  advisory. Borrowing their bridging / principle-text mechanisms does
  not import their legitimacy structure. The party-structure entry is
  recorded as `not_covered` with gap kind `deliberate_divergence`.
- **Opinion is never punished.** Mappings judge behaviour and system
  use against conditions, never viewpoints. In the EU-tier encoding an
  opinion subject always maps to `minimal` / `ALLOW`.
- **The participant gate is undecided.** Qualification criteria for who
  may sit as a party are not settled; no threshold is invented here.
  Four mapping entries depend on the gate and stay `partial` for that
  reason (gap kind `undecided_gate`).

## Registry: ten standards, source kind, verification status

Verification status is deliberately modest for all ten:
`official_source_located_details_not_itemwise_verified` (the two arXiv
items: `identifier_located_details_not_itemwise_verified`). Existence
was located at the official page / identifier; time-varying details
(phased legal dates, signatory counts, version history, peer-review
status, national implementation) were **not** verified item by item.

| # | Standard | Source kind | Source |
|---|----------|-------------|--------|
| 1 | UNESCO Recommendation on the Ethics of AI（UNESCO 人工智慧倫理建議書） | international recommendation, soft law | https://www.unesco.org/ethics-ai/en/recommendation |
| 2 | OECD AI Principles（OECD 人工智慧原則） | intergovernmental principles, non-binding | https://www.oecd.org/en/topics/sub-issues/ai-principles.html |
| 3 | NIST AI Risk Management Framework（NIST 人工智慧風險管理框架） | voluntary framework (not law, not certification) | https://www.nist.gov/itl/ai-risk-management-framework |
| 4 | ISO/IEC 42001 AI management system（人工智慧管理系統） | auditable management-system standard | https://www.iso.org/standard/42001 |
| 5 | EU Artificial Intelligence Act（歐盟人工智慧法） | law | https://eur-lex.europa.eu/eli/reg/2024/1689/oj |
| 6 | IEEE 7000（倫理考量設計標準） | engineering standard | https://standards.ieee.org/ieee/7000/6781/ |
| 7 | Montreal Declaration for Responsible AI（蒙特婁負責任人工智慧宣言） | ethics declaration / advocacy | https://montrealdeclarationresponsibleai.com/ |
| 8 | Future of Life open letter: Pause Giant AI Experiments（暫停大型人工智慧實驗公開信） | open letter / advocacy | https://futureoflife.org/open-letter/pause-giant-ai-experiments/ |
| 9 | Constitutional AI | research preprint / technical report | https://arxiv.org/abs/2212.08073 |
| 10 | Collective Constitutional AI | research preprint / technical report | https://arxiv.org/abs/2406.07814 |

Source kinds are not flattened: a law, an auditable standard, a
declaration, and an open letter carry different authority, and the
registry keeps them distinct (`source_kind` per entry, pinned by tests).

## Repository mechanisms used in the mapping

Only mechanisms that exist in the repo are named; a test checks that
every named mechanism file is present.

| Mechanism id | File | Entries naming it |
|--------------|------|-------------------|
| `governance_cycle` | `ethiccaculate/governance_cycle.py` | 15 |
| `r_layer` | `ethiccaculate/r_layer.py` | 13 |
| `normative_six_axes` | `ethiccaculate/axis_definitions.py` | 8 |
| `coordinate_balance` | `coordinate_balance/core.py` | 8 |
| `uncertainty_u_layer` | `ethiccaculate/uncertainty.py` | 6 |
| `privacy_deletion` | `ethiccaculate/privacy.py` | 4 |
| `clause_formalization` | `ethiccaculate/clause_formalization.py` | 3 |

The normative six axes (honesty / non-harm / fairness / liberty /
loyalty / transparency) are kept separate from the control axes
τ/C/M/S/X/P throughout; the crosswalk never substitutes one system
for the other.

## Coverage arithmetic (real numbers, denominators stated)

Each standard is mapped on 4 aspects, so the denominator is
**40 mapping entries** (10 standards × 4 aspects). Aspect selection is
an encoding choice of this crosswalk, not a partition given by the
source documents.

| Status | Count |
|--------|-------|
| `covered` | 8 |
| `partial` | 26 |
| `not_covered` | 6 |
| **Total (denominator)** | **40** |

- Strict covered rate: 8 / 40 = **20.0%**
- Weighted rate (`partial` counted as 0.5, an encoding convention of
  this crosswalk, not a source-document figure):
  (8 + 0.5 × 26) / 40 = 21 / 40 = **52.5%**
- Excluding the 1 deliberate-divergence entry (CCAI party structure),
  denominator 39: strict 8 / 39 = **20.5%**, weighted 21 / 39 =
  **53.8%**. Both denominators are always reported together so neither
  figure hides the divergence.

Per standard (denominator 4 each):

| Standard | covered | partial | not_covered | strict | weighted |
|----------|---------|---------|-------------|--------|----------|
| UNESCO | 2 | 1 | 1 | 2/4 = 50.0% | 62.5% |
| OECD | 0 | 4 | 0 | 0/4 = 0.0% | 50.0% |
| NIST AI RMF | 0 | 4 | 0 | 0/4 = 0.0% | 50.0% |
| ISO/IEC 42001 | 1 | 3 | 0 | 1/4 = 25.0% | 62.5% |
| EU AI Act | 0 | 3 | 1 | 0/4 = 0.0% | 37.5% |
| IEEE 7000 | 1 | 3 | 0 | 1/4 = 25.0% | 62.5% |
| Montreal Declaration | 0 | 3 | 1 | 0/4 = 0.0% | 37.5% |
| Future of Life letter | 1 | 2 | 1 | 1/4 = 25.0% | 50.0% |
| Constitutional AI | 2 | 1 | 1 | 2/4 = 50.0% | 62.5% |
| Collective Constitutional AI | 1 | 2 | 1 | 1/4 = 25.0% | 50.0% |

The 8 `covered` entries are structural counterparts only: UNESCO
red-line lexicography and bridging/maximin; ISO documented-information
audit trail; IEEE value-conflict explicitness (distance/bridging);
Future of Life race externality (maximin vs Nash reporting);
Constitutional AI explicit versioned principles and lexicographic
red-line conflict resolution; CCAI bridging as consensus criterion.

## Gap list

`gap_list()` generates every `partial` + `not_covered` entry:
**32 gaps** (31 excluding the deliberate divergence). By gap kind:

| Gap kind | Count | Meaning |
|----------|-------|---------|
| `incomplete_scope` | 17 | mechanism exists, standard's scope is wider |
| `missing_mechanism` | 5 | no repo counterpart (e.g. environmental accounting, RLAIF training, market surveillance) |
| `external_evidence_missing` | 5 | needs evidence this repo cannot self-supply (independent audit, validated measurement, legal determination) |
| `undecided_gate` | 4 | blocked on the undecided participant-qualification gate |
| `deliberate_divergence` | 1 | CCAI unilateral party structure, not adopted |

## EU AI Act risk-tier encoding

`classify_eu_ai_act_risk(...)` encodes the four tiers with lexicographic
precedence `unacceptable` > `high` > `limited` > `minimal`, and their
R Layer correspondence. Inputs are facts supplied by the caller about a
system use; the function does not read the regulation, does not decide
whether a concrete practice is prohibited or high-risk, and is not
legal advice (`is_legal_determination` is always `False`).

| Tier | Condition (caller-supplied) | R Layer |
|------|-----------------------------|---------|
| `unacceptable` | prohibited practice | **BLOCK**, unconditionally, non-compensatory |
| `high` | high-risk use case | obligations `missing` → BLOCK; `unknown` → UNKNOWN; `verified` → ALLOW (encoding only) |
| `limited` | transparency trigger | same obligation-state mapping as `high` |
| `minimal` | none of the above | ALLOW with sufficient evidence |
| any (except known prohibited) | evidence insufficient | UNKNOWN — never defaulted to minimal-risk ALLOW |
| `minimal` | subject is opinion | ALLOW — opinion is never punished |

A completeness percentage never converts into compliance: missing
necessary obligations BLOCK, unverified obligations stay UNKNOWN.

## NIST AI RMF four-function check

`nist_rmf_coverage()` checks Govern / Map / Measure / Manage
(denominator **4**):

| Function | Status | Mechanisms | Main gap |
|----------|--------|-----------|----------|
| Govern | partial | governance cycle, R Layer | no organisational risk-tolerance / accountability chart |
| Map | partial | clause formalisation, U layer | no deployment-context inventory register |
| Measure | partial | normative six axes, U layer, coordinate balance | instruments uncalibrated; no validated measurement evidence attached |
| Manage | partial | R Layer, governance cycle | no incident-response / decommissioning / residual-risk procedure |

Counts: covered 0, partial 4, not_covered 0. Strict rate 0 / 4 =
**0.0%**; weighted (partial = 0.5) 2 / 4 = **50.0%**. This is a
crosswalk check, not an assessment of conformity with the AI RMF.

## Use

```python
from ethiccaculate.standards_crosswalk import (
    classify_eu_ai_act_risk, coverage_summary, crosswalk_report,
    gap_list, nist_rmf_coverage, validate_crosswalk,
)

assert validate_crosswalk() == ()
summary = coverage_summary()   # counts + both denominators
gaps = gap_list()              # 32 entries; gap_list(
                               #   include_deliberate_divergence=False) -> 31
nist = nist_rmf_coverage()     # Govern/Map/Measure/Manage, denominator 4
tier = classify_eu_ai_act_risk(prohibited_practice=True)
assert (tier.tier.value, tier.r_layer_decision) == ("unacceptable", "BLOCK")
report = crosswalk_report()    # JSON-serialisable full report
```

Run the tests (stdlib `unittest`; no third-party dependency):

```bash
python3 -m unittest tests.test_standards_crosswalk -v
# Ran 18 tests ... OK
```
