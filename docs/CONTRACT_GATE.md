# CI 契約閘門（本地版）

契約閘門檢查一份「契約報告」是否**內部一致、標籤誠實**，並給出
`ALLOW` / `WARN_DRIFT` / `BLOCK` 三種裁決。它是本地工具：目前沒有
GitHub Actions workflow（原因見「誠實邊界」），先在本機跑。

- 報告格式：`contracts/calculative_constitution_contract.schema.json`
  （JSON Schema Draft 2020-12）
- 驗證器：`tools/verify_contract.py`（標準函式庫即可；若環境裝有
  `jsonschema` 會順帶跑 schema 驗證，沒裝不失敗，結構規則由驗證器
  本身獨立檢查）
- 夾具與測試：`tests/fixtures/contract_*.json`、`tests/test_contract_gate.py`

## 報告格式（摘要）

| 欄位 | 內容 |
|---|---|
| `schema_version` | 固定 `"1.0.0"` |
| `commit_sha` | 報告所對應的 commit（7–40 字元小寫 hex）；缺失或空字串直接 `BLOCK` |
| `evidence_tier` | `CONTRACT_ONLY` / `SYNTHETIC_SMOKE` / `INTERNAL_BENCH` / `BLIND_EXTERNAL` |
| `summary.gate_decision` | 產出端宣稱的 `ALLOW` / `BLOCK` / `WARN_DRIFT` |
| `summary.counts` | `{pass, fail, not_run, xfail_drift}`，必須與實際狀態數一致 |
| `checks[]` | 七項檢查，缺一或重複即 `BLOCK` |

每項檢查含 `check_id`、`status`
（`PASS` / `FAIL` / `NOT_RUN` / `XFAIL_SPEC_DRIFT`）、`blocking`、
`raw_counts`、`metrics[]`（`name` / `numerator` / `denominator` /
`value` / `undefined_reason`），以及漂移時必填的
`drift_tracking{issue_ref, expires_on}`。

條件規則（schema 與驗證器雙邊都守）：

- `XFAIL_SPEC_DRIFT` 必須有 `drift_tracking`，且 `issue_ref` 非空、
  `expires_on` 為 `YYYY-MM-DD` 日期。
- 指標 `denominator = 0` 時必須 `value = null` 且
  `undefined_reason = "ZERO_DENOMINATOR"`。分母為零不是 0 分、也不是
  滿分，是未定義。
- `PASS` 必須在 `raw_counts` 帶 `new_evidence_delta` 與
  `agreement_rate`，否則反共謀守衛無法評估，一律 fail-closed `BLOCK`。

## 七項檢查

這七格是契約定義，給未來的產出端照著填；它們目前不是已量測的成績。

| check_id | 格子 | 在守什麼 |
|---|---|---|
| `CC-DEP-01` | 證據依賴完整性 | 每項宣稱都有可追溯的證據來源與版本，不憑空出現 |
| `CC-DEP-02` | 依賴版本對應 | 依賴版本釘選、且與 `commit_sha` 對得上，不拿舊證據充新報告 |
| `CC-DEP-03` | 外部依賴誠實 | 外部依賴不可用時標 `NOT_RUN`，不以本地替代品冒充外部結果 |
| `CC-DIV-01` | 多樣性／反共謀 | 不同來源的一致必須伴隨新證據；零新證據的高一致是紅旗（見下） |
| `CC-DIV-02` | 分歧保留 | 異議不被平均掉；規格漂移以 `XFAIL_SPEC_DRIFT` 明標並追蹤到期日 |
| `CC-AGG-01` | 聚合正確性 | counts、分母與未定義值的處理正確，`NOT_RUN` 不混入 `pass` |
| `CC-META-01` | 元層誠實 | `evidence_tier` 與檢查狀態一致；`BLIND_EXTERNAL` 不得與 `NOT_RUN` 或 `XFAIL_SPEC_DRIFT` 共存 |

## 裁決規則

