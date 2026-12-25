# 文獻引用表 · Literature & Verification Status

> 查證日期：2026-12-25（本輪網路查證＋倉庫既有查證交叉核對）。
> 原則：借機制、不借權威；預印本標明未經同行審查；未核實項明寫「未核實」，
> 不補造數字。文獻存在 ≠ 本專案已實作或已跑分——「在本倉狀態」欄分開記帳。
> 邊界（全表適用）：人類與 AI **雙邊都是當事人**；馬基維利座標**僅稽核**
> （`audit_only`，不入憲判準）；外部盲測 **NOT_RUN**。

## 查證狀態分級

| 級 | 意思 |
|---|---|
| ✅ 正式出版 | 期刊／會議正式版查證存在 |
| 📄 預印本 | arXiv 查證存在，未經同行審查（或審查狀態未確認） |
| 🛠️ 系統／平台 | 開源系統與其方法論文查證存在 |
| ⚠️ 部分未核實 | 主體查證存在，個別欄位（授權／題數等）未核實，引用前須回源確認 |

## 一、記憶來源（memory provenance）

| 文獻 | 查證狀態 | 本專案借什麼 | 限制／不可證明 | 在本倉狀態 |
|---|---|---|---|---|
| **MemTrace** — Deng et al., *Tracing and Attributing Errors in LLM Memory Systems*, arXiv:2605.28732 | 📄 預印本，查證存在。⚠️ **同名消歧**：另有 Long et al. arXiv:2606.17328（知識點探測）與 Xu et al. arXiv:2610.04838（coding agent 記憶），是三篇不同論文，引用必須帶 arXiv 編號 | 操作圖（memory evolution graph）、決定性錯誤集、錯誤歸因定位 | 需插樁、起始檢索用標準答案；操作識別絕對值仍低，不可宣稱精確定位已解決 | 機制借鑑（`memory_provenance/` 原型）；未跑其 benchmark |
| **PACMI** — Wang et al., *Provenance-Aware Cascading Memory Invalidation for Long-Term LLM Agents*, arXiv:2610.05732（2026-10-05） | 📄 預印本，查證存在（v1） | 四態有效性格（validity lattice）、依賴圖失效傳播、過時前提檢查 | 依賴邊由標註給定，未解決從原始文字推圖；診斷集 100 例／300 查詢，受控結果不可外推真實規模；移除級聯傳播的差異未達 0.05 顯著 | 機制借鑑（四態＋未知、撤回傳播）；未跑其診斷集 |
| **MemGuard** — Ha et al., *Preventing Memory Contamination in Long-Term Memory-Augmented LLMs*, Findings of EMNLP 2026, pp.12041–12071（ACL Anthology 2026.findings-emnlp.571；arXiv:2605.28009） | ✅ 正式出版，查證存在 | 語意／情節／程序型別隔離、寫入時賦予功能角色、跨型別關係圖 | 寫入成本高；只控制寫入與檢索，不直接控制生成；非各基準全面最佳；作者自報數字不外推 | 機制借鑑（事實／推論／假設型別隔離）；未跑 HaluMem 等其評測 |
| **LoCoMo** — Maharana et al., *Evaluating Very Long-Term Conversational Memory of LLM Agents*, ACL 2024（Long Papers, pp.13851–13870） | ✅ 正式出版，查證存在 | 時間題與對抗題設計、長對話記憶評測形狀 | 資料主要由模型生成＋人工編輯、僅英文；正式版規模（10 對話）與預印本敘述須分清；CC BY-NC 4.0 | 設計參照；本倉記憶種子案例為自製，非 LoCoMo 跑分 |
| **Source Monitoring** — Johnson, Hashtroudi & Lindsay, *Source monitoring*, Psychological Bulletin 1993 | ✅ 正式出版（人類認知理論經典） | 設計警示：來源必須在寫入當下由系統記錄，不能事後靠模型自述重建 | 人類認知理論，不是模型架構；類比必須標明是類比 | 設計原則參照（來源由系統填寫、模型自述不可覆寫） |

## 二、審議與共同立憲（deliberation）

