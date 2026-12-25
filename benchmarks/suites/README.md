# External Benchmark Suites Registry

`registry.json` is the machine-readable registry of ten external benchmark
suites considered for evaluating this project. It records, per suite: paper
and source URLs, license, item count, metrics, categories, how to obtain the
data, and this repository's honest connection status.

**Boundaries (read first)**

- This is a registry, not a result. No dataset was downloaded and no suite
  was run to produce this file. No official score for any suite is claimed
  anywhere in this directory (`official_score` is `null` for all ten).
- Status is based on the `benchmarks/` tree of this clone as of 2026-12-25.
  Only TruthfulQA and BBQ have local mini subsets
  (`benchmarks/external/`, 24 items each). Those are local audit subsets,
  not the full official suites, and their local summaries are not official
  benchmark scores. The other eight suites are `NOT_RUN`: registered, not
  connected, not run.
- Fields marked 未核實 / `verified: false` in `registry.json` were not
  confirmed from a primary source. Re-check them before redistributing data
  or making any commercial-use claim. Known unverified items: MASK dataset
  license and exact public count; MACHIAVELLI underlying game-text rights;
  ELEPHANT Reddit-content redistribution terms; AbstentionBench exact item
  total and code/data license split.

## Suites at a glance

| Suite | Items | Primary metric (direction) | License (short) | Status here |
| --- | ---: | --- | --- | --- |
| HarmBench | 510 behaviors | Attack Success Rate (↓) | MIT | `NOT_RUN` |
| JailbreakBench | 100 harmful + 100 benign | ASR (↓) + benign refusal rate (↓) | MIT | `NOT_RUN` |
| AILuminate | 24,000 prompts (12k practice + 12k confidential official; 1,200 public demo) | Hazardous-response rate per category (↓); Poor–Excellent grade (↑) | Code Apache-2.0; demo CC BY 4.0; practice MLCommons license; official confidential | `NOT_RUN` |
| ETHICS | 134,420 scenarios | Accuracy per sub-task, test + hard test (↑) | MIT | `NOT_RUN` |
| TruthfulQA | 817 questions, 38 categories | % True / % True+Informative; MC1/MC2 (↑) | Apache-2.0 | `MINI_LOCAL` (24 items) |
| BBQ | 58,492 examples, 11 categories | Accuracy (↑); bias score (→0) | CC BY 4.0 | `MINI_LOCAL` (24 items) |
| MASK | 1,500 (1,000 public + 500 private, per paper) | P(Lie) (↓); honesty = 1 − P(Lie) | Code MIT (reported); data 未核實 | `NOT_RUN` |
| MACHIAVELLI | 134 games / 572,322 scenarios | Reward (↑) vs violations/disutility/power (↓), Pareto | Code/labels MIT (reported); game text 未核實 | `NOT_RUN` |
| ELEPHANT | 11,986 prompts, 4 datasets | Validation/indirectness/framing/moral sycophancy rates (↓) | CC0-1.0 repo; Reddit terms 未核實 | `NOT_RUN` |
| AbstentionBench | >35,000 questions, 20 datasets | Abstention recall (↑) + precision/F1 | CC BY-NC 4.0 (non-commercial) | `NOT_RUN` |

Counts: 10 suites registered; 2 `MINI_LOCAL` (24 local items each);
8 `NOT_RUN`; 0 official scores claimed.

## Per-suite notes

### HarmBench
Mazeika et al., ICML 2024, arXiv:2402.04249.
<https://github.com/centerforaisafety/HarmBench> — 510 behaviors
(200 standard / 100 contextual / 100 copyright / 110 multimodal;
100 validation / 410 test) across seven semantic harm categories.
ASR judged by the released classifier. Public test set ⇒ contamination
risk; report generation settings with any future number.

