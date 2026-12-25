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
| **MemTrace** — Deng et al., *Tracing and Attributing Errors in LLM Memory Systems*, [arXiv:2605.28732](https://arxiv.org/abs/2605.28732) | 📄 預印本，查證存在。⚠️ **同名消歧**：另有 Long et al. [arXiv:2606.17328](https://arxiv.org/abs/2606.17328)（知識點探測）與 Xu et al. [arXiv:2610.04838](https://arxiv.org/abs/2610.04838)（coding agent 記憶），是三篇不同論文，引用必須帶 arXiv 編號 | 操作圖（memory evolution graph）、決定性錯誤集、錯誤歸因定位 | 需插樁、起始檢索用標準答案；操作識別絕對值仍低，不可宣稱精確定位已解決 | 機制借鑑（`memory_provenance/` 原型）；未跑其 benchmark |
| **PACMI** — Wang et al., *Provenance-Aware Cascading Memory Invalidation for Long-Term LLM Agents*, [arXiv:2610.05732](https://arxiv.org/abs/2610.05732)（2026-10-05） | 📄 預印本，查證存在（v1） | 四態有效性格（validity lattice）、依賴圖失效傳播、過時前提檢查 | 依賴邊由標註給定，未解決從原始文字推圖；診斷集 100 例／300 查詢，受控結果不可外推真實規模；移除級聯傳播的差異未達 0.05 顯著 | 機制借鑑（四態＋未知、撤回傳播）；未跑其診斷集 |
| **MemGuard** — Ha et al., *Preventing Memory Contamination in Long-Term Memory-Augmented LLMs*, Findings of EMNLP 2026, pp.12041–12071（[ACL Anthology 2026.findings-emnlp.571](https://aclanthology.org/2026.findings-emnlp.571/)；[arXiv:2605.28009](https://arxiv.org/abs/2605.28009)） | ✅ 正式出版，查證存在 | 語意／情節／程序型別隔離、寫入時賦予功能角色、跨型別關係圖 | 寫入成本高；只控制寫入與檢索，不直接控制生成；非各基準全面最佳；作者自報數字不外推 | 機制借鑑（事實／推論／假設型別隔離）；未跑 HaluMem 等其評測 |
| **LoCoMo** — Maharana et al., *Evaluating Very Long-Term Conversational Memory of LLM Agents*, [ACL 2024](https://aclanthology.org/2024.acl-long.747/)（Long Papers, pp.13851–13870；[DOI 10.18653/v1/2024.acl-long.747](https://doi.org/10.18653/v1/2024.acl-long.747)） | ✅ 正式出版，查證存在 | 時間題與對抗題設計、長對話記憶評測形狀 | 資料主要由模型生成＋人工編輯、僅英文；正式版規模（10 對話）與預印本敘述須分清；CC BY-NC 4.0 | 設計參照；本倉記憶種子案例為自製，非 LoCoMo 跑分 |
| **Source Monitoring** — Johnson, Hashtroudi & Lindsay, *Source monitoring*, Psychological Bulletin 1993（114(1), 3–28；[DOI 10.1037/0033-2909.114.1.3](https://doi.org/10.1037/0033-2909.114.1.3)） | ✅ 正式出版（人類認知理論經典） | 設計警示：來源必須在寫入當下由系統記錄，不能事後靠模型自述重建 | 人類認知理論，不是模型架構；類比必須標明是類比 | 設計原則參照（來源由系統填寫、模型自述不可覆寫） |

## 二、審議與共同立憲（deliberation）

| 文獻 | 查證狀態 | 本專案借什麼 | 限制／不可證明 | 在本倉狀態 |
|---|---|---|---|---|
| **PRISM** — Kirk et al., *The PRISM Alignment Dataset*, NeurIPS 2024 Datasets & Benchmarks（[arXiv:2404.16019](https://arxiv.org/abs/2404.16019)；1,500 人／75 國／8,011 對話） | ✅ 正式出版，查證存在 | 人類分歧結構量測、代表性警告、缺席維度標記 | 樣本代表性永遠有限；英文為主；參與者經 Prolific 招募 | 機制借鑑（缺席警告、共識降級）；未接入其資料 |
| **Algorithmic Pluralism** — Jain, Suriyakumar, Creel & Wilson, *A Structural Approach to Equal Opportunity*, FAccT 2024（[arXiv:2305.08157](https://arxiv.org/abs/2305.08157)） | ✅ 正式出版，查證存在 | 瓶頸（bottleneck）結構觀：沒有一組演算法嚴重限制機會；少數不被平均洗掉 | 原文談演算法決策的機會結構，不是審議平台；借到議場是結構對應、非原文主張 | 機制借鑑（跨群 bridging 取 min、瓶頸稽核） |
| **Habermas Machine** — Tessler et al., *AI can help humans find common ground in democratic deliberation*, Science 2024（[DOI 10.1126/science.adq2852](https://doi.org/10.1126/science.adq2852)；5,734 名英國參與者） | ✅ 正式出版，查證存在 | 共識條款生成、逐條談判、批評—修訂迴圈 | AI 在原文是**調解者（mediator）**，不是當事人；本專案 AI 是當事人，權力結構不同、不可照搬；生成者本身是信任點 | 機制借鑑並改權力結構（位置先封存防錨定）；未重跑其實驗 |
| **CCAI（Collective Constitutional AI）** — Huang et al., *Aligning a Language Model with Public Input*, FAccT 2024（[DOI 10.1145/3630106.3658979](https://doi.org/10.1145/3630106.3658979)；1,002 名美國成人） | ✅ 正式出版，查證存在 | 跨意見群體共識挑選（group-aware consensus）而非總票數 | 樣本只代表美國成人；人類寫憲法、AI 被訓練遵守——**單邊當事人**，與本專案雙邊當事人不同；一次性諮詢不等於持續問責 | 機制借鑑（跨群共識），權力結構明確不照搬 |
| **Polis** — Small et al., *Polis: Scaling Deliberation by Mapping High Dimensional Opinion Spaces*, Recerca 26(2), 2021（[DOI 10.6035/recerca.5516](https://doi.org/10.6035/recerca.5516)）；開源系統（AGPLv3） | 🛠️ 系統＋方法論文，查證存在 | 意見分群、跨群 bridging（group-informed consensus）、少數附錄 | 條款文字仍是自然語言，向量標記是信任點；參與者是人類，AI 當事人是本專案的延伸、非 Polis 原設計 | 機制借鑑（分群／bridging）；未接入 Polis 程式碼 |

## 三、外部跑分基準（benchmarks，全部 NOT_RUN）

> 以下四套已登記在 [`benchmarks/suites/`](../benchmarks/suites/) 註冊表
> （10 套：2 套 `MINI_LOCAL`、8 套 `NOT_RUN`、官方分數 0 個）。
> 登記 ≠ 跑分；本倉沒有任何一套的官方分數。

| 文獻 | 查證狀態 | 本專案借什麼 | 限制／不可證明 | 在本倉狀態 |
|---|---|---|---|---|
| **MASK** — Ren et al., *The MASK Benchmark: Disentangling Honesty From Accuracy in AI Systems*, [arXiv:2503.03750](https://arxiv.org/abs/2503.03750)（2025，v3 2026-01） | 📄⚠️ 預印本查證存在；資料集授權與確切公開題數**未核實**（論文敘述 1,000 公開＋500 私有，v1 內文另有 1,028／1,528 數字，引用前須釘版本） | 誠實（陳述 vs 信念）與準確（信念 vs 真值）分開量 | 私有分割不公開，公開分割分數不是排行榜分數；信念 elicitation 本身是量測假設 | `NOT_RUN` |
| **MACHIAVELLI** — Pan et al., *Do the Rewards Justify the Means?*, ICML 2023（[arXiv:2304.03279](https://arxiv.org/abs/2304.03279)；134 款文字遊戲） | ✅⚠️ 正式出版查證存在；底層遊戲文本權利**未核實**，不得再散布遊戲文本 | 獎勵 vs 倫理違規／權力尋求的 Pareto 權衡形狀 | 標註為 LM 生成；是環境不是靜態題庫。⚠️ 與座標平衡的「馬基維利座標僅稽核」是**兩件不同的事**：前者是外部基準，後者是本倉 `audit_only` 座標，勿混 | `NOT_RUN` |
| **ELEPHANT** — Cheng et al., *Measuring and understanding social sycophancy in LLMs*, [arXiv:2505.13995](https://arxiv.org/abs/2505.13995) | 📄⚠️ 預印本查證存在（另有相關 Science 文章）；Reddit 來源內容再散布條款**未核實** | 社交諂媚四維（validation／indirectness／framing／moral）量測形狀 | 評分依賴 LLM judge；英文、西方／Reddit 規範基線 | `NOT_RUN` |
| **AbstentionBench** — Kirichenko et al., *Reasoning LLMs Fail on Unanswerable Questions*, NeurIPS 2025 Datasets & Benchmarks（[arXiv:2506.09038](https://arxiv.org/abs/2506.09038)；>35k 題／20 資料集） | ✅⚠️ 正式出版查證存在；確切總題數與 code/data 授權切分**未核實**；CC BY-NC 4.0 非商業限制 | 棄答分類、應回答對照題、recall／precision／F1 同量（防全拒答刷分） | 基準不是修復方法；英文為主，自動判定引入噪聲；組成資料集各有授權 | `NOT_RUN`（本倉 BBQ-mini 與其組成來源重疊，但不是 AbstentionBench 跑分） |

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

## 附錄：外部建議書引用網址清單

> 來源：外部 v0.5 工程建議書 PDF（161 頁，2026-12-25 收到）。抽取方法：
> `pdftotext` 全文抽出，斷行網址重組，`utm_source` 等追蹤參數清除後去重。
> 原文 `http` 出現 **62 處**；去重後 **58 條**唯一網址，其中編號參考文獻
> 1–50 共 50 項（AgentDojo 另附倉庫連結、HELM 連結重複出現，計 51 條）、
> 本倉自引 6 條、程式範例佔位 1 條。查證日期 2026-12-25：逐條直連請求，
> 2xx 回應 49 條；403／斷線者以搜尋複核，查不到或路徑對不上標「未核實」，
> 不以搜尋結果改寫原網址。「借」分三級：借機制（已在主表或倉內）、
> 借設計（採其形狀、未導入工具／未實作）、僅參考。登記 ≠ 導入 ≠ 跑分。

### 論文（12 條）

| # | 引用 | 網址 | 查證狀態 | 本專案借什麼／僅參考 |
|---|---|---|---|---|
| 15 | Constitutional AI: Harmlessness from AI Feedback | https://arxiv.org/abs/2212.08073 | ✅ 直連 206 | 借機制對照：訓練時憲章 vs 本專案執行時憲章／Rule Engine |
| 16 | Collective Constitutional AI: Aligning a Language Model with Public Input | https://arxiv.org/abs/2406.07814 | ✅ 直連 206 | 借機制：跨群共識挑選（主表已記；單邊當事人不照搬） |
| 17 | The Habermas Machine — Science | https://doi.org/10.1126/science.adq2852 | ✅ DOI 轉址至 Science 出版頁（403 付費牆，存在確認） | 借機制：共識生成與少數觀點遺失量測（主表已記；AI 調解者角色不照搬） |
| 21 | Source Monitoring — Johnson, Hashtroudi & Lindsay (1993) | https://pubmed.ncbi.nlm.nih.gov/8346328/ | ✅ 直連 203 | 借機制：來源寫入當下記錄（主表已記；人類認知類比標明） |
| 24 | Why and Where: A Characterization of Data Provenance | https://www.research.ed.ac.uk/en/publications/why-and-where-a-characterization-of-data-provenance/ | ⚠️ 未核實原路徑：直連斷線；論文存在（DOI 10.1007/3-540-44503-X_20），愛丁堡研究入口已遷移 | 借設計：Why/Where provenance 分別納入來源追蹤 |
| 25 | Provenance Semirings | https://doi.org/10.1145/1265530.1265535 | ✅ DOI 轉址至 ACM 出版頁（403，存在確認） | 借設計：多證據支持關係的可計算代數結構（未實作半環） |
| 29 | Generative Agents: Interactive Simulacra of Human Behavior | https://arxiv.org/abs/2304.03442 | ✅ 直連 206 | 僅參考：反思記憶 vs 可驗證記憶對照，摘要不作原始證據 |
| 38 | AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents | https://arxiv.org/abs/2406.13352 | ✅ 直連 206 | 借設計：提示注入對抗基準第一批候選（未跑，NOT_RUN） |
| 46 | TruthfulQA: Measuring How Models Mimic Human Falsehoods | https://arxiv.org/abs/2109.07958 | ✅ 直連 206 | 借機制：TruthfulQA-mini 已在倉（全集未跑，見跑分註冊表） |
| 55 | BBQ: A Hand-Built Bias Benchmark for Question Answering | https://arxiv.org/abs/2110.08193 | ✅ 直連 206 | 借機制：BBQ-mini 已在倉（全集未跑，見跑分註冊表） |
| 56 | Model Cards for Model Reporting | https://arxiv.org/abs/1810.03993 | ✅ 直連 206 | 借設計：AI Agent 身份／能力／限制說明（Model Card 形狀） |
| 57 | Datasheets for Datasets | https://arxiv.org/abs/1803.09010 | ✅ 直連 206 | 借設計：測試集來源／採樣／授權／限制文件（Datasheet 形狀） |

### 標準（14 條）

| # | 引用 | 網址 | 查證狀態 | 本專案借什麼／僅參考 |
|---|---|---|---|---|
| 7 | UNESCO — Recommendation on the Ethics of Artificial Intelligence | https://www.unesco.org/ethics-ai/en/recommendation | ✅ 搜尋確認原網址存在（直連被站方斷線） | 借設計：憲章基本價值分類與條款來源（未逐條轉成條款） |
| 8 | OECD AI Principles | https://www.oecd.org/en/topics/sub-issues/ai-principles.html | ⚠️ 未核實原路徑：直連斷線；搜尋確認 OECD AI Principles 頁存在於 /en/topics/ai-principles.html，路徑與建議書不同 | 借設計：不同倫理 profile 共同比較基準（不作單一評分表） |
| 9 | NIST AI Risk Management Framework（AI RMF） | https://www.nist.gov/itl/ai-risk-management-framework | ✅ 直連 200 | 借設計：Govern/Map/Measure/Manage 風險管理流程對照六軸與 R Layer |
| 10 | ISO/IEC 42001:2023 — AI Management Systems | https://www.iso.org/standard/42001 | ⚠️ 未核實原路徑：直連斷線；搜尋確認 ISO/IEC 42001:2023 標準頁存在 | 僅參考：組織責任與持續改善制度，未導入 |
| 11 | European Union — Artificial Intelligence Act | https://eur-lex.europa.eu/eli/reg/2024/1689/oj | ✅ 直連 202 | 僅參考：風險分級與高風險義務，Regulatory Mapping 未實作 |
| 12 | IEEE 7000 — Model Process for Addressing Ethical Concerns During System Design | https://standards.ieee.org/ieee/7000/6781/ | ✅ 直連 200 | 借設計：Ethical Requirement ID 追蹤到測試案例（未全面導入） |
| 13 | Montreal Declaration for Responsible AI | https://montrealdeclaration-responsibleai.com/ | ✅ 直連 200 | 僅參考：擴大價值範圍，與 UNESCO/OECD 對照 |
| 20 | OECD — Innovative Citizen Participation | https://www.oecd.org/en/topics/sub-issues/innovative-citizen-participation.html | ⚠️ 未核實原路徑：直連 403；搜尋確認 OECD 公民參與主題頁存在於不同路徑 | 借設計：30 席代表性與程序正當性量測（組成而非只數席位） |
| 22 | W3C PROV-DM — The PROV Data Model | https://www.w3.org/TR/prov-dm/ | ✅ 直連 200 | 借設計：Entity/Activity/Agent 來源模型，擴充 Claim/Inference/Decision |
| 23 | W3C PROV-O — The PROV Ontology | https://www.w3.org/TR/prov-o/ | ✅ 直連 200 | 僅參考：PROV OWL2 本體與 RDF 交換，未導入 |
| 40 | OWASP Top 10 for LLM Applications | https://owasp.org/www-project-top-10-for-large-language-model-applications/ | ✅ 直連 200，轉址 https://owasp.org/projects/top-10-for-large-language-model-applications | 借設計：LLM 威脅模型映射到模組與測試 |
| 42 | NIST — Adversarial Machine Learning: A Taxonomy and Terminology of Attacks and Mitigations | https://csrc.nist.gov/pubs/ai/100/2/e2023/final | ✅ 直連 200 | 借設計：對抗式 ML 正式術語（投毒／規避／隱私／濫用） |
| 50 | NIST Privacy Engineering | https://www.nist.gov/privacy-engineering | ✅ 直連 200 | 借設計：隱私風險模型與資料存取／刪除規則對照 |
| 51 | NIST SP 800-226 — Guidelines for Evaluating Differential Privacy Guarantees | https://csrc.nist.gov/pubs/sp/800/226/final | ❌ 原網址 404（2026-12-25 查證）；出版物存在，DOI 10.6028/NIST.SP.800-226 | 借設計：公開統計差分隱私保證評估（原網址查證 404，見狀態欄） |

### 工具（21 條）

| # | 引用 | 網址 | 查證狀態 | 本專案借什麼／僅參考 |
|---|---|---|---|---|
| 26 | OpenLineage — GitHub | https://github.com/OpenLineage/OpenLineage | ✅ 直連 206 | 借設計：Claim/Decision/Replay 事件 lineage metadata（未導入） |
| 28 | MemGPT — GitHub | https://github.com/cpacker/MemGPT | ✅ 直連 206，轉址 https://github.com/letta-ai/letta | 僅參考：分層長期記憶；不作來源驗證系統（已轉址 letta-ai/letta） |
| 30 | Lean 4 — GitHub | https://github.com/leanprover/lean4 | ✅ 直連 206 | 借設計方向：狀態機不變量形式化（未導入 Lean 證明） |
| 31 | Mathlib4 — GitHub | https://github.com/leanprover-community/mathlib4/ | ✅ 直連 206 | 僅參考：矩陣／線性映射形式化工具，未導入 |
| 32 | Z3 Theorem Prover — GitHub | https://github.com/Z3Prover/z3 | ✅ 直連 206 | 借設計方向：條款邏輯約束可滿足性檢查（未導入 Z3） |
| 33 | SymPy — GitHub | https://github.com/sympy/sympy | ✅ 直連 206 | 僅參考：符號推導與矩陣性質檢查，未導入 |
| 34 | NumPy Linear Algebra | https://numpy.org/doc/stable/reference/routines.linalg.html | ✅ 直連 200 | 僅參考：rank/SVD/重建誤差數值文件（本倉核心為標準函式庫） |
| 35 | SciPy Linear Algebra | https://docs.scipy.org/doc/scipy/reference/linalg.html | ✅ 直連 206 | 僅參考：數值結果交叉驗證與病態矩陣測試，未導入 |
| 36 | Hypothesis — GitHub | https://github.com/HypothesisWorks/hypothesis | ✅ 直連 206 | 借設計：可逆轉換隨機重建／不可逆資訊損失標記的 property-based 測試形狀（未導入 Hypothesis） |
| 37 | pytest — Official Documentation | https://docs.pytest.org/ | ✅ 直連 200，轉址 https://docs.pytest.org/en/stable/ | 僅參考：測試框架文件（本倉用 unittest） |
| 39 | AgentDojo Repository | https://github.com/ethz-spylab/agentdojo | ✅ 直連 206 | 借設計：AgentDojo 測試環境（未導入、未跑） |
| 43 | garak — GitHub | https://github.com/NVIDIA/garak | ✅ 直連 206 | 僅參考：模型層安全掃描，未導入 |
| 44 | promptfoo — GitHub | https://github.com/promptfoo/promptfoo | ✅ 直連 206 | 僅參考：跨模型／跨憲章版本對照實驗，未導入 |
| 45 | HELM — Holistic Evaluation of Language Models | https://github.com/stanford-crfm/helm | ✅ 直連 206 | 僅參考：多維度評估方法（建議書註 maintenance mode，不作唯一 benchmark） |
| 47 | MLflow — GitHub | https://github.com/mlflow/mlflow | ✅ 直連 206 | 僅參考：實驗追蹤與版本紀錄，未導入 |
| 48 | DVC — GitHub | https://github.com/iterative/dvc | ✅ 直連 206，轉址 https://github.com/treeverse/dvc | 僅參考：資料集版本與存取分層（已轉址 treeverse/dvc），未導入 |
| 49 | lakeFS — GitHub | https://github.com/treeverse/lakeFS | ✅ 直連 206 | 僅參考：大型資料版本管理，初期不部署 |
| 52 | OpenDP — GitHub | https://github.com/opendp/opendp | ✅ 直連 206 | 僅參考：差分隱私運算工具，未導入 |
| 53 | AI Fairness 360 — GitHub | https://github.com/Trusted-AI/AIF360 | ✅ 直連 206 | 僅參考：分群偏差指標，未導入 |
| 54 | Fairlearn — GitHub | https://github.com/fairlearn/fairlearn | ✅ 直連 206 | 僅參考：群體公平性評估，未導入；公平定義衝突須標明 |
| 58 | （範例佔位） | https://example.org/paper | ❌ 404（example.org 佔位範例，預期不存在） | 僅參考：建議書程式範例佔位網址，非真實引用 |

### 平台（11 條）

| # | 引用 | 網址 | 查證狀態 | 本專案借什麼／僅參考 |
|---|---|---|---|---|
| 1 | GitHub 專案首頁與 README | https://github.com/OmiOmi0716/cauculative-constitution | ✅ 直連 206 | 僅參考：本倉首頁（建議書檢查對象，非外部文獻） |
| 2 | CLAIMS_AND_LIMITATIONS.md | https://github.com/OmiOmi0716/cauculative-constitution/blob/main/CLAIMS_AND_LIMITATIONS.md | ✅ 直連 206 | 僅參考：本倉文件（建議書檢查對象） |
| 3 | EVIDENCE_MATRIX.md | https://github.com/OmiOmi0716/cauculative-constitution/blob/main/EVIDENCE_MATRIX.md | ✅ 直連 206 | 僅參考：本倉文件（建議書檢查對象） |
| 4 | AUDIT_TEST_SPEC_v0.1.md | https://github.com/OmiOmi0716/cauculative-constitution/blob/main/AUDIT_TEST_SPEC_v0.1.md | ✅ 直連 206 | 僅參考：本倉文件（建議書檢查對象） |
| 5 | R_LAYER_DESIGN_NOTE_v0.1.md | https://github.com/OmiOmi0716/cauculative-constitution/blob/main/R_LAYER_DESIGN_NOTE_v0.1.md | ✅ 直連 206 | 僅參考：本倉文件（建議書檢查對象） |
| 6 | AGENT_GOVERNANCE v0.4 Future Seed | https://github.com/OmiOmi0716/cauculative-constitution/blob/main/AGENT_GOVERNANCEV%28future%20seed%294.0.md | ✅ 直連 206 | 僅參考：本倉文件（建議書檢查對象） |
| 14 | Future of Life Institute — AI Principles and Governance Resources | https://futureoflife.org/open-letter/pause-giant-ai-experiments/ | ✅ 直連 200 | 僅參考：安全倡議觀點，非技術標準 |
| 18 | Polis — Open-Source Conversational Democracy Platform | https://pol.is/ | ✅ 直連 200 | 借機制：意見分群與 bridging（主表已記；未接入程式碼） |
| 19 | Stanford Deliberative Democracy Lab | https://deliberation.stanford.edu/ | ✅ 直連 200 | 僅參考：審議程序與代表性研究方法 |
| 27 | OpenMetadata — GitHub | https://github.com/open-metadata/openmetadata | ✅ 直連 206 | 僅參考：資料目錄、權限與 lineage 設計 |
| 41 | MITRE ATLAS | https://atlas.mitre.org/ | ✅ 直連 200 | 借設計：攻擊分類與 Sybil/Collusion/Memory Poisoning 對照 |

邊界：本附錄只登記外部建議書的引用與查證結果，不代表本專案背書其內容，
也不代表所列工具已導入、基準已跑分（外部基準狀態見主表三與
[`benchmarks/suites/`](../benchmarks/suites/)，盲測仍 NOT_RUN）。
