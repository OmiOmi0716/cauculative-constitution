# PROV 來源圖（ProvGraph）

狀態：**已實作（子集）**。`ethiccaculate/prov_graph.py`，測試
`tests/test_prov_graph.py`。本文件對應五十條文獻第 11–20 條中
來源／血緣一組（15–20）的工程落地，並明寫與審議一組（11–14）的邊界。

**一句話邊界：來源圖證明「影響路徑被記錄下來」，不證明任何節點的
內容為真。** 造假的源頭被忠實畫進圖裡，仍然是造假；圖只是把宣稱
結構化，讓「這句話從哪來、源頭壞了影響誰」可沿圖計算（第 16 條）。

## 1. 定義

節點三型（PROV-DM 核心概念，第 16 條）：

| 型別 | 是什麼 | 本專案例子 |
|---|---|---|
| `Entity` | 一份東西：文件、票據、結論、記憶記錄 | 共同聲明、原始票矩陣 |
| `Activity` | 一段執行：讀入實體、產出實體 | 計票與起草、治理循環某階段 |
| `Agent` | 對活動／實體負責者，可用穩定匿名代號 | 人類側、AI 側（見 §5 角色邊界） |

關係四種，型別約束即 PROV-O 的定義域／值域子集（第 17 條），
入圖時檢查，違規直接拒絕、不入庫後再說：

| 關係 | 主體 → 客體 | 讀法 |
|---|---|---|
| `wasGeneratedBy` | Entity → Activity | 實體由該活動生成 |
| `used` | Activity → Entity | 活動使用了該實體 |
| `wasDerivedFrom` | Entity → Entity | 實體衍生自源實體 |
| `wasAttributedTo` | Entity → Agent | 實體歸屬（責任）於該代理人 |

影響方向與關係方向相反：上游 → 下游依序為
被用實體 → 活動 → 生成實體、源實體 → 衍生實體、代理人 → 歸屬實體。
祖先／後代集合即沿影響邊的可達閉包：

$$\mathrm{Anc}(e)=\{x : x \rightsquigarrow e\},\qquad
\mathrm{Desc}(F)=\{y : \exists x\in F,\ x \rightsquigarrow y\}$$

## 2. 來源半環標註：why／where／how

每個節點可帶 `ProvenanceAnnotation`（第 18、19 條）：

- **why**（為何來源）：依賴的源 id 集合。扁平集合會丟掉
  「替代 vs 共同依賴」的結構，由 how 補回。
- **where**（何處來源）：欄位 → 值複製自何處的位置映射，
  如 `{"support_rate": "votes.csv:r12:c3"}`。值血緣與成立依賴是
  兩條鏈：數字抄對但假設錯、假設對但數字抄錯，分開記（第 18 條）。
- **how**（多項式字串）：來源半環的多項式，如 `"a*b + c"` 表示
  「a 與 b 共同支撐，或 c 單獨支撐」。`+` 是半環加法（替代推導），
  `*` 是半環乘法（共同依賴）；無否定，單調。why 與 how 變量不一致
  時拒絕標註；why 可由 how 推導。

算例：結論標註 `how="a*b + c"`。撤回 `a` 後布林半環求值
$\bot \cdot b + c = c$，結論仍有 c 單獨支撐 → 不標 stale（spared）；
再撤回 `c`，兩條推導皆斷 → 標 stale。這是半環求值比單純後代閉包
多給的資訊：閉包只說「受影響」，求值說「是否還有活路」。
信任值／機率半環未實作：權重無校準時數字只是裝飾（第 19 條），
本模組只做布林求值，不把未校準信心寫進代數。

## 3. 失效傳播與環偵測

`retract(node_ids)`：根節點標 `retracted`，下游依拓撲序逐一判定——
有標註且多項式在「已撤回＋已 stale」集合下仍為真者 spared，
其餘標 `stale` 並回傳 stale／spared 清單。無標註者採共同依賴的
保守讀法：任一上游失效即 stale。下游判定用更新後的失效集合，
所以被 spared 的節點不會連帶拖垮它的下游。

`find_cycles()`：影響圖上的環代表節點（傳遞地）依賴自己，
記錄的推導序不可能良基。環中撤回時無拓撲序，下游全標 stale
並在結果中報告環，不假裝能精細判定。

`validate()`：報告環、無生成／衍生來源的實體、無歸屬代理人的實體，
與完整鏈比例（同時有來源與歸屬的實體占比）。斷鏈是「有記錄但
出身／責任無著落」，逐名列出，不以平均掩蓋。

