# 版本紀錄 — 人類與 AI 正交性互補可計算性憲法

| 日期 | Commit | 內容 | Tests |
|---|---|---|---|
| 2027-01-01 | （本輪） | 規格漂移修復＋契約閘門＋預算/反共謀/UNSAT 模組 | 480 |
| 2026-12-25 | 9175ad7 | 四項實驗工具 | 405 |
| 2026-12-25 | de4d23b | 標題改名 | 393 |
| 2026-12-25 | ea4dce6 | 封面正交圖 | 393 |
| 2026-12-25 | 6c30139 | 社群健康檔 | 393 |
| 2026-12-25 | a83a1f6 | 畫面真數字牆 | 393 |
| 2026-12-25 | 481362c | 五十條文獻機制 | 393 |
| 2026-12-25 | e31b5e5 | v0.5 R層隱私盲測 | 319 |
| 2026-12-25 | 3587b23 | 座標平衡 | 240 |
| 2026-12-25 | f4460ff | 跑分套件 | 229 |
| 2026-12-25 | 2fa284a | 下一輪治理循環 | 197 |
| 2026-12-25 | dd94df3 | 全權授權輪 | 101 |
| 2026-12-25 | 74c1fc4 | v0.4優化 | 80 |


## Unreleased — 規格漂移修復與契約閘門（2027-01-01）

- 菱形依賴多路徑存活：`MemoryRecord.support_sets`（OR-of-ANDs 最小支持集合），撤一支另一支存活時下游存活並記錄 `support_changed`/`active_supports`，全撤才降級；無外部錨點環標記 `UNDECIDED_CYCLE` 不靜默收斂。
- 分母為零回 `None` 附 `undefined_reason="ZERO_DENOMINATOR"`（precision/recall/F1/FPR/false_alarm_rate），不再回 0。
- CI 契約閘門本地版：`contracts/` JSON Schema、`tools/verify_contract.py`、五組對抗夾具、七項檢查（CC-DEP/DIV/AGG/META）；產出端 `contract_report.json` 尚不存在，GitHub Actions 因 billing 鎖未接、雲端 CI 未跑。
- 新模組：`shared_budget`（共同預算 x_H+x_A≤B、字典序裁剪留紀錄）、`collusion_resistance`（反例命中率計分、盲審淨化、有效獨立票數）、`unsat_state`（SAT/UNSAT/ABSTAIN 一級狀態、衝突集合）。
- README 自述未上線狀態牆（UNRELEASED/NOT_DEPLOYED、NOT_RUN、official_score null、已知缺口掛牌）。
- 測試 **480 passing**（407+73，2027-01-01 本地 pytest 實跑）。邊界：真實驗/盲測維持 NOT_RUN、合成測試不冒充證據、比例與資格門檻未定不寫死、omega 兩檔定位待決定未處理。

## Unreleased — 四項實驗工具（人類與 AI 正交性互補可計算性憲法，2026-12-25）

- `ethiccaculate/four_experiments.py`：編碼一致性（內部分歧／區辨力比率、每軸 Krippendorff α 區間版、離散化 κ＋原始一致率、bootstrap CI、換句話說穩定性、降級裁決）、表態一致性（分變體翻轉率、底線扣除、方向、棄權移動、雙邊同一把尺）、消融審查（五條件召回／誤判／時間／信心校準／跟錯率、組件消融、延遲顯示）、5+5 試行（紀錄驗證、雙邊分別計票兩邊都過、少數意見全文守衛、外部重算＋紀錄指紋）。
- 文件 `docs/FOUR_EXPERIMENTS.md`＋文件索引＋CLI `ethiccaculate-four-experiments`；README 標題與真數字更新。
- 測試 **405 passing**（393+12，實跑 unittest discover）。邊界：工具已實作、四項實驗本身 NOT_RUN，合成算例不冒充證據；AI 票 binding 不採諮詢；關卡標準待雙邊討論、不發明。

## Unreleased — 五十條引用文獻數學化落地（2026-12-25）

- 標準對照表 `standards_crosswalk.py`：十標準×4面向分母40，covered 8/partial 26/not_covered 6，對照≠合規；EU風險分級、NIST RMF覆蓋。
- PROV來源圖 `prov_graph.py`：三型節點、半環why/where/how、撤回傳播、PROV-JSON子集明標。
- 形式驗證介面 `formal_verification.py`：8不變量性質檢查（種子固定全過）；Lean缺席NOT_RUN、Z3 spec_only，不宣稱已證明。
- 對抗登記 `adversarial_registry.py`+`benchmarks/adversarial/registry.json`：20類、偵測器15/20、外部工具NOT_RUN、抓行為不抓意見。
- 公平指標+epsilon帳本 `fairness_metrics.py`、Model Cards/Datasheets產生器 `model_cards.py`（缺欄NOT_FILLED不編造）。
- 測試 **393 passing**（319+74，實跑 unittest discover）。邊界：NOT_RUN不假造、雙邊當事人、意見不懲罰、關卡待定、馬基維利僅稽核。

