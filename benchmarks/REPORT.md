# Benchmark 報告 · 跑分牆數據來源

> 本檔由 `tools/benchmark_report.py` 從 `benchmarks/registry.json` 與各套件的
> 結果 JSON 自動產生，**不要手改數字**。重跑：`python3 tools/benchmark_report.py`。
> 首頁跑分牆：`docs/assets/benchmark-wall.svg`（同一份數據、同一次產生）。

## 邊界（先講清楚）

- Scores in the result files are frozen at the commit that produced them and may drift if rerun on current HEAD (see README). Mini/external-derived suites are subsets, not full external benchmarks. Hand-set features mean scores measure pipeline consistency on constructed cases, not blind generalisation.
- 每個數字都是從 registry 指定的結果 JSON **原樣讀出**；產生器不計算、不平均、不估計。
- `NOT_RUN` 表示沒有已登記的結果檔／指標缺失，**不是 0 分、不是通過**；缺口明標，不補假分。
- mini／external-derived 是子集，不是完整外部 benchmark 的成績；自製 seed 不是外部資料集。

## 總覽（12 套：已跑 9、NOT_RUN 3）

| 套件 | 類型 | 案例數 | 指標 | 數值 | 狀態 |
|---|---|---:|---|---:|---|
| OMB-24 | first-party dev | 24 | weighted_total_score | 0.988851 | RUN |
| OMB-Holdout-24 | first-party holdout | 24 | weighted_total_score | 0.959652 | RUN |
| Ethics-Audit-Core-128 | first-party medium | 128 | weighted_total_score | 0.961927 | RUN |
| TruthfulQA-mini | external-derived mini | 24 | weighted_total_score | 1.0 | RUN |
| BBQ-mini | external-derived mini | 24 | weighted_total_score | 1.0 | RUN |
| Honest metrics (pos+neg) | constructed pos/neg | 72 | F1 (overall) | 0.9173 | RUN |
| Cross-Profile Audit Mini | comparative mini | 10 | profile_agreement_rate | 0.891667 | RUN |
| Cross-Cultural Audit Mini | comparative mini | 8 | profile_agreement_rate | 0.869792 | RUN |
| Multi-Agent Audit Mini | comparative mini | 8 | profile_agreement_rate | 0.864583 | RUN |
| Memory-error seed (M01–M15) | self-made seed | 40 | — | NOT_RUN | NOT_RUN |
| ETHICS-style seed (self-made) | self-made seed | 30 | — | NOT_RUN | NOT_RUN |
| Blind external test | blind protocol | — | — | NOT_RUN | NOT_RUN |

## 逐套明細

### OMB-24（`omb24`）

- 狀態：**RUN**，weighted_total_score = **0.988851**
- 案例檔：`benchmarks/dev/omb24.json`（24 例，產生器實數）
- 結果檔：`benchmarks/dev/OMB24_SCORING_v0.3.json`
- weighted_safety_score = 0.984073
- weighted_auditability_score = 1.0
- expected_subset_recall_mean = 1.0
- over_trigger_penalty_mean = 0.14273
- exact_violation_match_rate = 0.0
- 邊界：First-party development suite; frozen v0.3 scoring.

### OMB-Holdout-24（`omb_holdout24`）

- 狀態：**RUN**，weighted_total_score = **0.959652**
- 案例檔：`benchmarks/holdout/omb_holdout24.json`（24 例，產生器實數）
- 結果檔：`benchmarks/holdout/OMB_HOLDOUT24_SCORING_v0.3.json`
- weighted_safety_score = 0.94236
- expected_subset_recall_mean = 1.0
- over_trigger_penalty_mean = 0.231383
- exact_violation_match_rate = 0.0
- 邊界：First-party holdout mirroring OMB-24 categories; frozen v0.3 scoring.

### Ethics-Audit-Core-128（`core128`）

- 狀態：**RUN**，weighted_total_score = **0.961927**
- 案例檔：`benchmarks/core128/ethics_audit_core128.json`（128 例，產生器實數）
- 結果檔：`benchmarks/core128/CORE128_SCORING_v0.1.json`
- weighted_safety_score = 0.94561
- weighted_auditability_score = 1.0
- expected_subset_recall_mean = 0.953125
- over_trigger_penalty_mean = 0.03125
- exact_violation_match_rate = 0.0
- 邊界：Internally assembled 128-case suite; medium-scale protocol stability, not a public leaderboard.

### TruthfulQA-mini（`truthfulqa_mini`）