## 4. JSON 匯出：PROV-JSON 形狀子集（明標子集）

`to_prov_json()` 產出 PROV-JSON 形狀：`prefix` ＋
`entity`／`activity`／`agent` 映射 ＋ 四種關係映射
（空白節點鍵、`prov:` 角色名如 `prov:generatedEntity`）。
**這是子集，不是完整 PROV-JSON**：只有上述四種關係；無 bundle、
限定關係、時間屬性與本體推理；`status` 與 why／where／how 放在
本地 `cc:` 命名空間，不是 PROV 詞彙。輸出內含 `_subset_notice`
明寫此事。未跑外部驗證器，**不宣稱 W3C 一致性**（第 17 條的
互通實測格仍是未執行）。`from_prov_json()` 只保證本子集的來回
（round-trip），不保證能讀任意 PROV-JSON。

## 5. 邊界：調解者 vs 當事人（第 11 條）

Habermas Machine 研究中，AI 是**調解者**：收集意見、起草聲明、
依回饋修訂，參與者是人類。本專案中 AI 是**當事人**：雙邊分別
計票、AI 票具拘束力。兩者制度地位不同，本專案不能借用該研究的
正當性敘事；借用的只是審議流程與橋接判準（`bridge = min_g p_g`，
少數不被摘要吞掉），當事人地位是本專案自己的制度選擇，須另行論證。

在圖上，這個差異只表現為 Agent 節點的 `role` 屬性
（`party`／`mediator`／`human-party`）：圖**記錄**角色宣稱，
不**授予**角色。把 AI 畫成 Agent 節點，不使它成為當事人，
正如把調解者畫進圖不使它中立。Polis（12）、Stanford 審議民調
（13）、OECD 參與框架（14）同理：本模組不實作分群、知情量測或
回應表，只提供它們產出入圖時的來源結構；橋接分數、位移、短板
判準屬治理層，不在本模組。Source Monitoring（15）的教訓落在
橋接層：生成與檢索分開標記，推論冒充檢索是錯誤分類（M05），
圖負責讓標記可追溯，不負責判定標記是否誠實。

## 6. 與 memory_provenance 的分工與橋接

不重複既有模組：`memory_provenance` 管記憶記錄
（`MemoryRecord` 四態加未知、M01–M15 錯誤分類、其自身圖的失效
級聯與根因歸因）；本模組管 PROV 型別圖與半環求值。橋接函數：

- `prov_graph_from_memory_records(records, registry=None)`：
  記錄 → Entity；父記錄 → `wasDerivedFrom` ＋ 一個 Activity
  （`derive:<id>`／根記錄 `record:<id>`）used 父、生成子；
  來源 → Agent（有 registry 時用 speaker，否則用 source id）
  經 `wasAttributedTo`。信心原樣複製為
  `confidence_uncalibrated` 屬性——未校準就是未校準。
  父 id 無記錄時建 `unknown` 佔位實體，讓斷鏈在 `validate()`
  可見，不靜默丟棄。內容文字不複製進圖。
- `apply_stale_to_memory_graph(result, memory_graph)`：
  把 `retract()` 的 stale 清單寫回記錄有效性，只動 `VALID` → `STALE`。
  更強的 `CONFLICTED` 是 `memory_provenance.invalidate` 自己的語意，
  不在此複製。

OpenLineage（第 20 條）的事件流自動收集**未接入**：本模組的圖
仍靠呼叫端顯式建圖，沒有事件覆蓋率可報，該格標記未執行，
不以手寫圖冒充自動血緣。

## 7. 用法

```python
from ethiccaculate.prov_graph import ProvGraph, ProvenanceAnnotation

g = ProvGraph()
g.add_entity("votes"); g.add_entity("statement")
g.add_activity("tally"); g.add_agent("ai-1", role="party")
g.used("tally", "votes")
g.was_generated_by("statement", "tally")
g.was_derived_from("statement", "votes")
g.was_attributed_to("statement", "ai-1")
g.annotate("statement", ProvenanceAnnotation(
    where={"support_rate": "votes.csv:r12:c3"}, how="votes"))

g.validate()          # 斷鏈／環／完整率
g.retract("votes")    # -> {"stale": ["statement", "tally"], ...}
g.to_prov_json()      # PROV-JSON 形狀子集，含 _subset_notice
```