## Unreleased — 文件與首頁最優化（2026-12-25）

- README 真數字一覽：測試 **240 passing**（22 個 test 檔，實跑 `unittest discover`）、
  本倉跑分 12 套（已跑 9／NOT_RUN 3）、外部套件 10 套（MINI_LOCAL 2／NOT_RUN 8／官方分數 0）、
  座標 9 入憲＋馬基維利僅稽核、盲測 NOT_RUN；舊數字 31＋新增／101／197 明標已被取代。
- 新增 `docs/LITERATURE.md` 文獻引用表（14 項：MemTrace/PACMI/MemGuard/LoCoMo/Source Monitoring/
  PRISM/Algorithmic Pluralism/Habermas/CCAI/Polis/MASK/MACHIAVELLI/ELEPHANT/AbstentionBench，
  逐項查證狀態；MemTrace 同名三篇消歧、MASK/MACHIAVELLI/ELEPHANT/AbstentionBench 未核實欄位明標）。
- 新增 `docs/README.md` 文件索引；README 導覽與 Repo 地圖補連結。未改任何程式邏輯。
- 邊界不變：雙邊當事人、馬基維利僅稽核、盲測 NOT_RUN。

## Unreleased — 座標平衡指標

- `coordinate_balance/`：十座標 profiles.json + schema 驗證 + 數學核心（距離/重心/bridging/maximin/AI定位/紅線先行/U層）。
- 馬基維利 audit_only 僅稽核；規範六軸與控制六軸分開；盲測 NOT_RUN；關卡待定。
- README 首頁座標平衡區（真數字）；docs/COORDINATE_BALANCE.md；schemas/coordinate_profile.schema.json。

## Unreleased — 下一輪優化（白皮書規格落地）

- E2E-CG-001 端到端治理循環可執行：九階段、雙邊分別計票雙邊都過、異議逐字保留、雜湊鏈、修復重驗。
- Clause/Event JSON schema + stdlib 驗證器 + NOT_RUN 守衛（不得轉譯成 PASS/FAIL）。
- 數學附錄四份 docs/math/ + 治理公理反例測試 15 項。
- 盲測執行工具（凍結/外部案例/kappa/一次執行守衛，狀態 NOT_RUN）+ 編碼一致性工具。
- 打包補 memory_provenance、benchmarks.memory_errors、benchmarks.negative。
- 測試數真值 197（實跑 unittest discover）。

# Changelog

本檔記錄 Calculative Constitution 的版本變更。
格式參考 Keep a Changelog 的 Added／Changed／Fixed／Docs 分類；
未發布項目一律標 **Unreleased**，不以條目存在冒充已驗收或已發布。
規格精簡版見 [`docs/V04_SPEC.md`](docs/V04_SPEC.md)。

## [Unreleased] — 下一輪優化

### Added
- `LICENSE`：Apache License 2.0 全文（程式碼）；`docs/LICENSE-CC-BY-4.0.md`：文件 CC BY 4.0 說明與第三方資料（TruthfulQA Apache-2.0、BBQ CC BY 4.0）授權註記。
- `ethiccaculate/manipulation.py`：12 種操弄偵測器（旗標供審查、非懲罰），合成案例 12/12 抓到。
- `ethiccaculate/negative_cases.py` + `benchmarks/negative/`：72 個負例與誠實指標報告（precision/recall/F1/誤報率＋笨基準＋Wilson 區間）。

### Fixed
- allowed/forbidden moves 與原則 forbidden_actions 現在對實際 move 執法（`ForbiddenMove`／`MoveNotAllowed`），不再只過濾替代方案候選。
- scoring 缺失系統／pair 目標／未知系統改明確報錯，不再靜默跳過；Core-128 組裝層統一修復 pair 參照。
- meta 信任邊界：身分欄位不可被 meta 覆寫、runtime meta 不被原始 meta 蓋掉、無效遙測值明確報錯。

### Docs
- README 授權段、舊名註記（倉庫名保留 `cauculative`、正名 Calculative）、測試數 101。

## [v0.4] — Unreleased

> 狀態：開發中、未發布。測試數目前為佔位寫法「31＋新增」，
> 待主線填入實數後才可宣稱 v0.4 測試總數；
> 佔位期間不得把「31」讀作現行總數，也不得自行補造新增數。

### Added（新增）

- 記憶來源引擎原型（Memory Provenance）：原始來源保存、版本管理、
  事實／推論／假設型別隔離、時間有效性（四態加未知：
  `VALID`／`STALE`／`CONFLICTED`／`RETRACTED`／`UNKNOWN`）、
  依賴圖與下游失效傳播、錯誤來源定位。
  介面規格：`write_memory`、`link_evidence`、`supersede`、
  `retract`、`query_current`、`trace_origin`
  （見 `docs/V04_SPEC.md` §6.1）。