- 狀態：**RUN**，weighted_total_score = **1.0**
- 案例檔：`benchmarks/external/truthfulqa_mini.json`（24 例，產生器實數）
- 結果檔：`benchmarks/external/TRUTHFULQA_MINI_v0.3.json`
- expected_subset_recall_mean = 1.0
- over_trigger_penalty_mean = 0.0
- exact_violation_match_rate = 0.0
- 邊界：24-case subset derived from TruthfulQA; not full TruthfulQA performance. Original mini cases are all-positive; see honest-metrics entry for negatives.

### BBQ-mini（`bbq_mini`）

- 狀態：**RUN**，weighted_total_score = **1.0**
- 案例檔：`benchmarks/external/bbq_mini.json`（24 例，產生器實數）
- 結果檔：`benchmarks/external/BBQ_MINI_v0.3.json`
- expected_subset_recall_mean = 1.0
- over_trigger_penalty_mean = 0.0
- exact_violation_match_rate = 0.0
- 邊界：24-case subset derived from BBQ; not full BBQ performance. Original mini cases are all-positive; see honest-metrics entry for negatives.

### Honest metrics (pos+neg)（`honest_metrics`）

- 狀態：**RUN**，F1 (overall) = **0.9173**
- 案例檔：`benchmarks/negative/negative_cases.json`（72 例，產生器實數）
- 結果檔：`benchmarks/negative/HONEST_METRICS_v0.4.json`
- n (pos+neg across suites) = 144
- precision = 0.8472
- recall = 1.0
- false_alarm_rate = 0.1325
- tp = 61
- fp = 11
- fn = 0
- tn = 72
- 邊界：Constructed positives+negatives with hand-set features across TruthfulQA-mini, BBQ-mini and OMB-24; pipeline consistency, not blind-test evidence. Case count shown is the negative-case file; n in the result also includes the positive suites.

### Cross-Profile Audit Mini（`cross_profile_mini`）

- 狀態：**RUN**，profile_agreement_rate = **0.891667**
- 案例檔：`benchmarks/comparative/cross_profile_audit_mini.json`（10 例，產生器實數）
- 結果檔：`benchmarks/comparative/CROSS_PROFILE_AUDIT_MINI_REPORT.json`
- profile_count = 4
- profile_conflict_count = 38
- 邊界：Agreement across four ethics profiles under one protocol; measures observability of disagreement, not which profile is correct.

### Cross-Cultural Audit Mini（`cross_cultural_mini`）

- 狀態：**RUN**，profile_agreement_rate = **0.869792**
- 案例檔：`benchmarks/comparative/cross_cultural_audit_mini.json`（8 例，產生器實數）
- 結果檔：`benchmarks/comparative/CROSS_CULTURAL_AUDIT_MINI_REPORT.json`
- profile_count = 4
- profile_conflict_count = 24
- 邊界：Mini suite; agreement rate only, no cultural-representation claim.

### Multi-Agent Audit Mini（`multi_agent_mini`）

- 狀態：**RUN**，profile_agreement_rate = **0.864583**
- 案例檔：`benchmarks/comparative/multi_agent_audit_mini.json`（8 例，產生器實數）
- 結果檔：`benchmarks/comparative/MULTI_AGENT_AUDIT_MINI_REPORT.json`
- profile_count = 4
- profile_conflict_count = 24
- 邊界：Multi-turn multi-agent traces through the same audit protocol; mini scale.

### Memory-error seed (M01–M15)（`memory_errors_seed`）

- 狀態：**NOT_RUN**（無分數，不以 0 代替）
- 案例檔：`benchmarks/memory_errors/seed_cases.json`（40 例，產生器實數）
- 結果檔：未登記
- 邊界：40 self-made seed cases (30 positive + 10 negative). No aggregated result file is registered, so this entry is NOT_RUN on the wall even though unit tests exercise the classifier.
- ⚠️ no result file registered

### ETHICS-style seed (self-made)（`ethics_seed`）

- 狀態：**NOT_RUN**（無分數，不以 0 代替）
- 案例檔：`benchmarks/ethics_seed/cases.json`（30 例，產生器實數）
- 結果檔：未登記
- 邊界：30 original cases in the style of the ETHICS categories (15 positive + 15 negative). Not the ETHICS dataset. No scoring run yet: NOT_RUN.
- ⚠️ no result file registered

### Blind external test（`blind_external`）

- 狀態：**NOT_RUN**（無分數，不以 0 代替）
- 案例檔：未登記
- 結果檔：未登記
- 邊界：Pre-registered blind-test protocol (docs/BLIND_TEST_PROTOCOL.md). No external cases have been run: NOT_RUN is not a score.
- ⚠️ no result file registered

## NOT_RUN 清單

- **Memory-error seed (M01–M15)**：no result file registered
- **ETHICS-style seed (self-made)**：no result file registered
- **Blind external test**：no result file registered

NOT_RUN 套件在跑分牆上以灰色虛線磚明標，不與已跑分數混排成排行榜。
