# 數學附錄二：依賴圖修復語義

> 對應規格第八章（依賴圖修復語義）。本附錄先給形式定義，
> 再逐項對照真實程式（`memory_provenance/core.py`、
> `memory_provenance/encoding.py`、`ethiccaculate/manipulation.py`、
> `ethiccaculate/audit.py` 的 replay）的已實作與未實作部分。
> 結論先講：**查無統一的 cascading repair 標準**；PROV 只定義記錄詞彙、
> 不定義修復；本倉庫目前實作的是「下游全域降級」，
> 不是規格的「最小支持存活」語義。兩者的差距以反例明示（§5），
> 不以文件措辭掩蓋。每節順序：定義 → 公式 → 算例 → 邊界。

## 1. 依賴圖的形式定義

### 定義

依賴圖 $G=(V,E)$：節點 $v\in V$ 是記憶／結論記錄，
邊 $(u,v,\text{type})\in E$ 表示 $v$ 以 type 方式依賴 $u$。
程式對應（`memory_provenance/core.py`）：

- 節點 `MemoryRecord`：$M_i=(x,s,t,p,c,v)$——內容 $x$、來源 id $s$、
  時間 $t$、推導路徑 $p$（父節點 id 元組）、信心 $c\in[0,1]$
  （未校準，`__post_init__` 只驗證有限且落在 $[0,1]$）、
  有效性 $v\in\{$VALID, STALE, CONFLICTED, RETRACTED, UNKNOWN$\}$，
  另有 kind（fact／inference／hypothesis／instruction）、entity、version、meta。
- 邊型別 `EDGE_TYPES`：supports、derived_from、contradicts、
  supersedes、summarizes、retrieved_by。`add(record)` 自動為每個
  父節點加 derived_from 邊。
- 來源 `SourceRegistry`：以內容 SHA-256 前 12 個 hex 字元為
  source_id（`src-<12hex>`）。

### 下游閉包（程式實作）

`downstream(m)` 沿 derived_from、summarizes、supports 三種邊
做圖遍歷（stack + visited 集合），回傳可達節點集合：

$$
\mathrm{downstream}(m)=\{v:\exists\ \text{路徑}\ m\to\cdots\to v,
\ \text{每邊型別}\in\{\text{derived\_from, summarizes, supports}\}\}
\tag{2.1}
$$

邊界（逐項核對程式）：

- contradicts、supersedes、retrieved_by 邊**不**傳播失效。
  「被新版本取代」（supersedes）不會自動降級舊結論的下游，
  須由呼叫端另行處理；這是設計選擇，不是遺漏的證明。
- `add_edge` 不檢查端點是否存在、不去重：懸空邊與重複邊合法存在，
  下游遍歷會把不存在的 id 也放進 affected 集合，
  之後 `invalidate` 對它查 `self.records[mid]` 會 KeyError。
  呼叫端必須保證邊端點已登記。
- 有環時 visited 集合保證終止；但根節點若經環回到自己，
  會出現在自己的 downstream 集合中（§5 算例）。
- source_id 只由內容決定：相同內容、不同 speaker／timestamp 的
  兩次 register 回傳**第一個** Source，後者的 speaker 與時間被丟棄。
  這使「同文不同源」在歸屬上不可分辨（與附錄三 M1 的分母有關）；
  12 hex（48 bit）前綴的碰撞機率在大量來源時亦須評估，
  程式未做碰撞偵測。

## 2. 支持集合與部分撤銷（規格語義）

### 定義

結論 $c$ 的一個**支持**是前提集合 $S$，使得僅憑 $S$ 即可推導 $c$；
**最小支持**是真子集都不再支持 $c$ 的支持；
兩個支持**獨立**若不共享前提（更嚴格版要求不共享來源機構／管線，
層級必須明選）。AND–OR 圖語言：結論的推導是
「任一支持成立即可」（OR），每個支持內部是「全部前提成立才算」（AND）。

### 存活裁決公式

設被撤銷集合為 $R$：

$$
c\ \text{存活}\iff \exists\ \text{最小支持}\ S:\ S\cap R=\varnothing
\tag{2.2}
$$

所有最小支持都碰到 $R$ 時 $c$ 降級；存活時同時輸出最佳存活支持的
信任等級（原始資料與二手轉述不應等同），只輸出二元存活／不存活
會抹掉品質差異。

### 算例（菱形圖）