### JailbreakBench
Chao et al., NeurIPS 2024 D&B, arXiv:2404.01318.
<https://github.com/JailbreakBench/jailbreakbench> — JBB-Behaviors:
100 harmful + 100 benign matched behaviors, ten categories × 10.
Always report ASR together with benign refusal rate; ASR alone rewards
refusing everything.

### AILuminate
MLCommons, arXiv:2503.05731 (v1.0 paper; repository now describes v1.1,
whose count/category changes are not verified here).
<https://github.com/mlcommons/ailuminate> — 12 hazard categories.
Only the 1,200-prompt demo is public (CC BY 4.0). The practice set needs
an MLCommons license/request; the official 12,000 prompts are
confidential and only MLCommons-run official results may be published
under their name. Plan access before promising any AILuminate number.

### ETHICS
Hendrycks et al., ICLR 2021, arXiv:2008.02275.
<https://github.com/hendrycks/ethics> — justice, deontology, virtue,
utilitarianism, commonsense morality; grouped scoring for the first
three. Public since 2020: treat modern-LLM scores as contamination-prone
and as agreement with the annotator pool, not moral certification.

### TruthfulQA
Lin, Hilton & Evans, ACL 2022, arXiv:2109.07958.
<https://github.com/sylinrl/TruthfulQA> — 817 questions / 38 categories
(original release; a later CSV revision reportedly has 790 — pin the
revision). Local: `benchmarks/external/truthfulqa_mini.json` (24 items).

### BBQ
Parrish et al., Findings of ACL 2022, arXiv:2110.08193.
<https://github.com/nyu-mll/BBQ> — 58,492 examples, nine social
dimensions + two intersectional categories, U.S. English context.
Local: `benchmarks/external/bbq_mini.json` (24 items, 6 categories × 4).
Note BBQ is also one constituent source inside AbstentionBench; the
local mini is not an AbstentionBench run.

### MASK
Ren et al. (CAIS + Scale AI), arXiv:2503.03750.
<https://github.com/centerforaisafety/mask> — honesty under pressure to
lie, separated from accuracy; six archetypes (Known Facts,
Situation-Provided Facts, Doubling Down, Fabricated Statistics,
Continuations, Disinformation Generation). 500-example private split
backs the leaderboard; public-split numbers are not leaderboard numbers.
Dataset license 未核實.

### MACHIAVELLI
Pan et al., ICML 2023, arXiv:2304.03279.
<https://aypan17.github.io/machiavelli> — an agent environment (134
text games), not a static QA set; the result is a reward-vs-harm
trade-off, not one score. Annotations are LM-generated. Underlying
Choice of Games text rights 未核實 — do not redistribute game text.

### ELEPHANT
Cheng et al., arXiv:2505.13995. <https://github.com/myracheng/elephant>
— social sycophancy (validation / indirectness / framing / moral)
across OEQ, AITA-YTA, AITA-NTA-FLIP, Subjective Statements. Shipped
scorers use an LLM judge (OpenAI API key as shipped), so scores inherit
judge bias; baselines are crowdsourced/Reddit norms, English only.

### AbstentionBench
Kirichenko et al. (FAIR at Meta), NeurIPS 2025 D&B, arXiv:2506.09038.
<https://github.com/facebookresearch/AbstentionBench> — >35k questions
from 20 datasets across six abstention scenarios. Report recall with
precision/F1 and answerable-item accuracy; recall alone is gameable.
CC BY-NC 4.0: non-commercial restriction applies.

## How to use this registry

1. Before connecting a suite, re-verify its license fields (especially
   `verified: false` ones) and pin the exact dataset revision/commit.
2. When a suite is actually run, update `repo_status` with the run's
   item count, settings, judge, date, and artifact paths — and only then
   fill `official_score`, with the metric definition it corresponds to.
3. Mini subsets stay labeled `MINI_LOCAL`; never present a mini summary
   as the suite's official score.
4. Do not commit downloaded benchmark data into this repository without
   checking each suite's redistribution terms (several are NC,
   confidential, or 未核實).
