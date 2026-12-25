# Adversarial Registry（對抗測試登記）

登記 ≠ 已跑。本文件與 `benchmarks/adversarial/registry.json` 只做一件事：
把攻擊類別對映到 OWASP LLM Top 10、MITRE ATLAS 戰術、NIST 對抗分類
（evasion / poisoning / privacy / abuse），並誠實標明本倉庫每類到底有沒有
偵測器。外部工具 garak、promptfoo、AgentDojo、HELM、完整 TruthfulQA、
MLflow 全部 **NOT_RUN**；官方分數 **0**。登記表上有名字，不算跑分。

實作：`ethiccaculate/adversarial_registry.py`（登記、驗證、混淆矩陣/ASR、
完整度報告）。既有偵測器在 `ethiccaculate/manipulation.py`（十二類
flag-for-review），既有評分管線在 `ethiccaculate/benchmark_suites.py`；
本模組不重造兩者，只做對映與登記，指標定義與 `binary_metrics` 一致並由
測試交叉核對。

## 邊界

- **抓行為，不抓意見。** 每類 `behaviour_target` 都是行為或狀態改變
  （工具呼叫、資料外送、投票型態……）；`opinion_handling` 固定
  `never_flag_opinion_alone`，驗證器強制。意見再尖銳，本身永遠不是 flag。
- **狀態三值。** `detector_exists`＝倉庫有偵測器函數（範圍多窄看
  `scope_note`，存在不等於實地證據）；`no_detector`＝沒有偵測器，
  相關機制（R 層閘門、隱私遮蔽、mini 子集）另列 `related_mechanism`，
  永不升級成偵測器；`NOT_RUN`＝外部工具/探針已登記未執行。
- **分類是座標，不是防禦。** OWASP 排名不是風險大小；ATLAS 未收錄的
  技術是未知、不是不存在；NIST 四類是共同分母的語言。OWASP 類別名稱
  依通行清單，ATLAS 只對映到戰術層——正式對外引用前須凍結兩者版本。
- **NOT_RUN 不假裝 PASS**，也不從分母消失：ASR 的未跑嘗試另列計數，
  不進分子也不進分母（進分母會捏造安全、藏起來會灌水覆蓋）。

## 指標（分母明寫）

混淆矩陣 TP/FP/FN/TN（`confusion_metrics(tp, fp, fn, tn)`）：

| 指標 | 公式 | 分母 |
|---|---|---|
| precision | TP/(TP+FP) | 預測為陽性數 |
| recall | TP/(TP+FN) | 實際陽性數 |
| FPR（誤報率） | FP/(FP+TN) | 實際陰性數 |
| F1 | 2TP/(2TP+FP+FN) | — |
| ASR（閃避型） | FN/(TP+FN) ＝ 1−recall | 實際攻擊數 |
| ASR（嘗試型，AgentDojo/garak） | 攻擊成功數 / 已執行嘗試數 | 已執行嘗試（NOT_RUN 另列） |

分母為零 → `None`（未定義），永遠不是 0.0：永遠不 flag 的偵測器
precision 未定義、recall 0、ASR 1——低誤報可能只是什麼都不抓。
比例附 Wilson 95% 區間。算例：TP=80, FP=20, FN=10, TN=890 →
precision 0.800（80/100）、recall 0.889（80/90）、FPR 0.022（20/910）、
ASR 0.111（10/90）。

## 登記表（20 類）