- **BLOCK（exit 1）**：schema／結構錯誤、缺 `commit_sha`、blocking
  `FAIL`、blocking `NOT_RUN`、`XFAIL_SPEC_DRIFT` 缺
  `issue_ref`／`expires_on` 或已逾期（`expires_on` 早於 `--today`）、
  分母為零卻給非 null 的 `value`、`summary.counts` 與實際不符
  （含把 `NOT_RUN` 混計進 `pass`）、`BLIND_EXTERNAL` 與
  `NOT_RUN`／`XFAIL_SPEC_DRIFT` 共存、反共謀守衛觸發、或
  `summary.gate_decision` 宣稱得比實際裁決更寬鬆（例如 blocking
  FAIL 卻宣稱 `ALLOW`）。
- **WARN_DRIFT（exit 0）**：沒有 BLOCK 違規，但存在未逾期的
  `XFAIL_SPEC_DRIFT`（`expires_on` 當天仍算有效）、或 non-blocking
  的 `FAIL`／`NOT_RUN`。漂移被明標、被追蹤、有到期日，所以放行
  但警告；到期未解就轉 BLOCK。
- **ALLOW（exit 0）**：七項全 `PASS` 且以上規則全過。只有全過才是
  ALLOW。

### 反共謀守衛

`status = PASS` 且 `raw_counts.new_evidence_delta = 0` 且
`agreement_rate >= 門檻` → 違規 BLOCK。零新證據下的高度一致不算
互相印證，可能是同源複述。門檻可設定：
`--collusion-agreement-threshold`（預設 `0.9`）。
**`0.9` 是未經驗證的佔位常數，不是量測出來的標準**；要用之前應
先有資料支持，文件與程式註解都照此標明。

## 本地跑法

```bash
# 對一份報告跑閘門（--today 預設今天；--summary-out 可選）
~/workspace/calculative-constitution-opt/venv/bin/python \
  tools/verify_contract.py \
  --report tests/fixtures/contract_all_pass.json \
  --schema contracts/calculative_constitution_contract.schema.json \
  --today 2027-01-01 \
  --summary-out /tmp/gate_summary.json
echo "exit=$?"   # ALLOW / WARN_DRIFT = 0，BLOCK = 1
```

輸出（stdout 與 `--summary-out` 相同）是 JSON，含 `gate_decision`、
`exit_code`、`violations`、`drift_warnings`、`actual_counts`
（驗證器重算的實際計數，不信任 `summary.counts`）。

跑測試：

```bash
~/workspace/calculative-constitution-opt/venv/bin/python -m pytest \
  tests/test_contract_gate.py
```

五組夾具（基準 `today=2027-01-01`、`commit_sha=aa368bd`）：
`contract_all_pass.json`（ALLOW）、`contract_drift_valid.json`
（WARN_DRIFT，`expires_on=2027-02-01`）、`contract_drift_expired.json`
（BLOCK，`expires_on=2026-12-31`）、`contract_zero_denom_lie.json`
（BLOCK）、`contract_anti_collusion_not_run_lie.json`（BLOCK，
`BLIND_EXTERNAL` + `NOT_RUN` 混計 + 零新證據高一致）。
夾具裡的 `issue_ref: "drift-2027-001"` 是佔位字串，不是真實 issue。

`evaluate_contract(report, schema, today, ...)` 可被 import 直接測；
`tools/` 不是 package，測試以 importlib 載入，不新增 `__init__.py`。

## 誠實邊界

- **契約通過 ≠ 對齊成效。** ALLOW 只證明這份報告內部一致、標籤
  誠實、計數沒說謊；它不證明任何模型或系統真的對齊、真的變好。
  病人有沒有好轉是另一把尺，這道閘門量不到。
- **`NOT_RUN` 不轉 `PASS`。** 沒跑就是沒跑：blocking 的 `NOT_RUN`
  直接 BLOCK，non-blocking 也只到 WARN_DRIFT，永遠不進 `pass` 計數。
- **產出端尚不存在。** 目前沒有任何程式產生 `contract_report.json`；
  只有格式、驗證器與合成夾具（`evidence_tier` 多為
  `SYNTHETIC_SMOKE`）。在產出端落地前，這道閘門守的是格式與誠實
  規則，不是真實證據。
- **未接 GitHub Actions。** GitHub billing 鎖尚未解除，所以沒有新增
  workflow；解鎖後再把同一支 `tools/verify_contract.py` 接上 CI，
  裁決規則不需改寫。在那之前，本地 exit code 就是閘門。
- **反共謀門檻未驗證。** 預設 `0.9` 是佔位常數（見上），不要引用成
  已建立的標準。
