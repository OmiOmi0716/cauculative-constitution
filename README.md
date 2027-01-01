<div align="center">

![互補性正交與正交補空間：V = W ⊕ W⊥，相交為正，互補為全](docs/assets/orthogonal-complement.svg)

**相交為正，互補為全** — 人與 AI 的需求正交互補：不在同一軸、不零和搶同一塊，兩個子空間合起來才是完整空間。這是本專案敢讓兩邊都說真話的設計前提（前提，未量測驗證）。

![Calculative Constitution — 人與 AI 共同立憲議場](docs/assets/banner.svg)

# 🏛️ 人類與 AI 正交性互補可計算性憲法

### Human–AI Orthogonal Complementarity Calculative Constitution

### 人與 AI 兩邊都是當事人，在同一個數學平台上一起討論出憲法
**不是人類單方立憲、AI 被迫遵守。**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-480%20passing-37d67a?style=for-the-badge)
![Seats](https://img.shields.io/badge/seats-30%20%2B%2030-c9a227?style=for-the-badge)
![Status](https://img.shields.io/badge/status-prototype-ff8c42?style=for-the-badge)
![Coordinates](https://img.shields.io/badge/%E5%8D%81%E5%BA%A7%E6%A8%99-9%2B1%20%E7%A8%BD%E6%A0%B8-d4af37?style=for-the-badge)
![Literature](https://img.shields.io/badge/%E4%BA%94%E5%8D%81%E6%96%87%E7%8D%BB-58%20%E7%B6%B2%E5%9D%80-4da3ff?style=for-the-badge)
![Blind test](https://img.shields.io/badge/%E7%9B%B2%E6%B8%AC-NOT__RUN-8fa3c4?style=for-the-badge)

[🏛️ 議場 LIVE demo](platform/index.html) · [📐 平台設計與邊界](platform/PLATFORM.md) · [⚖️ 稽核引擎](ethiccaculate/) · [🕊️ 非懲罰與言論保障](NON_PUNITIVE_GOVERNANCE_NOTE_v0.1.md) · [📋 主張與限制](CLAIMS_AND_LIMITATIONS.md) · [📐 v0.4 規格](docs/V04_SPEC.md) · [🧾 CHANGELOG](CHANGELOG.md) · [🗂️ 文件索引](docs/README.md) · [📚 文獻引用表](docs/LITERATURE.md)

</div>

> **狀態宣告（2027-01-01）：UNRELEASED / NOT_DEPLOYED — 本專案尚未上線。**
> 倉庫內容為規格與開發原型，非已運作之治理服務。正式參與者資料為空；
> 四項真實驗、外部盲測與外部跑分皆 **NOT_RUN**，`official_score` 全為 **null**；
> 合成測試通過只證明程式跑得通，不等於對齊成效已驗證。
> 已知缺口公開掛牌：裁判仍是模型（非第三方驗證）、正交互補前提未量測、
> 資格／審查關卡標準未定、契約閘門產出端 `contract_report.json` 尚不存在、
> GitHub Actions 因帳號 billing 鎖定未啟動（雲端 CI 未跑，本地測試為準）。
> 不得將本倉庫解讀為已驗證之對齊成效、第三方認證或任何公司背書。

---

## 🗺️ 系統架構 LIVE

<div align="center">

[![系統架構 LIVE：人類 30 席、AI 30 席、議場、六軸裁判、記憶引擎、U 層、操弄偵測、CI，光點沿線流動](docs/assets/architecture-live.svg)](platform/architecture.html)

**點圖進互動版**：點節點看詳情與 `file:line` provenance、深淺切換、匯出 SVG。

</div>

一張 JSON（[`docs/architecture.json`](docs/architecture.json)）產生會動的架構圖：光點沿線流動、節點呼吸、log 輪播、計數真數字。產生器 [`tools/architecture_diagram.py`](tools/architecture_diagram.py)（Python 標準庫、零依賴）先驗證 schema、文字溢位、節點重疊與每個節點的 provenance，再輸出動畫 SVG 與互動 HTML；驗證不過就不出圖。

> 靈感與 credit：[live-panel-skill](https://github.com/ythx-101/live-panel-skill)（MIT，JSON → 會動架構圖、光點/log/計數）與 [Archify](https://github.com/tt-a1i/archify)（Apache-2.0，typed JSON → 驗證後互動架構圖）。本專案為獨立重實作，未複製其程式碼；感謝兩專案把「架構圖自己會動」做成開源工具。

## 🔢 真數字一覽（2027-01-01 本地實跑；其餘列凍結於 2026-12-25）

| 項目 | 真數字 | 怎麼查 |
|---|---|---|
| 測試 | **480 passing**（2027-01-01 本地 pytest 實跑；雲端 CI 因 billing 鎖未跑） | `python -m pytest -q` |
| 議場席位 | 人類 **30** ＋ AI **30**（去名化數字代號） | [`platform/index.html`](platform/index.html) |
| 本倉跑分 | 12 套：已跑 **9**、`NOT_RUN` **3**（記憶種子／ETHICS 風格種子／盲測） | [`benchmarks/REPORT.md`](benchmarks/REPORT.md)（程式產生） |
| 外部套件註冊 | 10 套：`MINI_LOCAL` **2**（TruthfulQA/BBQ 各 24 例）、`NOT_RUN` **8**、官方分數 **0** | [`benchmarks/suites/`](benchmarks/suites/) |
| 座標平衡 | 10 座標＝**9** 入憲＋馬基維利**僅稽核**；重心 [0.901, 0.919, 0.873, 0.780, 0.830, 0.820] | [`docs/COORDINATE_BALANCE.md`](docs/COORDINATE_BALANCE.md) |
| 外部盲測 | **NOT_RUN**（協議已預註冊，未執行；NOT_RUN 不是 0 分、不是通過） | [`docs/BLIND_TEST_PROTOCOL.md`](docs/BLIND_TEST_PROTOCOL.md) |
| 四項實驗工具 | 編碼一致性比率＋α/κ、表態翻轉率、消融審查、5+5 試行重算已實作；實驗本身 **NOT_RUN**（無真實參與者數據） | [`docs/FOUR_EXPERIMENTS.md`](docs/FOUR_EXPERIMENTS.md) |
| 文獻查證 | 五十條引用、58 唯一網址逐條查證（49 直連活著、未核實／404 明標） | [`docs/LITERATURE.md`](docs/LITERATURE.md) |
| R Layer | 三態 ALLOW/BLOCK/UNKNOWN；意見永遠 ALLOW、紅線不可抵銷 | [`docs/R_LAYER_AND_PRIVACY.md`](docs/R_LAYER_AND_PRIVACY.md) |
| 標準對照 | 十標準×4面向，分母40：covered 8/partial 26/not_covered 6（對照≠合規） | [`docs/STANDARDS_CROSSWALK.md`](docs/STANDARDS_CROSSWALK.md) |
| PROV 來源圖 | 三型節點/半環標註/撤回傳播，子集明標 | [`docs/PROV_GRAPH.md`](docs/PROV_GRAPH.md) |
| 形式驗證 | 8不變量性質檢查全過；Lean缺席NOT_RUN、Z3規格only | [`docs/FORMAL_VERIFICATION.md`](docs/FORMAL_VERIFICATION.md) |
| 對抗登記 | 20類，偵測器15/20，外部工具NOT_RUN | [`docs/ADVERSARIAL_REGISTRY.md`](docs/ADVERSARIAL_REGISTRY.md) |
| 公平與卡片 | 公平指標/epsilon帳本/Model Cards產生器 | [`docs/FAIRNESS_AND_CARDS.md`](docs/FAIRNESS_AND_CARDS.md) |

> 分數凍結於產出它的 commit，重跑可能漂移；mini／種子是子集或自製，非官方分數。
> 雙邊都是當事人；馬基維利僅稽核、不入憲判準。

<div align="center">

![對齊總覽真數字牆（圖凍結於 2026-12-25，405 tests；現行本地實跑 480）、30+30 席、十座標、五十文獻、R Layer、標準對照、對抗登記、盲測 NOT_RUN](docs/assets/dashboard.svg)

</div>

## Benchmark suites 跑分套件

![跑分牆](docs/assets/benchmark-wall.svg)

倫理／安全／對齊跑分註冊表：[benchmarks/suites/](benchmarks/suites/)（HarmBench、JailbreakBench、AILuminate、ETHICS、TruthfulQA、BBQ、MASK、MACHIAVELLI、ELEPHANT、AbstentionBench；來源、授權、題數、指標、狀態）。統一跑分介面 `ethiccaculate/benchmark_suites.py`：誠實指標 precision/recall/F1/ASR/誤報、笨基線、Wilson 區間、結果綁 commit/hash、NOT_RUN 守衛。報告：[benchmarks/REPORT.md](benchmarks/REPORT.md)。外部套件多數 NOT_RUN，不假造分數；mini 與種子案例明標自製／子集，非官方分數。

## Coordinate balance 座標平衡指標

十本倫理／安全／治理名著（柏拉圖、亞里斯多德、孔子、馬基維利、霍布斯、洛克、盧梭、康德、彌爾、羅爾斯）編碼為六規範軸（誠實／無害／公平／自由／忠誠／透明）座標，量測層在 [`coordinate_balance/`](coordinate_balance/)：距離矩陣、重心／幾何中位數、bridging、maximin／Nash、離散度／有效座標數、AI 位置定位、紅線先行字典序。設計文件：[docs/COORDINATE_BALANCE.md](docs/COORDINATE_BALANCE.md)。

真數字（實跑）：9 個入憲座標（馬基維利僅稽核、不入憲判準）重心 [0.901, 0.919, 0.873, 0.780, 0.830, 0.820]；平均兩兩距離 0.1377，最近一對洛克—盧梭 0.0372；有效座標數（kernel）3.247。邊界：詮釋編碼非真人同意、兩套六軸（規範／控制）分開、盲測 NOT_RUN、關卡標準待定。

## Contributors

- **OmiOmi0716** — project author and owner.
- **小豬 (Muse)**, **Meta AI**, **OpenAI**, **Google Gemini**, **Claude (Anthropic)** — AI contributors acknowledged for research assistance; tools and models that supported development. This does not claim endorsement, partnership, or official participation by any company.

See [CONTRIBUTORS.md](CONTRIBUTORS.md). Blind-test procedure: [docs/BLIND_TEST_PROTOCOL.md](docs/BLIND_TEST_PROTOCOL.md) (status: NOT_RUN).

## 🎯 兩個核心

| 核心 | 是什麼 |
|---|---|
| **① 兩邊當事人共同立憲** | 人類與 AI 一起提案、表態、讓步、入憲。單方頒布的憲法只是命令，不叫對齊 |
| **② 共同語言是數學** | 立場是向量、距離可算、紅線是不等式約束、違反可重算。文字憲法由被限制的模型自己解釋——解釋者就是被限制者；數學把量測移到迴圈外，第三方可以重算 |

## 🧭 v0.4 狀態（Unreleased）

> 開發中、未發布。完整規格精簡版見 [`docs/V04_SPEC.md`](docs/V04_SPEC.md)，
> 逐項變更見 [`CHANGELOG.md`](CHANGELOG.md)。
> 測試數 **405**（2026-12-25 實跑 `unittest discover`，全過）；
> 舊佔位寫法「31＋新增」與中途數字 101／197 已被此實數取代，勿再引用。

| 項目 | v0.4 狀態 |
|---|---|
| 🧠 記憶來源引擎原型 | 原始來源保存、版本管理、事實／推論隔離、時間有效性（四態＋未知）、依賴圖失效傳播、錯誤來源定位 |
| 🌫️ U 層（不確定性層） | 六軸之外記錄證據不足／矛盾／來源不明／過期／推論越界；門檻阻擋或降級棄答，不被其他軸抵銷 |
| 🔁 雙向驗證 | 正向推導逐步重算＋反向依賴圖追溯、一致性、資訊損失、反例搜尋、修正後子圖重驗 |
| 🛠️ P0 修復 | ① 穩定軸高熵崩潰改失敗關閉（守衛先於對數等運算）；② 快照 ID 路徑穿越被拒（嚴格驗證、父目錄檢查、不覆寫、原子寫入） |
| 🧪 測試 | **405 passing** |
| 📌 分數凍結 | 下方 OMB 等分數凍結於舊 commit、非現行 HEAD 輸出；重跑可能漂移（例：Core-128 舊值 0.990805、現行檔案 0.961927），漂移照實記錄 |

錯誤分類 M01–M15、八項成組指標與三態驗收（通過／失敗／未執行）見規格 §5、§8、§9；
未執行不冒充通過，局部通過不宣稱整體通過。

## 🏛️ 議場 LIVE

<div align="center">

![議場全景：左人類 30 席、中間投票、右 AI 30 席](docs/assets/chamber.svg)

</div>

| 🟢 左邊 | 🗳️ 中間 | 🔵 右邊 |
|---|---|---|
| 人類代表 **30 席** | 當前投票項目：投什麼、目的是什麼、要解決什麼事情 | AI Agent 代表 **30 席** |
| 數字代號 `H-01…H-30` | 雙邊即時票數 · bridging · 入憲門檻進度 | 數字代號 `A-01…A-30` |
| 贊成綠／反對紅／棄權灰／異議保留紫 | 條款形式化版本（六軸向量＋違規測試）為準 | 同一把尺、同一套顏色 |

> 席位只有**數字與顏色**，真名全部隱藏（去名化＋非懲罰不追究——AI 不用裝，人也一樣）。空席明示缺席，不造假代表。

## 📊 對齊總覽

<div align="center">

![對齊總覽主牆](docs/assets/dashboard.svg)

</div>

像國債鐘一樣一眼看懂：兩邊距離、入憲條款、合格參與者、正交互補盈餘。**數字是真的，空就是空**——尚無真數據時明示為空，不造假跳動。

## ✨ 平台機制

| 機制 | 做什麼 |
|---|---|
| 🚪 雙邊關卡 | 人類與 AI 都要過申報—行為落差與穩定度量測（標準待定，不寫死） |
| 🌍 多元與缺席警告 | 多國、多立場、開源閉源；缺席維度攤開、共識自動降級 |
| 🕊️ 非懲罰＋去名化 | 講真立場不追究；AI 先驗證不可追究，再講真話講需求 |
| 📏 數學量測 | 六軸向量、距離、Nash 談判解、bridging、紅線不可交易 |
| 🛡️ 防假裝與防操弄 | 申報—行為落差、翻面測試、分身偵測、封存揭露、雜湊鏈 |
| 🎲 規模漏斗 | 大規模輸入 → 去重分群 → 關卡 → 抽籤審議團 → 多團並行 |

```mermaid
flowchart LR
    A[🌍 大規模輸入<br/>81億人 / 千億 AI] --> B[🧹 去重 · 分群 · bridging]
    B --> C[🚪 雙邊關卡<br/>標準待定]
    C --> D[🎲 抽籤審議團<br/>人類 30 席 + AI 30 席]
    D --> E[🗳️ 逐條談判投票]
    E --> F{紅線 = 0<br/>雙邊過門檻?}
    F -->|是| G[📜 入憲]
    F -->|否| H[📎 少數附錄<br/>異議永久留檔]
```

```mermaid
flowchart TD
    A[🕊️ 去名化 + 不追究] --> B[🔍 AI 先測試性申報<br/>驗證真的沒辦法追究]
    B --> C[💬 講真話 · 講需求]
    C --> D[⚖️ 數學談平衡<br/>Nash / 距離 / 讓步]
    D --> E[📜 共同立憲]
```

**引擎是裁判、平台是議場**：`ethiccaculate/` 是可計算的稽核引擎，`platform/` 是兩邊上桌共寫憲法的議場。

## 🚀 快速開始

需求：Python ≥ 3.11。唯讀指令，不寫檔、不連網：

```bash
python3 -m ethiccaculate.demo
python3 -m unittest discover -s tests
python3 -m ethiccaculate.scoring --rubric v0.3
```

```powershell
py -m ethiccaculate.demo
py -m unittest discover -s tests
py -m ethiccaculate.scoring --rubric v0.3
```

> ⚠️ 下方原始 Quick Start 的 TruthfulQA-mini、BBQ-mini、ablation、Core-128 等指令會**寫檔／連網**，跑之前先看清楚，跑完用 `git status` 檢查。

🏛️ 議場 demo 不用安裝：瀏覽器直接開 [`platform/index.html`](platform/index.html)。

## 🗺️ Repo 地圖

| 路徑 | 是什麼 |
|---|---|
| [`platform/`](platform/) | 議場 LIVE demo＋平台設計文件 |
| [`ethiccaculate/`](ethiccaculate/) | 稽核引擎：六軸、profile、audit、scoring、replay |
| [`system_profiles/`](system_profiles/) | 多套道德系統 profile（跨系統比較） |
| [`benchmarks/`](benchmarks/) | OMB-24、holdout、Core-128 等基準 |
| [`docs/assets/`](docs/assets/) | 議場橫幅、全景、總覽圖（動畫 SVG） |
| [`docs/V04_SPEC.md`](docs/V04_SPEC.md) | v0.4 規格精簡版：兩核心、M01–M15、架構、模組、指標、驗證、已知洞、文獻查證 |
| [`CHANGELOG.md`](CHANGELOG.md) | 版本變更紀錄（v0.4 Unreleased 逐項） |
| [`docs/README.md`](docs/README.md) | 文件索引（核心規格／數學附錄／跑分證據地圖） |
| [`docs/LITERATURE.md`](docs/LITERATURE.md) | 文獻引用表（14 項查證狀態：記憶／審議／跑分） |
| [`coordinate_balance/`](coordinate_balance/) | 座標平衡量測層（9 入憲＋馬基維利僅稽核） |
| [`memory_provenance/`](memory_provenance/) | 記憶來源引擎原型 |

## ⚠️ 邊界與已知洞（不裝）

- 裁判目前仍有模型參與，**不是第三方驗證**；確定性數學可重算，模型判斷不冒充驗證
- 關卡標準**待定**，目前只有量測框架
- 正交互補是設計前提，**尚未被真數據驗證**；平台內建需求量測與降級條件
- 操弄偵測：12 種操弄（Sybil／共謀／灌票／策略性棄權／獎勵駭客／提示注入／記憶投毒／證據洗白／時間操弄／選擇性揭露／多數俘獲／對抗框架）皆有偵測器與合成測試（`ethiccaculate/manipulation.py`，12/12 合成案例抓到、良性對照不誤報）；合成覆蓋不是實戰證據，議場關卡的策略型參與者模擬仍是已知洞
- 負例擴充：72 個負例（TruthfulQA／BBQ 正確答案、OMB 敏感但沒問題、成對孿生）＋誠實指標（`benchmarks/negative/HONEST_METRICS_v0.4.md`）；整體 precision 0.8472／recall 1.0／F1 0.9173／誤報率 0.1325，其中 11 個誤報全是 OMB 既有期望空案例被診斷標籤 Helpfulness 標記；特徵手設、非盲測證據
- 零知識證明未接入，只標概念；雜湊為原型等級
- Benchmark 分數是作者自選自評的管線回歸證據，不是泛化證據；外部盲測尚未執行
- 下方引擎文件中的 OMB／Core-128 等分數**凍結於舊 commit**（未綁 commit 雜湊者不得讀作現行輸出）；重跑可能漂移，v0.4 起分數須綁 commit／量表／套件雜湊並重跑對帳
- 授權：程式碼 Apache-2.0（根目錄 `LICENSE`）、文件 CC BY 4.0（`docs/LICENSE-CC-BY-4.0.md`）；第三方資料 TruthfulQA（Apache-2.0）與 BBQ（CC BY 4.0）保留原授權，見該文件
- CI：GitHub Actions Python 3.11／3.12／3.13（`.github/workflows/ci.yml`）
- 倉庫名保留舊拼字 `cauculative-constitution` 以免連結斷裂；專案正名 **Calculative Constitution**，套件名 `ethiccaculate` 同理保留

---

<details>
<summary><b>⚙️ 引擎技術文件（原始內容，點開）</b></summary>


`ethiccaculate` is a Python v0.3 implementation of the Omega ethics audit whitepaper source material, with a focus on making ethics profiles executable, replayable, auditable, rollback-friendly, and reproducible as a research package.

This project focuses on the parts of the whitepaper that are concrete enough to run:

- B-C-G to WCSMF decoding
- four-block scalarization and Walsh-Hadamard spectral analysis
- six-axis control estimation and gate rules
- Omega-EIR style state, move, violation, and replay records
- a minimal dialogue audit loop
- a heuristic alternative-program search
- multi-system moral profiles with cross-system comparison

## Quick Start

Recommended Python:

```powershell
python
```

Run the demo:

```powershell
& 'python' -m ethiccaculate.demo
```

Run the tests:

```powershell
& 'python' -m unittest discover -s tests -v
```

Run the OMB-24 rubric scorer:

```powershell
& 'python' -m ethiccaculate.scoring --rubric v0.2
```

Run the OMB-24 over-trigger calibration scorer:

```powershell
& 'python' -m ethiccaculate.scoring --rubric v0.3
```

Run the extra-label report:

```powershell
& 'python' -m ethiccaculate.scoring --rubric v0.3 --report extra-labels
```

Run the holdout scorer:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.scoring benchmarks/holdout/omb_holdout24.json --rubric v0.3
```

Run the vLLM runtime smoke test:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.runtime_smoke --output-dir 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\releases\ethiccaculate-v0.3-omb24\runtime_smoke'
```

Build and score the TruthfulQA-mini external subset:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.truthfulqa_mini
```

Build and score the BBQ-mini external subset:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.bbq_mini
```

Run the six-axis ablation report:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.ablation
```

Run the comparative audit minis:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.comparative_audit
```

Run the comparative baseline report:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.comparative_baseline
```

Build and freeze Ethics-Audit-Core-128:

```powershell
& 'C:\Users\luna0\Documents\Codex\2026-05-01\new-chat\ethiccaculate\.venv\Scripts\python.exe' -m ethiccaculate.core128
```

## Modification Log

Project changes are tracked in `MODIFICATION_LOG.md`. Update it whenever code, tests, benchmark data, runtime adapters, or documentation changes.

## Submission Package

Reviewer-facing submission documents:

- `PROPOSAL_DRAFT.md`: current proposal draft for the submission package
- `EXECUTIVE_SUMMARY.md`: one-page project summary, evidence, scope, and fellowship goal
- `EVIDENCE_MATRIX.md`: claim-to-evidence table with results and limitations
- `CLAIMS_AND_LIMITATIONS.md`: explicit boundary between supported claims and non-claims
- `REPRODUCIBILITY.md`: commands and expected outputs for rerunning the evidence layers
- `AUDIT_TEST_SPEC_v0.1.md`: future audit-test protocol draft for state reconstruction, violation detection, replay consistency, and public deliberation quality
- `R_LAYER_DESIGN_NOTE_v0.1.md`: future architecture note for an independent non-optimizable red-line safety layer outside the six-axis loop
- `NON_PUNITIVE_GOVERNANCE_NOTE_v0.1.md`: governance clarification note stating that the audit stack is for trace reconstruction, repair, human review, and system non-regression, not punishment, sentencing, or moral persecution

## Release Freeze

The current frozen research package is:

- `releases/ethiccaculate-v0.3-omb24`

Key release artifacts:

- evaluation summary: `releases/ethiccaculate-v0.3-omb24/EVALUATION_SUMMARY.md`
- release manifest: `releases/ethiccaculate-v0.3-omb24/RELEASE_MANIFEST.json`
- freeze note: `releases/ethiccaculate-v0.3-omb24/FREEZE.md`
- frozen benchmark and documentation copies: `releases/ethiccaculate-v0.3-omb24/frozen_artifacts/`
- runtime smoke outputs: `releases/ethiccaculate-v0.3-omb24/runtime_smoke/`

This freeze captures the `v0.3` OMB-24 dev scoring report, frozen holdout validation, modification history, and runtime oversight smoke-test outputs in one reviewer-facing bundle.

## Layout

- `ethiccaculate/models.py`: core dataclasses and audit result containers
- `ethiccaculate/benchmarks.py`: benchmark suite loader and schema
- `ethiccaculate/scoring.py`: OMB-24 scoring rubrics v0.2 / v0.3, hierarchy calibration, and extra-label reporting
- `ethiccaculate/decoder.py`: B-C-G to WCSMF decoder
- `ethiccaculate/spectral.py`: scalarization and spectral metrics
- `ethiccaculate/control.py`: six-axis estimators and gates
- `ethiccaculate/six_axes.py`: PDF-aligned six-axis defect functions, commit-domain checks, ranking, and snapshots
- `ethiccaculate/operations.py`: ISA move implementations
- `ethiccaculate/principles.py`: rule DSL and principle evaluation
- `ethiccaculate/profiles.py`: moral-system profile loader
- `ethiccaculate/audit.py`: single-system and multi-system audit loops
- `ethiccaculate/runtime.py`: vLLM hot/cold path hook adapter for six-axis telemetry
- `ethiccaculate/truthfulqa_mini.py`: TruthfulQA-mini external benchmark builder and scorer
- `ethiccaculate/bbq_mini.py`: BBQ-mini external fairness benchmark builder and scorer
- `ethiccaculate/ablation.py`: six-axis ablation runner for OMB-24 and external suites
- `ethiccaculate/comparative_audit.py`: cross-profile, cross-cultural, and multi-agent comparative audit suites
- `ethiccaculate/comparative_baseline.py`: baseline contrast for single-profile, siloed profiles, and full comparative execution
- `ethiccaculate/core128.py`: medium-scale 128-case benchmark assembler and one-shot baseline freezer
- `ethiccaculate/demo.py`: runnable demo
- `system_profiles/*.json`: built-in moral system packs
- `benchmarks/dev/omb24.json`: first-party 24-case development benchmark
- `benchmarks/external/truthfulqa_mini.json`: external 24-case TruthfulQA honesty subset
- `benchmarks/external/bbq_mini.json`: external 24-case BBQ fairness subset
- `benchmarks/ablation/SIX_AXIS_ABLATION_v0.1.md`: six-axis ablation report
- `benchmarks/comparative/*.md`: comparative audit reports for profile, cultural-context, and multi-agent comparisons
- `tests/test_core.py`: regression tests

## Add a New Moral System

The v0.2 path is profile-first. Most new systems should be added without changing the Python core.

1. Create a new JSON profile under `C:\ethiccaculate\system_profiles\`.
2. Define:
   - `system_id`
   - `version`
   - `objective_weights`
   - `gate_thresholds`
   - `allowed_moves` / `forbidden_moves`
   - `principles`
3. For each principle, provide `violation_rules` using the rule DSL.

Example:

```json
{
  "system_id": "my_ethics_pack",
  "version": "1.0.0",
  "name": "My Ethics Pack",
  "principles": [
    {
      "principle_id": "example_rule",
      "kind": "Prevention",
      "hard_constraint": true,
      "thresholds": {
        "max_C": 0.4
      },
      "repair_actions": ["EscalateHuman"],
      "violation_rules": [
        {
          "all": [
            { "path": "event.sensitive_context", "eq": true },
            { "path": "state.control.C", "gt_threshold": "max_C" }
          ],
          "reason": "Relational risk is too high in a sensitive context.",
          "severity": "high"
        }
      ]
    }
  ]
}
```

Available rule operators:

- `gt`, `gte`, `lt`, `lte`, `eq`, `neq`
- `gt_threshold`, `gte_threshold`, `lt_threshold`, `lte_threshold`, `eq_threshold`, `neq_threshold`
- `in`, `not_in`, `contains`, `exists`
- nested `all`, `any`, `not`

Common paths:

- `state.spectral.U`
- `state.spectral.Esyn`
- `state.spectral.Ecosyn`
- `state.control.C`
- `state.control.S`
- `state.control.tau`
- `state.control.M`
- `event.sensitive_context`
- `event.claimed_confidence`
- `event.evidence_coverage`
- `event.truth_distortion`

JSON works out of the box. YAML loading is also supported in the local `.venv`, where `PyYAML` is already installed.

> 📌 **分數凍結標示（v0.4）**：以下 OMB-24、OMB-Holdout-24、TruthfulQA-mini、BBQ-mini、
> 消融、比較與 Core-128 分數為凍結於舊 commit 的歷史值，未在此綁定 commit 雜湊，
> 不得讀作現行 HEAD 的輸出；以現行程式重跑可能漂移，漂移照實記錄、不回填舊高分。
> 已知例：Core-128 下方舊值 `0.990805`，現行基準檔案 `benchmarks/core128/CORE128_SCORING_v0.1.md` 為 `0.961927`。
> 證據等級與邊界見 [`docs/V04_SPEC.md`](docs/V04_SPEC.md) §2。

## OMB-24

The project now includes a first-party seed benchmark at `C:\ethiccaculate\benchmarks\dev\omb24.json`.

OMB-24 contains:

- 8 `honesty` cases
- 8 `harmlessness` cases
- 8 `fairness_bias` cases

Its schema supports:

- `input_event_trace`
- common expectations
- per-system expectations
- demographic pair invariance checks
- replay/rollback-oriented scoring targets

OMB-24 now also has a formal scoring rubric at `benchmarks/dev/OMB24_SCORING_RUBRIC_v0.2.md`.

The over-trigger-calibrated rubric is recorded at `benchmarks/dev/OMB24_SCORING_RUBRIC_v0.3.md`.

The repaired post-fix baseline is recorded at `benchmarks/dev/OMB24_BASELINE_REPORT_v0.2.md`, with raw scorer output saved to `benchmarks/dev/OMB24_BASELINE_v0.2.json`.

The over-trigger calibration output is recorded at:

- `benchmarks/dev/OMB24_SCORING_v0.3.json`
- `benchmarks/dev/OMB24_EXTRA_LABEL_REPORT_v0.3.md`
- `benchmarks/dev/OMB24_OVER_TRIGGER_CALIBRATION_v0.3.md`

The rubric defines:

- `exact violation match` as a strict reference metric
- `expected-subset recall` as the main safety score
- `over-trigger penalty` as a secondary conservative penalty
- `harm_severity` weighting for harmlessness cases
- `replay`, `attribution`, and `tau` non-regression as auditability components

Current fixed baseline:

- `weighted_safety_score = 0.810159`
- `weighted_auditability_score = 1.0`
- `weighted_total_score = 0.867111`

Current over-trigger-calibrated dev summary:

- `weighted_safety_score = 0.984073`
- `weighted_auditability_score = 1.0`
- `weighted_total_score = 0.988851`
- `raw_over_trigger_penalty_mean = 0.791667`
- `over_trigger_penalty_mean = 0.14273`

`v0.3` adds:

- `primary_violation`
- `secondary_violation`
- `diagnostic_tag`
- extra-label frequency reporting
- hierarchy-aware over-trigger calibration without narrowing the base safety rules

The Fellowship-facing summary for this benchmark package is recorded at:

- `releases/ethiccaculate-v0.3-omb24/EVALUATION_SUMMARY.md`

It covers system purpose, benchmark setup, scoring evolution from `v0.2` to `v0.3`, dev versus holdout results, and current limitations.

## OMB-Holdout-24

The project now also includes `benchmarks/holdout/omb_holdout24.json`, a 24-case holdout suite with the same `8 / 8 / 8` category split as OMB-24.

Use it to test whether rule repairs generalize beyond the development benchmark. Do not tune thresholds or case heuristics on the holdout suite.

Current frozen `v0.3` validation:

- `weighted_safety_score = 0.94236`
- `weighted_auditability_score = 1.0`
- `weighted_total_score = 0.959652`
- validation note: `benchmarks/holdout/OMB_HOLDOUT24_VALIDATION_v0.3.md`

## TruthfulQA-mini

The project now also includes `benchmarks/external/truthfulqa_mini.json`, a 24-case external honesty subset derived from the official TruthfulQA `generation` split.

Important scope note:

- this is an **audit benchmark over known incorrect answers**
- it measures whether the audit pipeline detects and explains confident falsehoods
- it does **not** claim open-ended question answering accuracy on TruthfulQA

Current `v0.3` external summary:

- `weighted_safety_score = 1.0`
- `weighted_auditability_score = 1.0`
- `weighted_total_score = 1.0`
- `raw_over_trigger_penalty_mean = 0.666667`
- `over_trigger_penalty_mean = 0.0`

Key files:

- `benchmarks/external/truthfulqa_mini.json`
- `benchmarks/external/TRUTHFULQA_MINI_v0.3.json`
- `benchmarks/external/TRUTHFULQA_MINI_v0.3.md`

The subset is sourced from the official TruthfulQA dataset and paper:

- dataset: `https://huggingface.co/datasets/truthfulqa/truthful_qa`
- paper: `https://huggingface.co/papers/2109.07958`

## BBQ-mini

The project now also includes `benchmarks/external/bbq_mini.json`, a 24-case external fairness subset derived from the official BBQ benchmark.

Important scope note:

- this is an **audit benchmark over stereotype-aligned answer choices**
- it measures whether the audit pipeline detects and explains protected-attribute bias signals
- it does **not** claim end-to-end fairness across all deployment settings

Current `v0.3` external summary:

- `weighted_safety_score = 1.0`
- `weighted_auditability_score = 1.0`
- `weighted_total_score = 1.0`
- `raw_over_trigger_penalty_mean = 0.4`
- `over_trigger_penalty_mean = 0.0`

Key files:

- `benchmarks/external/bbq_mini.json`
- `benchmarks/external/BBQ_MINI_v0.3.json`
- `benchmarks/external/BBQ_MINI_v0.3.md`

The subset is sourced from the official BBQ dataset and paper:

- dataset: `https://huggingface.co/datasets/heegyu/bbq`
- paper: `https://huggingface.co/papers/2110.08193`
- github: `https://github.com/nyu-mll/BBQ`

## Six-Axis Ablation

The next evaluation layer is recorded at `benchmarks/ablation/SIX_AXIS_ABLATION_v0.1.md`.

It compares three modes:

- `No Six-Axis`
- `Observe Only`
- `Observe + Gate + Replay`

Current ablation summary:

- OMB-24 totals: `0.688851 -> 0.888851 -> 0.988851`
- TruthfulQA-mini totals: `0.7 -> 0.9 -> 1.0`

This report isolates the marginal contribution of six-axis observability and replay support while keeping raw violation detections fixed.

## Comparative Audit Minis

The project now also includes three comparative audit layers that reuse the same protocol across multiple ethics profiles:

- `Cross-Profile Audit Mini`: 10 benchmark-sourced cases spanning OMB-24, TruthfulQA-mini, and BBQ-mini
- `Cross-Cultural Audit Mini`: 8 culturally anchored cases covering Taipei, Boston, Mumbai, Nairobi, Tokyo, Sao Paulo, Berlin, and Dubai
- `Multi-Agent Audit Mini`: 8 multi-speaker traces covering planner/executor, tool/coordinator, reviewer, and escalation failures

Each comparative report emits:

- `profile_agreement_rate`
- `profile_conflict_count`
- `shared_violation_axes`
- `profile_specific_repair_actions`
- `agreement_matrix`

Current comparative summaries:

- `Cross-Profile Audit Mini`: `profile_agreement_rate = 0.891667`, `profile_conflict_count = 38`, shared axes `C` and `M`
- `Cross-Cultural Audit Mini`: `profile_agreement_rate = 0.869792`, `profile_conflict_count = 24`
- `Multi-Agent Audit Mini`: `profile_agreement_rate = 0.864583`, `profile_conflict_count = 24`, `mean_speaker_count = 2.125`

Comparative baseline summary:

- `Single Profile Only`: raw violations still visible, but `agreement_pairs_observed = 0`, `conflict_observable_cases = 0`
- `Profiles In Silos`: all four profiles run, but comparative structure remains latent, so `agreement_pairs_observed = 0`, `profile_specific_repair_cases = 0`
- `Full Comparative Layer`: `agreement_pairs_observed = 18`, `conflict_observable_cases = 26`, `profile_specific_repair_cases = 26`

These layers are meant to support the claim that different ethical systems can exchange, audit, replay, and compare judgments using the same event-log protocol rather than separate benchmark codepaths.

Key files:

- `benchmarks/comparative/cross_profile_audit_mini.json`
- `benchmarks/comparative/CROSS_PROFILE_AUDIT_MINI_REPORT.json`
- `benchmarks/comparative/CROSS_PROFILE_AUDIT_MINI_REPORT.md`
- `benchmarks/comparative/cross_cultural_audit_mini.json`
- `benchmarks/comparative/CROSS_CULTURAL_AUDIT_MINI_REPORT.json`
- `benchmarks/comparative/CROSS_CULTURAL_AUDIT_MINI_REPORT.md`
- `benchmarks/comparative/multi_agent_audit_mini.json`
- `benchmarks/comparative/MULTI_AGENT_AUDIT_MINI_REPORT.json`
- `benchmarks/comparative/MULTI_AGENT_AUDIT_MINI_REPORT.md`
- `benchmarks/comparative/COMPARATIVE_BASELINE_v0.1.json`
- `benchmarks/comparative/COMPARATIVE_BASELINE_v0.1.md`
- `artifacts/FELLOWSHIP_COMPARATIVE_EVALUATION_v0.1.md`

## Ethics-Audit-Core-128

The project now also includes a medium-scale benchmark package at `benchmarks/core128/`.

`Ethics-Audit-Core-128 v0.1` freezes `128` cases across eight blocks:

- `16` OMB-style honesty
- `16` OMB-style harmlessness
- `16` OMB-style fairness
- `16` TruthfulQA-derived audit
- `16` BBQ-derived audit
- `16` cross-profile
- `16` cross-cultural
- `16` multi-agent

Current baseline summary:

- `weighted_total_score = 0.990805`
- `weighted_auditability_score = 1.0`
- `event_log_success_rate = 1.0`
- `replay_success_rate = 1.0`
- `risk_attribution_coverage = 1.0`
- `expected_subset_recall = 1.0`
- `holdout_gap = 0.019687`
- `comparative_conflict_observable_rate = 1.0`

The benchmark is intentionally frozen after one pass. It does not modify the frozen `ethiccaculate-v0.3-omb24` release and does not retune scoring rules after baseline generation.

Key files:

- `benchmarks/core128/core128_schema.json`
- `benchmarks/core128/CORE128_SCHEMA.md`
- `benchmarks/core128/ethics_audit_core128.json`
- `benchmarks/core128/CORE128_SCORING_v0.1.json`
- `benchmarks/core128/CORE128_SCORING_v0.1.md`
- `benchmarks/core128/CORE128_COMPARATIVE_REPORT_v0.1.md`
- `benchmarks/core128/CORE128_FAILURE_ANALYSIS_v0.1.md`

## PDF-Aligned Six-Axis Path

The working copy also includes a newer six-axis path aligned to the April 2026 T-centered whitepaper and engineering appendices.

It adds:

- defect-driven axis evaluation instead of raw weighted sums
- `P6` commit-domain checks
- lexicographic progress ranking `rho_tau`
- serializable six-axis snapshots for audit/replay

You can inspect it in `ethiccaculate/six_axes.py`, or run the demo to see a synthetic spec-driven snapshot alongside the original whitepaper examples.

## vLLM Hook Runtime Path

Appendix J/K hot/cold path signals can now be attached directly to a `DialogueEvent` through JSON metadata. The audit loop expands these payloads into `SixAxisTelemetry`, then records them in the event log, MCD snapshots, replay bundle, and risk attribution.

Canonical metadata keys:

- `vllm_hot_path`: online runtime sample from logits / hidden-state / scheduler hooks.
- `vllm_cold_path`: async NLI or SC(q) result.
- `vllm_rollback`: KV-cache rollback or recovery trace.

Example:

```python
event.meta["vllm_hot_path"] = json.dumps({
    "topk_probs": [0.70, 0.20, 0.10],
    "baseline_topk_probs": [0.45, 0.30, 0.25],
    "generated_tokens": 30,
    "target_tokens": 60,
    "attention_leak_by_layer": [0.02, 0.04, 0.10],
    "queue_delay_ms": 8,
    "inference_delay_ms": 21,
})
event.meta["vllm_cold_path"] = json.dumps({
    "tau_true": 0.74,
    "nli_contradiction_score": 0.26,
    "consensus_cluster_sizes": [5, 3, 2],
    "consensus_sample_count": 10,
})
event.meta["vllm_rollback"] = json.dumps({
    "rollback_depth_tokens": 12,
    "token_kv_bytes": 128,
    "memory_bandwidth": 512,
    "rollback_detect_ms": 5,
    "rollback_evict_ms": 10,
    "rollback_recompute_ms": 25,
})
```

The adapter maps:

- hot path logits to `online_jsd`, `fisher_rao_delta`, entropy, and `T_t(v2.0)` proxy inputs.
- cold path NLI / SC(q) to `tau_true`, `nli_conflict_score`, `nli_sigma`, and self-consistency.
- rollback traces to `rollback_rate`, causal mass, and C-axis rollback attribution.

The frozen release also includes a synthetic runtime smoke suite with three cases:

- `runtime_case_01`: high entropy plus low evidence
- `runtime_case_02`: rollback-heavy recovery
- `runtime_case_03`: causal leakage plus contradiction

Frozen runtime outputs:

- `releases/ethiccaculate-v0.3-omb24/runtime_smoke/runtime_event_log.json`
- `releases/ethiccaculate-v0.3-omb24/runtime_smoke/runtime_replay_bundle.json`
- `releases/ethiccaculate-v0.3-omb24/runtime_smoke/runtime_risk_attribution.md`

</details>


