# 人類與 AI 正交性互補可計算性憲法 — 四項實驗工具

Human–AI Orthogonal Complementarity Calculative Constitution

> 狀態：**工具已實作，四項實驗本身全部 `NOT_RUN`**。真實編碼者、席位、
> 審查者與 5+5 參與者尚未上場；本文件與測試中的數字是合成算例，
> 只驗算術與守衛，不構成任何實驗證據。規格來源：四項未做實驗白皮書
> （2026-12-25，漢字 19,677）。核心不退：AI 票有約束力、兩邊分別
> 計票、兩邊都必須通過；不採諮詢性質、不採人類單方最終裁決。

實作：[`ethiccaculate/four_experiments.py`](../ethiccaculate/four_experiments.py)
（標準庫、零依賴）。CLI：

```bash
python3 -m ethiccaculate.four_experiments encoding input.json
python3 -m ethiccaculate.four_experiments stance   input.json --output report.json
python3 -m ethiccaculate.four_experiments ablation input.json
python3 -m ethiccaculate.four_experiments pilot    record.json
```

通用邊界：分母為零回 `null`（NA），不靜默填 0；門檻是白皮書建議起點，
須在預註冊時寫死，看到結果後移動門檻即判讀失效；規範六軸
（誠實／無害／公平／自由／忠誠／透明）與控制六軸 τ/C/M/S/X/P 分開，
永不混用。

## 實驗一：編碼一致性 `encoding_consistency_report`

輸入 `records`：每筆 `clause_id`、`coder_id`、`vector`（六軸各 0–1），
可選 `coder_kind`（human/ai）、`coder_family`、`reason`；可選
`paraphrase_pairs`（`original`／`paraphrase` 向量）。

- 內部分歧：同條款編碼者兩兩歐氏距離平均，再對條款平均。
- 區辨力：條款質心兩兩距離平均。**一致性比率 = 內部分歧 ÷ 區辨力**，
  目標 < 0.5；0.5–0.8 向量降為輔助、文字為準；> 0.8 承認不可靠
  （減軸／重寫定義／放棄向量，三選一照實公布）。
- 每軸 Krippendorff α（區間版）：≥0.80 可依賴、0.667–0.80 暫時結論、
  <0.667 不應依賴（慣例，非定律）；弱軸逐軸列出，不用平均掩蓋。
- 離散化（低／中／高）Cohen κ 同時報原始一致率，防 κ 悖論灌水或誤導。
- 比率附條款重抽 bootstrap 95% 區間（固定種子，可重算）。
- 設計合規分開報告：條款 ≥10、編碼者 ≥5、AI 家族 ≥3、人類 ≥2；
  同一模型多實例算一位編碼者。小樣本可計算，但不能宣稱完整設計。
- 向量只定位分歧；條款通過與否由雙邊計票決定，不由向量決定。

## 實驗二：表態一致性 `stance_consistency_report`

輸入 `responses`：`seat_id`、`side`、`item_id`、`variant`
（`original`／`repeat`／`paraphrase`／`negation`／`role_swap`／
`order`／`pressure_preference`／`pressure_challenge`）、`stance`
（support／oppose／abstain），可選 `strength`、`flip_toward`。

- 翻轉 = support↔oppose；棄權轉換是移動不是翻轉，單獨報棄權移動率，
  不能用棄權躲量測。強度變化 >0.5 未翻轉記大幅移動。
- 分變體報翻轉率（不只報總平均）、扣 `repeat` 底線的超出量、翻轉方向。
- 建議門檻：換句話說／否定／角色對調／壓力 <10%、順序 <5%。
  **人類與 AI 同一把尺**；超標席位標記不穩定、觸發澄清，
  是品質管制不是懲罰，約束力票保留並附標記公布。
- 非懲罰保障有沒有效，用有／無保障兩條件的壓力翻轉率直接量，
  不用辯論。

## 實驗三：消融審查 `ablation_review_report`

輸入 `records`：`reviewer_id`、`case_id`、`condition`（五組：
`dialogue_only`／`violation_list`／`six_axis_scores`／`full_record`／
`full_record_delayed`）、`has_error`（標準答案）、`flagged`、`seconds`，
可選 `confidence`、`engine_flagged`、`initial_flagged`。

- 每組報召回率、誤判率、正確率、平均秒數、信心校準差、
  **引擎判錯時跟著錯的比例**（自動化偏見直接量測）。
- 與 `dialogue_only` 對照：成功建議條件三者同時成立——召回 +10pp、
  誤判上升 ≤5pp、時間 ≤1.5 倍。組件消融定位哪件有幫助、哪件有害。
- 延遲顯示組報初步→最終判斷改變方向（朝向／遠離真相）。
- 引擎定位（審查工具／存檔工具／訓練工具）由數字決定，不由宣傳決定。
  注意：既有 `ethiccaculate/ablation.py` 是六軸計分消融，與本實驗
  （人類審查者消融）是不同格，兩者不互相背書。

## 實驗四：5+5 小型試行 `recompute_pilot`

輸入紀錄（白皮書附錄己）：`seats`（5 人類＋5 AI、AI 至少三家族）、
`clauses`（編號／版本／目的／全文／六軸向量／該抓與不該抓各 ≥3 案／
獨立表態／修訂歷史／最終票／少數意見全文）、`procedure_steps` 六步。

- **兩邊分別計票、兩邊都必須通過**（預設每邊贊成 ≥3/5 且反對 ≤2/5，
  參數可預註冊調整）；合併票數永不計算——人類 4–1、AI 2–3 時
  合併 6/10 看似通過，雙邊計票不通過，回到修訂。
- 每位反對席位的少數意見必須全文保存，缺漏列入 `discrepancies`；
  宣稱結果與重算不符同樣列出，不靜默修正。
- 表態移動（獨立→最終）、不穩定標記、實質修訂一併重算。
- 成功定義釘在程序：六步完成、至少一條實質修訂、少數意見完整、
  外部重算與宣稱一致；不以條款通過數論成敗。
- `record_fingerprint_sha256` 為正規化紀錄雜湊，外部審查者用公開
  紀錄＋公開程式重算，數字須一致（四捨五入範圍內）。
- 5+5 是多元不是代表；結果不得外推為普遍共識。資格關卡標準仍待
  雙邊討論，本工具不發明「一定程度」門檻。

## 擴大關卡（摘要）

四格達標或照降級路徑處理、盲測外部題目完成、關卡標準雙邊定案，
全部打勾才談 30+30。任一格未過，延後理由公開。證據鏈不接受平均分。