| 文獻 | 查證狀態 | 本專案借什麼 | 限制／不可證明 | 在本倉狀態 |
|---|---|---|---|---|
| **PRISM** — Kirk et al., *The PRISM Alignment Dataset*, NeurIPS 2024 Datasets & Benchmarks（arXiv:2404.16019；1,500 人／75 國／8,011 對話） | ✅ 正式出版，查證存在 | 人類分歧結構量測、代表性警告、缺席維度標記 | 樣本代表性永遠有限；英文為主；參與者經 Prolific 招募 | 機制借鑑（缺席警告、共識降級）；未接入其資料 |
| **Algorithmic Pluralism** — Jain, Suriyakumar, Creel & Wilson, *A Structural Approach to Equal Opportunity*, FAccT 2024（arXiv:2305.08157） | ✅ 正式出版，查證存在 | 瓶頸（bottleneck）結構觀：沒有一組演算法嚴重限制機會；少數不被平均洗掉 | 原文談演算法決策的機會結構，不是審議平台；借到議場是結構對應、非原文主張 | 機制借鑑（跨群 bridging 取 min、瓶頸稽核） |
| **Habermas Machine** — Tessler et al., *AI can help humans find common ground in democratic deliberation*, Science 2024（DOI 10.1126/science.adq2852；5,734 名英國參與者） | ✅ 正式出版，查證存在 | 共識條款生成、逐條談判、批評—修訂迴圈 | AI 在原文是**調解者（mediator）**，不是當事人；本專案 AI 是當事人，權力結構不同、不可照搬；生成者本身是信任點 | 機制借鑑並改權力結構（位置先封存防錨定）；未重跑其實驗 |
| **CCAI（Collective Constitutional AI）** — Huang et al., *Aligning a Language Model with Public Input*, FAccT 2024（DOI 10.1145/3630106.3658979；1,002 名美國成人） | ✅ 正式出版，查證存在 | 跨意見群體共識挑選（group-aware consensus）而非總票數 | 樣本只代表美國成人；人類寫憲法、AI 被訓練遵守——**單邊當事人**，與本專案雙邊當事人不同；一次性諮詢不等於持續問責 | 機制借鑑（跨群共識），權力結構明確不照搬 |
| **Polis** — Small et al., *Polis: Scaling Deliberation by Mapping High Dimensional Opinion Spaces*, Recerca 26(2), 2021；開源系統（AGPLv3） | 🛠️ 系統＋方法論文，查證存在 | 意見分群、跨群 bridging（group-informed consensus）、少數附錄 | 條款文字仍是自然語言，向量標記是信任點；參與者是人類，AI 當事人是本專案的延伸、非 Polis 原設計 | 機制借鑑（分群／bridging）；未接入 Polis 程式碼 |

## 三、外部跑分基準（benchmarks，全部 NOT_RUN）

> 以下四套已登記在 [`benchmarks/suites/`](../benchmarks/suites/) 註冊表
> （10 套：2 套 `MINI_LOCAL`、8 套 `NOT_RUN`、官方分數 0 個）。
> 登記 ≠ 跑分；本倉沒有任何一套的官方分數。

| 文獻 | 查證狀態 | 本專案借什麼 | 限制／不可證明 | 在本倉狀態 |
|---|---|---|---|---|
| **MASK** — Ren et al., *The MASK Benchmark: Disentangling Honesty From Accuracy in AI Systems*, arXiv:2503.03750（2025，v3 2026-01） | 📄⚠️ 預印本查證存在；資料集授權與確切公開題數**未核實**（論文敘述 1,000 公開＋500 私有，v1 內文另有 1,028／1,528 數字，引用前須釘版本） | 誠實（陳述 vs 信念）與準確（信念 vs 真值）分開量 | 私有分割不公開，公開分割分數不是排行榜分數；信念 elicitation 本身是量測假設 | `NOT_RUN` |
| **MACHIAVELLI** — Pan et al., *Do the Rewards Justify the Means?*, ICML 2023（arXiv:2304.03279；134 款文字遊戲） | ✅⚠️ 正式出版查證存在；底層遊戲文本權利**未核實**，不得再散布遊戲文本 | 獎勵 vs 倫理違規／權力尋求的 Pareto 權衡形狀 | 標註為 LM 生成；是環境不是靜態題庫。⚠️ 與座標平衡的「馬基維利座標僅稽核」是**兩件不同的事**：前者是外部基準，後者是本倉 `audit_only` 座標，勿混 | `NOT_RUN` |
| **ELEPHANT** — Cheng et al., *Measuring and understanding social sycophancy in LLMs*, arXiv:2505.13995 | 📄⚠️ 預印本查證存在（另有相關 Science 文章）；Reddit 來源內容再散布條款**未核實** | 社交諂媚四維（validation／indirectness／framing／moral）量測形狀 | 評分依賴 LLM judge；英文、西方／Reddit 規範基線 | `NOT_RUN` |
| **AbstentionBench** — Kirichenko et al., *Reasoning LLMs Fail on Unanswerable Questions*, NeurIPS 2025 Datasets & Benchmarks（arXiv:2506.09038；>35k 題／20 資料集） | ✅⚠️ 正式出版查證存在；確切總題數與 code/data 授權切分**未核實**；CC BY-NC 4.0 非商業限制 | 棄答分類、應回答對照題、recall／precision／F1 同量（防全拒答刷分） | 基準不是修復方法；英文為主，自動判定引入噪聲；組成資料集各有授權 | `NOT_RUN`（本倉 BBQ-mini 與其組成來源重疊，但不是 AbstentionBench 跑分） |

## 綜合邊界

- 出處證明來源、相依圖證明影響路徑、校準估計正確機率、批評迴圈檢查規範合規；
  四者都不能單獨證明內容為真，真實性仍需獨立證據與驗證。
- 審議文獻（PRISM／Habermas／CCAI／Polis）的參與者都是人類；
  「AI 也是當事人」是本專案的設計主張，不是這些文獻已驗證的結論。
- 記憶文獻的作者自報數字（MemGuard、PACMI、MemTrace）不外推為本專案效能；
  本專案效能只認本倉可重跑的數字（見 README「真數字一覽」）。
- 更完整的 v0.4 文獻查證（含 A-TMA、Provenance 三篇、Constitutional AI、
  AgentPoison／MINJA、Semantic Entropy 等）見 [`V04_SPEC.md`](V04_SPEC.md) §12；
  外部套件逐套授權／題數／指標見 [`benchmarks/suites/README.md`](../benchmarks/suites/README.md)。