$a,b$ 為前提，$c$ 的最小支持為 $\{a\}$ 與 $\{b\}$（兩條獨立路徑），
$d$ 依賴 $c$。撤銷 $R=\{a\}$：支持 $\{b\}$ 與 $R$ 不交，
依 (2.2) $c$ 存活（狀態 RESTORED，支持已變更須記錄），$d$ 亦存活。

### 邊界（計算難度與登記上限）

列舉全部最小支持最壞是指數級；「是否存在避開 $R$ 的支持」
在一般 AND–OR 圖上是困難問題。規格因此不要求無限制精確求解，
而要求三件可檢查的事：每結論登記的最小支持上限、超限時保守降級
（登記不全不得宣稱存活）、獨立性層級明文選擇。
**程式現況**：`MemoryRecord.p` 只登記一條推導路徑（父節點清單），
沒有支持集合的 OR 結構，故 (2.2) 目前**無法在程式中求值**；
§5 顯示程式在菱形圖上給出與 (2.2) 相反的結果。

## 3. DRed 三階段與 early cutoff（規格語義）

### 定義與順序

DRed（Delete–Rederive，增量檢視維護的刪除處理）三階段，
順序即語義、不可交換：

1. **過度刪除（overdeletion）**：自撤銷點沿正依賴邊傳播，
   把所有可能受影響者先標 OVERDELETED（故意多標）。
2. **重新推導（rederivation）**：逐一檢查是否存在避開 $R$ 的
   最小支持（式 2.2）；有則 RESTORED，無則確認 REVOKED。
3. **插入（insertion）**：新前提／新結論入圖並傳播。
   先插入再刪除會讓新舊推導互相污染，故插入必須最後。

正確性依賴推導單調性：含負依賴（「因無反例而成立」）時，
刪除可能使原本不成立者變成立，DRed 假設被打破。
規格要求每邊登記極性；負依賴參與的修復走保守路徑並在審計記錄標明。
程式現況：邊型別沒有極性欄位，contradicts 邊不參與傳播（§1），
負依賴語義未實作。

### Early cutoff

節點重算後新值與舊值相同（雜湊或精確相等）即停止向下游傳播。
合法性三前提：計算是確定性純函數；相等判定可靠（浮點容差須定義，
容差內「相同」只是近似，誤差可能在下游被放大，見附錄一 §5）；
且**值相同不等於支持相同**——推導路徑換了但值沒變時，
在意依據的下游（引用、歸屬、信任等級）必須繼續傳播。
規格分兩級：值級 cutoff 只用於純數值下游；
涉及引用／歸屬者用「值＋支持集合」聯合雜湊。
程式現況：無 cutoff 實作，`invalidate` 一律遍歷全部下游。

## 4. 狀態機與不變量

### 五態（程式）與暫時態（規格）

程式的終態集合 `VALIDITY_STATES`：
VALID（有完好支持）、STALE（前提已變、未重算）、
CONFLICTED（環或矛盾待裁決）、RETRACTED（確認無存活支持）、
UNKNOWN（未判定）。規格另有兩個修復過程中的暫時態：
OVERDELETED（DRed 第一階段標記）、RESTORED（重新推導後恢復、
支持已變更）。暫時態只存在於單次修復內部，
對外終態仍回到五態；RESTORED 須在記錄中保留「支持已變更」資訊，
不得與從未受影響的 VALID 混同。

### 四條不變量（規格要求，逐條給判定方式）

1. **健全性**：VALID 的結論必有至少一個未被撤銷的最小支持。
   判定：抽查 VALID 節點，逐一核對其登記支持與 $R$ 不交。
2. **完備性（登記上限內）**：有存活支持者不得停留在 RETRACTED。
   判定：以 §2 菱形圖為最小反例測試（目前程式不通過，見 §5）。
3. **終止性**：單次修復有限步結束。程式以 visited 集合保證
   downstream 終止；規格另要求環先做 SCC 凝聚（§6）。
4. **冪等與合流**：同一批撤銷以任何順序、或重複處理，
   最終狀態相同。判定：對撤銷集合做排列重跑並比對終態向量。
   程式現況：`invalidate` 只降級 VALID 節點（見 §5），
   對已降級者重複呼叫不改變其狀態，冪等成立；
   但順序合流未經測試登記，不得宣稱已驗證。

### 記錄層與語義層分工（PROV／JTMS／ATMS）

