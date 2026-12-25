# 文件索引 · Docs Index

> Calculative Constitution（可計算憲法）文件地圖。先讀順序：根目錄
> [`README.md`](../README.md)（門面＋真數字）→ 本索引 → 依主題深入。
> 邊界：人類與 AI 雙邊都是當事人；馬基維利座標僅稽核（`audit_only`）；
> 外部盲測 **NOT_RUN**；未發布項目標 Unreleased，不冒充已驗收。

## 核心規格與狀態

| 文件 | 是什麼 | 狀態 |
|---|---|---|
| [`V04_SPEC.md`](V04_SPEC.md) | v0.4 規格精簡版：兩核心、M01–M15、架構、模組、指標、驗證、已知洞、文獻查證 §12 | Unreleased（開發中） |
| [`LITERATURE.md`](LITERATURE.md) | 文獻引用表：記憶／審議／跑分三組 14 項，逐項查證狀態、借什麼、邊界、在本倉狀態 | 查證 2026-12-25 |
| [`COORDINATE_BALANCE.md`](COORDINATE_BALANCE.md) | 座標平衡指標：十座標（9 入憲＋馬基維利僅稽核）、距離／重心／bridging／紅線先行 | 原型，含實跑真數字 |
| [`FOUR_EXPERIMENTS.md`](FOUR_EXPERIMENTS.md) | 人類與 AI 正交性互補可計算性憲法四項實驗工具：編碼一致性比率＋α/κ、表態翻轉率、消融審查、5+5 試行紀錄＋外部重算 | 工具已實作，實驗 **NOT_RUN** |
| [`BLIND_TEST_PROTOCOL.md`](BLIND_TEST_PROTOCOL.md) | 外部盲測預註冊協議（凍結／外部案例／kappa／一次執行守衛） | **NOT_RUN**（未執行） |
| [`../CHANGELOG.md`](../CHANGELOG.md) | 版本變更紀錄（Unreleased 逐項） | 持續更新 |
| [`LICENSE-CC-BY-4.0.md`](LICENSE-CC-BY-4.0.md) | 文件授權 CC BY 4.0 與第三方資料授權註記（程式碼 Apache-2.0 見根目錄 `LICENSE`） | — |

## 數學附錄（docs/math/）

| 文件 | 主題 |
|---|---|
| [`math/01-operator-decomposition-error-bounds.md`](math/01-operator-decomposition-error-bounds.md) | 算子分解與誤差界 |
| [`math/02-dependency-graph-repair-semantics.md`](math/02-dependency-graph-repair-semantics.md) | 依賴圖修復語意 |
| [`math/03-metrics-and-statistics.md`](math/03-metrics-and-statistics.md) | 指標與統計（誠實指標、Wilson 區間等） |
| [`math/04-governance-axioms-and-counterexamples.md`](math/04-governance-axioms-and-counterexamples.md) | 治理公理與反例 |

## 架構圖與資產

| 路徑 | 是什麼 |
|---|---|
| [`architecture.json`](architecture.json) | 架構圖單一事實來源（一張 JSON 產生動畫 SVG＋互動 HTML，含 provenance 驗證） |
| [`assets/`](assets/) | banner／議場全景／對齊總覽／跑分牆／架構 LIVE（動畫 SVG） |
| [`../platform/index.html`](../platform/index.html) | 議場 LIVE demo（人類 30 席＋AI 30 席，瀏覽器直接開） |
| [`../platform/PLATFORM.md`](../platform/PLATFORM.md) | 平台設計與邊界（機制清單、來源、已知洞） |
| [`../platform/architecture.html`](../platform/architecture.html) | 互動架構圖（點節點看 `file:line` provenance） |

## 跑分與證據

| 路徑 | 是什麼 | 狀態 |
|---|---|---|
| [`../benchmarks/REPORT.md`](../benchmarks/REPORT.md) | 跑分牆數據來源（程式自動產生，勿手改）：12 套，已跑 9、NOT_RUN 3 | 凍結分數，見邊界註記 |
| [`../benchmarks/suites/README.md`](../benchmarks/suites/README.md) | 外部套件註冊表：10 套，2 `MINI_LOCAL`、8 `NOT_RUN`、官方分數 0 | 登記 ≠ 跑分 |
| [`../CLAIMS_AND_LIMITATIONS.md`](../CLAIMS_AND_LIMITATIONS.md) | 主張與限制（支持的主張 vs 非主張） | — |
| [`../EVIDENCE_MATRIX.md`](../EVIDENCE_MATRIX.md) | 主張—證據對照表 | — |
| [`../REPRODUCIBILITY.md`](../REPRODUCIBILITY.md) | 重跑指令與預期輸出 | — |
| [`../NON_PUNITIVE_GOVERNANCE_NOTE_v0.1.md`](../NON_PUNITIVE_GOVERNANCE_NOTE_v0.1.md) | 非懲罰治理與言論保障說明 | — |

## 根目錄其他文件（歷史／提案層）

`EXECUTIVE_SUMMARY.md`、`PROPOSAL_DRAFT.md`、`AUDIT_TEST_SPEC_v0.1.md`、
`R_LAYER_DESIGN_NOTE_v0.1.md`、`LOG_SUPPORTED_CLAIMS_v0.1.md`、
`MODIFICATION_LOG.md`、`CONTRIBUTORS.md`，以及 `agent_governance/`、
`application_narrative/`、`cyber_safety/`、`releases/` 下的歷史材料。
這些是提案與歷史層，現行狀態以 README 真數字、CHANGELOG 與本索引為準；
凍結分數不得讀作現行 HEAD 輸出。

## 數字怎麼查證

```bash
python3 -m unittest discover -s tests   # 測試數（2026-12-25 實跑 240，全過）
python3 tools/benchmark_report.py       # 重產 benchmarks/REPORT.md 與跑分牆
git status                              # 跑完檢查有無寫檔副作用
```

| [`STANDARDS_CROSSWALK.md`](STANDARDS_CROSSWALK.md) | 十標準對照表（分母40，對照≠合規） | 2026-12-25 |

| [`PROV_GRAPH.md`](PROV_GRAPH.md) | PROV來源圖與半環標註 | 2026-12-25 |

| [`FORMAL_VERIFICATION.md`](FORMAL_VERIFICATION.md) | 形式驗證介面與證據等級 | 2026-12-25 |

| [`ADVERSARIAL_REGISTRY.md`](ADVERSARIAL_REGISTRY.md) | 對抗測試登記20類 | 2026-12-25 |

| [`FAIRNESS_AND_CARDS.md`](FAIRNESS_AND_CARDS.md) | 公平指標/epsilon帳本/Model Cards | 2026-12-25 |