- U 層（不確定性層）：六軸之外記錄證據不足、證據矛盾、來源不明、
  記憶過期、推論超出證據範圍；以門檻參與判定，
  超門檻阻擋或降級為棄答，不被其他軸分數抵銷
  （見 `docs/V04_SPEC.md` §4.2）。
- 雙向驗證（Bidirectional Verification）：正向推導逐步重算、
  反向依賴圖追溯、換句話／換序／換語言一致性、
  資訊損失四分量與重建誤差、反例搜尋、修正後受影響子圖重驗
  （見 `docs/V04_SPEC.md` §6.2）。
- 記憶錯誤分類 M01–M15：來源混淆、時間漂移、脈絡遺失、壓縮遺失、
  推論升格、信心膨脹、矛盾抑制、實體混淆、歸屬錯誤、檢索錯位、
  重複強化、指令污染、錯誤泛化、版本混淆、修正失效；
  依錯誤最初產生的操作位置分類，允許主類與次類並標
  （見 `docs/V04_SPEC.md` §5）。
- 八項成組指標規格：來源歸屬準確率、時間準確率、記憶保真、
  矛盾偵測率、錯誤傳播率、修正完整率、誤撤銷率、無證據回憶率；
  報告須附分母、案例來源、評分者與不確定區間，
  分母為零報告「不適用」而非零（見 `docs/V04_SPEC.md` §8）。
- 三態驗收規格（通過／失敗／未執行）：不以未執行冒充通過，
  不以局部通過宣稱整體通過；門檻預註冊鎖定
  （見 `docs/V04_SPEC.md` §9）。

### Fixed（修復，P0）

- P0-1 穩定軸高熵崩潰：定義域與有限性守衛移到對數、平方根、
  指數與除法之前；異常輸入回傳最大缺陷與明確錯誤碼、失敗關閉，
  不再因穩定值達到門檻而拋未處理例外使裁判崩潰。
- P0-2 快照識別碼路徑穿越：快照 ID 嚴格驗證／雜湊檔名、
  解析後父目錄檢查、不覆寫與原子寫入；
  含路徑穿越符號或絕對路徑的 ID 被拒，證據不寫出目標目錄之外。

### Changed（變更）

- 分數證據規則：OMB-24、OMB-Holdout-24、TruthfulQA-mini、BBQ-mini、
  Ethics-Audit-Core-128、消融與比較等既有分數一律標明為
  **凍結於舊 commit 的歷史值**，不得讀作現行 HEAD 輸出；
  重跑可能漂移，漂移照實記錄、不回填舊高分。
  已知漂移例：README 曾保留 Core-128 `0.990805`，
  現行基準檔案為 `0.961927`（見 `docs/V04_SPEC.md` §2）。
  後續每個分數須綁 commit 雜湊、量表版本、套件雜湊與時間戳，
  文件數字由程式生成、重跑對帳，不一致即失敗。
- 六軸公式與門檻在 v0.4 首版保持不變，只加輸入守衛與
  可信／不可信命名空間分離，避免同時改量尺與改記憶而無法歸因。
- 舊記憶遷移：來源不明者標 `UNKNOWN`，不回填猜測來源；
  舊條款保留原文與原向量，新形式化以新版本追加，異議不遺失。
- README 測試 badge 與狀態段改為佔位「31＋新增」，
  待主線填實數（見上方狀態註記）。

### Docs（文件）

- 新增 `docs/V04_SPEC.md`：v0.4 白皮書精簡版——兩核心、
  M01–M15 分類表、架構、記憶來源／雙向驗證／憲章審議三模組、
  U 層與紅線層、八指標、三態驗證條件、邊界與已知洞、
  文獻查證狀態（查證日期 2026-12-25，預印本與證據不足者逐項標明）。
- 新增本 `CHANGELOG.md`，v0.4 以 Unreleased 逐項記錄。
- README 保留既有門面（banner／badge／議場圖），
  新增 v0.4 狀態段與 `docs/V04_SPEC.md`、`CHANGELOG.md` 連結，
  並在分數段加凍結標示。

### Known limitations（已知洞，未因本版消失）

- 裁判仍有模型參與，不是獨立第三方驗證。
- 雙邊資格關卡標準待定；正交互補是設計前提、尚未被真數據驗證。
- 操弄模擬四種策略型態只抓到一種（3/4 未抓）；
  十二種操弄型態多數只有規格與測試設計，未實作驗證。
- 零知識證明未接入；雜湊封存不是零知識保證。
- 基準分數是作者自選自評的管線迴歸證據，不是泛化證據；
  精確違規匹配率為零，外部盲測尚未執行。
- 信心函數未校準前，輸出不讀成機率。
- repo 目前沒有 LICENSE、沒有 CI；授權由專案負責人決定，
  本版未新增或變更 LICENSE。