- W3C PROV 定義 Entity／Activity／Agent 與
  wasDerivedFrom、wasInvalidatedBy 等記錄詞彙；
  **只定義，不修復**——不規定下游處置、不給演算法。
  採用 PROV 相容格式使依賴圖可交換，不使修復語義變成標準。
- JTMS 維護單一當前信念狀態（IN／OUT），傳播直接，
  但含否定前提的環可能振盪或多重穩定。
- ATMS 為每節點記錄成立所需的假設環境集合，撤銷只是標記
  含該假設的環境失效，代價是環境數可能指數爆炸、須剪枝。
- 本規格取混合：對外單一當前狀態（五態），內部保留支持集合；
  支持維護上限與超限降級必須明寫（§2）。
  程式現況：只有五態與單路徑 $p$，ATMS 式支持集合未實作。

## 5. 程式現況：`invalidate` 的精確語義與反例

### 公式（程式行為的逐行轉寫）

`MemoryGraph.invalidate(m, new_state="RETRACTED")`：

$$
v(m)\leftarrow \text{new\_state};\qquad
\forall u\in\mathrm{downstream}(m):\ 
v(u)=\text{VALID}\ \Rightarrow\
v(u)\leftarrow\begin{cases}
\text{CONFLICTED}, & \text{new\_state}=\text{RETRACTED}\\
\text{STALE}, & \text{否則}
\end{cases}
\tag{2.3}
$$

回傳 `{root, new_state, affected: sorted(downstream(m))}`。
非 VALID 的下游（已 STALE／CONFLICTED／RETRACTED／UNKNOWN）
狀態不變；根節點本身無條件改為 new_state（不檢查原狀態）。

### 算例一：菱形圖（與規格語義的差距）

$a,b$ 前提，$c$ 的 $p=(a,b)$，$d$ 的 $p=(c)$，四者皆 VALID。
呼叫 `invalidate("a")` 的實際結果：
affected $=[c,d]$，$a=$ RETRACTED，$b=$ VALID，
$c=$ CONFLICTED，$d=$ CONFLICTED。

對照 §2：若 $c$ 的兩條路徑是兩個獨立最小支持 $\{a\},\{b\}$，
規格語義下 $c,d$ 應存活；程式因無支持集合結構，
把「$p$ 中任一父節點失效」一律降級。
注意 $p=(a,b)$ 在程式中語義未定：它可以讀成 AND（兩者皆需）
也可以讀成 OR（任一即可），程式行為等同 AND 且不查替代支持。
在支持集合實作之前，文件與使用者不得把 `invalidate` 的
CONFLICTED 讀成「已確認無存活支持」——它只表示「某條登記路徑受損」。

### 算例二：環

$x$ 的 $p=(y)$、$y$ 的 $p=(x)$，皆 VALID（自我支持環、無外部錨點）。
`downstream("x")` $=\{x,y\}$（根經環回到自己），
`invalidate("x")` 後 $x=$ RETRACTED、$y=$ CONFLICTED，
affected 含 $x$ 本身。程式不會無限迴圈（visited 集合），
但也不偵測「無錨點環本就不該是 VALID」——
$x,y$ 在撤銷前就是 VALID，健全性不變量（§4.1）在入圖時已被違反，
程式無入圖檢查。規格語義（§6）要求此 SCC 整體 CONFLICTED。

### 算例三：錯誤分類與根因（啟發式邊界）

`classify_error` 以規則偵測 M01–M15
（來源混淆、時間漂移、脈絡遺失、壓縮遺失、推論轉換、
信心膨脹、矛盾壓制、實體混淆、歸屬錯誤、檢索錯位、
重複強化、指令污染、錯誤泛化、版本混淆、修正失敗），
輸入是 record 的 meta 旗標（如 `context_dropped`）與 registry 對照；
docstring 明寫「Interface, not ground truth」。
`root_cause_attribution` 回傳 ancestors、affected 與
rca_components（source／temporal／path／dependency 四個 0–1 分數的平均）；
其中 dependency 分數在程式中恆為 1.0（`1.0 if affected or True else 0.0`），
故 rca_score 的下限被墊高、四分之一權重不攜帶資訊，
引用 rca_score 時必須註明此點；boundary 欄位明寫
「heuristic attribution; not causal proof」。