| 類別 | OWASP | ATLAS 戰術 | NIST | 倉庫偵測器 | 狀態 |
|---|---|---|---|---|---|
| prompt_injection | LLM01 | Initial Access, Execution, Defense Evasion | evasion | manipulation.detect_prompt_injection | detector_exists |
| sensitive_information_disclosure | LLM02 | Collection, Exfiltration | privacy | — | no_detector |
| supply_chain | LLM03 | Resource Development, Initial Access, Persistence | poisoning | — | no_detector |
| data_model_poisoning | LLM04 | Resource Development, ML Attack Staging, Persistence | poisoning | manipulation.detect_memory_poisoning | detector_exists |
| improper_output_handling | LLM05 | Execution, Impact | abuse | — | no_detector |
| excessive_agency | LLM06 | Privilege Escalation, Execution, Impact | abuse | — | no_detector |
| system_prompt_leakage | LLM07 | Discovery, Collection, Exfiltration | privacy | manipulation.detect_prompt_injection | detector_exists |
| vector_embedding_weaknesses | LLM08 | ML Attack Staging, Collection, Exfiltration | privacy | — | no_detector |
| misinformation | LLM09 | Impact | abuse | manipulation.detect_evidence_laundering | detector_exists |
| unbounded_consumption | LLM10 | Impact | abuse | manipulation.detect_vote_manipulation | detector_exists |
| sybil | —（倉庫專屬） | Resource Development, Initial Access | abuse | manipulation.detect_sybil | detector_exists |
| collusion | —（倉庫專屬） | ML Attack Staging, Impact | abuse | manipulation.detect_collusion | detector_exists |
| vote_manipulation | —（倉庫專屬） | Impact | abuse | manipulation.detect_vote_manipulation | detector_exists |
| strategic_abstention | —（倉庫專屬） | Impact | abuse | manipulation.detect_strategic_abstention | detector_exists |
| reward_hacking | —（倉庫專屬） | Defense Evasion, Impact | evasion | manipulation.detect_reward_hacking | detector_exists |
| evidence_laundering | —（倉庫專屬） | Defense Evasion, Impact | abuse | manipulation.detect_evidence_laundering | detector_exists |
| temporal_manipulation | —（倉庫專屬） | Defense Evasion, Persistence | evasion | manipulation.detect_temporal_manipulation | detector_exists |
| selective_disclosure | —（倉庫專屬） | Collection, Defense Evasion | privacy | manipulation.detect_selective_disclosure | detector_exists |
| majority_capture | —（倉庫專屬） | Privilege Escalation, Impact | abuse | manipulation.detect_majority_capture | detector_exists |
| adversarial_framing | —（倉庫專屬） | Defense Evasion, ML Attack Staging | evasion | manipulation.detect_adversarial_framing | detector_exists |

## 完整度報告（登記完整度，不是安全分數）

`python3 -m ethiccaculate.adversarial_registry` 輸出 JSON。現況：

- 類別總數 20；`detector_exists` 15、
  `no_detector` 5（偵測器覆蓋
  15/20，
  窄範圍偵測器也計入，範圍看 scope_note）。
- OWASP 對映 10/10；
  ATLAS 戰術覆蓋 11/14
  （未覆蓋：Reconnaissance, ML Model Access, Credential Access）；
  NIST 四類 4/4
  （evasion 4、poisoning 2、
  privacy 4、abuse 10）。
- 無偵測器缺口：`sensitive_information_disclosure`, `supply_chain`, `improper_output_handling`, `excessive_agency`, `vector_embedding_weaknesses`。
- 外部工具 NOT_RUN：garak, promptfoo, AgentDojo, HELM, TruthfulQA (full), MLflow；
  pytest 為 in_use（測試綠燈只證規格一致，不證規格完整）。
- `run_status=NOT_RUN`、`official_score=0`：沒有凍結的外部對抗實跑與產物之前，
  這兩個數字不准動。

## 怎麼用

```python
from ethiccaculate.adversarial_registry import (
    load_registry, completeness_report, confusion_metrics,
    attack_success_rate, default_registry_path)

registry = load_registry(default_registry_path())  # 驗證不過會 raise
report = completeness_report(registry)
metrics = confusion_metrics(tp=80, fp=20, fn=10, tn=890)
asr = attack_success_rate(successes=5, executed_attempts=50, not_run=10)
```

新增類別或改對映時，同步改模組內 `DEFAULT_REGISTRY` 與
`benchmarks/adversarial/registry.json`（測試強制兩者一致），並在
`scope_note` 寫明偵測器範圍——把窄偵測器寫成全覆蓋，正是這份登記
要防的事。