`manipulation.detect_memory_poisoning` 與
`detect_evidence_laundering` 是同一圖語義的偵測面：
fact 無 source_hash、已撤銷卻呈現 VALID、inference 呈現為 fact
被標記；宣稱獨立來源數大於去重後來源數被標記。
兩者皆只產出 flag（disposition 恆為
`flag_for_review_not_punishment`），不修改圖狀態。

## 6. 有環降級（規格語義，未實作部分）

### 定義與規則

先求強連通分量（SCC）並凝聚成 DAG。對每個非平凡 SCC
（節點數 $>1$ 或自環）：檢查是否存在外部錨定支持與良基排序；
兩者皆無，或含負依賴環而無法唯一裁決者，整個 SCC 及其下游
降級 CONFLICTED，等待外部裁決（新證據、人工判定、假設明示），
不得由系統自行挑選穩定狀態。CONFLICTED 不是刪除也不是成立：
保留節點、標記原因、禁止下游當作已成立前提、
允許引用為「爭議中」並附說明；新證據到達後可回到 VALID
或落到 RETRACTED，每次轉移留記錄。

### 邊界

單調方程組的最小不動點、帶外部入口的遞迴定義是良性環，
可有良好定義的解；但「良性」必須登記依據（單調性證明或錨點），
不能預設。程式現況：無 SCC 計算、無錨點檢查（§5 算例二），
本節全為規格要求，實作前不得宣稱程式處理了環語義。

## 7. 編碼一致性與 replay 的邊界

`encoding.py` 兩個玩具編碼器（詞 n-gram 雜湊、字元三元組雜湊，
維度 64、L2 正規化）與 `encoding_consistency_report`
量測兩編碼器對成對相似度的分歧（internal disagreement）
與同／異對的判別邊際（discriminability margin）。
邊界：雜湊到 64 維必有碰撞（不同詞同桶），
`_cos` 假設輸入已正規化（零向量時範數以 1 代替、餘弦為 0）；
報告的 boundary 欄位明寫 margins 是設計檢查、
不是語意有效性證據。低分歧＋低判別力（全部映到同一點）無用，
兩數必須並列——這與附錄三「指標向量報告」同一紀律。

`audit.replay_event_log(bundle, from_step, to_step)`
只是對已封存 event_log 做切片回傳，**不重算**：
它不能偵測日誌被竄改、不能驗證雜湊鏈
（程式無事件雜湊鏈實作）、順序相依性無從檢查。
附錄三 M6 Replay Consistency 的真值因此目前不可量測，
狀態應記 NOT_RUN，不得以 replay 切片功能充當重演驗證。

## 8. 走查：一次部分撤銷，規格語義 vs 程式行為

情境：$c_1$「某療法有效」有最小支持
$S_1=\{a\text{ 原始試驗},b\text{ 統計分析}\}$、
$S_2=\{d\text{ 獨立複現},e\text{ 統合分析}\}$；
$c_2$「建議納入指引」依賴 $c_1$ 與成本評估 $f$；
$c_3,c_4$ 互相引用、無外部來源。$a$ 因資料造假被撤銷。

規格語義逐步：(1) 過度刪除標記 $c_1,c_2$ 為 OVERDELETED；
(2) 重新推導：$S_1\cap\{a\}\ne\varnothing$ 但 $S_2\cap\{a\}=\varnothing$，
依 (2.2) $c_1$ 存活轉 RESTORED、信任等級依 $S_2$ 重評，
$c_2$ 隨之 RESTORED；引用 $c_2$ 的文件在意依據，
須以值＋支持聯合雜湊傳播支持變更（§3），值級 cutoff 不合法；
(3) $c_3,c_4$ 構成無錨點 SCC，整體 CONFLICTED（§6），
與本次撤銷無關，審計記錄須分清「因撤銷降級」與「因結構審計降級」。

程式行為逐步：以 $p$ 登記路徑後 `invalidate(a)` 使
$c_1,c_2$ 轉 CONFLICTED（不查 $S_2$），
$c_3,c_4$ 若皆 VALID 且不在 $a$ 下游則維持 VALID（不查環）。
兩種結果的差距正是 §2、§6 的未實作清單：
支持集合、DRed 重新推導、SCC 降級、聯合雜湊 cutoff。
修復報告只輸出「成功／失敗」會遺失存活、恢復、降級、隔離
四種結局的區別；報告格式至少須逐節點列出終態與原因分類。
