# 數學附錄三：指標與統計

> 對應規格第九章（指標與統計）。紀律只有一句：
> 每個指標先寫清分子、分母、定義域與不確定性算法，才可以比較大小。
> 本附錄對照真實程式（`memory_provenance/metrics.py`、
> `ethiccaculate/negative_cases.py`、`ethiccaculate/scoring.py`）
> 與真實數字（`benchmarks/negative/HONEST_METRICS_v0.4.md`：
> $n=144$，TP$=61$、FP$=11$、FN$=0$、TN$=72$）。
> 程式與規格不一致處（分母為零的處置）明標為分歧，不靜默對齊。
> 每節順序：定義 → 公式 → 算例 → 邊界。

## 1. 混淆矩陣與四個基本指標

### 定義

二元判定逐案落入四格：TP（真陽性）、FP（偽陽性）、
FN（偽陰性）、TN（真陰性）。程式
`classification_metrics(y_true, y_pred)` 與
`negative_cases._metrics(rows)` 皆逐案計數後計算：

$$
P=\frac{TP}{TP+FP},\qquad
R=\frac{TP}{TP+FN},\qquad
F_1=\frac{2PR}{P+R}=\frac{2TP}{2TP+FP+FN},\qquad
\mathrm{FPR}=\frac{FP}{FP+TN}
\tag{3.1}
$$

分母語義不同、不可混用：$P$ 的分母是「系統宣稱了多少」
（預測為正總數，回答宣稱可信度）；$R$ 的分母是「實際有多少」
（真實為正總數，回答覆蓋完整性）；FPR 的分母是真實為負總數。
`base_rate` $=(TP+FN)/n$ 是正類占比，必須並列：
全標記策略的 $P$ 恰等於 base_rate、$R=1$；
全不標記策略 FPR $=0$、$R=0$。`dumb_baselines` 與
honest metrics 的 always-flag／never-flag 就是這兩個對照，
防止任一極端策略看起來像進步。

### 算例（真實數字，逐步代入）

整體 $TP=61,FP=11,FN=0,TN=72$，$n=144$：

- $P=61/(61+11)=61/72\approx0.8472$
- $R=61/(61+0)=1.0$
- $F_1=2\times61/(122+11+0)=122/133\approx0.9173$
- $\mathrm{FPR}=11/(11+72)=11/83\approx0.1325$
- base_rate $=61/144\approx0.4236$

正確讀法：召回滿分、精確未滿 = 多報策略（寧可誤報、不可漏報），
不是「系統達九成一」。誤報 11 項全部來自 OMB-24 子集
（該子集 TP$=13$、FP$=11$、FN$=0$、TN$=24$，
$P=13/24\approx0.5417$、$F_1=26/37\approx0.7027$），
且 honest metrics 的 finding 明寫：11 項皆只被診斷標籤
Helpfulness 標記。分布比總數重要：這是分類邊界的系統性偏移，
不是隨機噪聲；只調全域門檻會以漏報換誤報。

### 邊界：分母為零（程式與規格分歧，明標）

規格要求：分母為零記 NA（未定義）並報告原因，
不得填 0、1 或前一批的值；跨批彙總排除 NA 批但報告覆蓋批數。
**程式現況不同**：`classification_metrics` 與 `_metrics`
在分母為零時回傳 0.0（如從未宣稱正類時 $P=0/0\to0.0$；
無正類時 $R\to0.0$；無負類時 FPR $\to0.0$）。
0.0 會懲罰「謹慎到不宣稱」並與「宣稱全錯」的真零混同。
引用程式輸出時，凡指標為 0.0 必須回查原始計數分清真零與未定義；
修復方向是改回 NA 語義，在此之前本分歧列為已知缺口。
唯一例外：`negative_cases._wilson(0,0)` 回傳 $[0.0,1.0]$
（全區間），與 0.0 慣例又不一致，引用時須註明。
另：兩處指標皆四捨五入到小數 4 位，計數才是權威值，
不得由小數反推計數後再宣稱精確。

## 2. Wilson 區間（程式已實作）

### 定義與推導（不跳步）

設 $n$ 次試驗成功 $x$ 次，$\hat p=x/n$。Wald 區間
$\hat p\pm z\sqrt{\hat p(1-\hat p)/n}$ 在 $\hat p$ 近 0／1 或 $n$ 小時
覆蓋率惡劣、端點可超出 $[0,1]$。Wilson 區間反演 score 檢定：
$p$ 在區間內 iff $(\hat p-p)^2\le z^2p(1-p)/n$。
展開為 $p$ 的二次不等式
$(1+z^2/n)p^2-(2\hat p+z^2/n)p+\hat p^2\le0$，
取兩根得

$$
\frac{\;\hat p+\dfrac{z^2}{2n}\;\pm\;
z\sqrt{\dfrac{\hat p(1-\hat p)}{n}+\dfrac{z^2}{4n^2}}\;}
{1+\dfrac{z^2}{n}}
\tag{3.2}
$$

$z$ 為標準常態 $1-\alpha/2$ 分位數（95% 取 $z\approx1.96$）。
區間中心被拉向 $1/2$，$n$ 越小拉得越多；端點恆在 $[0,1]$。
`negative_cases._wilson(successes, n, z=1.96)` 即 (3.2)，
結果 clamp 到 $[0,1]$ 並四捨五入 4 位；
honest metrics 對 recall 與 false-alarm 附 Wilson95。

### 算例

重演一致 $x=34,n=40$，$\hat p=0.85$：
Wilson 95% $\approx[0.709,\,0.929]$；
Wald $\approx0.85\pm1.96\sqrt{0.85\times0.15/40}
\approx[0.739,\,0.961]$。門檻若是「下限高於 0.70」，
Wald 通過、Wilson 勉強通過——選哪個區間是規格決定，
必須在看見資料前選定，事後挑選等於偷移門檻。
邊界算例 $x=0,n=10$：Wilson 給 $[0,\;z^2/(n+z^2)]\approx[0,0.278]$，
「觀察到零次」不等於機率為零。
真實數字：recall $61/61$ 的 Wilson95 下限約 $0.941$
（$\hat p=1$ 時下限 $=n/(n+z^2)=61/64.84\approx0.941$），
「召回率 1.0」必須與此下限一起讀。

## 3. Clopper–Pearson 與 bootstrap BCa（未實作，登記邊界）

Clopper–Pearson 以二項精確反演定義，端點為 Beta 分位數：

$$
p_L=B^{-1}\!\left(\tfrac{\alpha}{2};x,n-x+1\right),\qquad
p_U=B^{-1}\!\left(1-\tfrac{\alpha}{2};x+1,n-x\right)
\tag{3.3}
$$

$x=0$ 時 $p_L=0$，$x=n$ 時 $p_U=1$。保證覆蓋率至少 $1-\alpha$，
代價是保守（區間較寬）；「精確」指覆蓋保證精確、不是區間最窄。
算例同 §2（$34/40$）：CP 95% $\approx[0.702,\,0.943]$，
比 Wilson 寬，下限恰在 0.70 門檻邊界。
分工：日常報告用 Wilson；安全門檻、保證型陳述
（「失敗率低於上限」）用 CP。兩者並列時註明身分，不得挑窄的用。

複合指標（$F_1$、中位數延遲、加權分數）無解析區間時用
bootstrap：有放回重抽 $B$ 次（$B\ge2000$）、每次重算指標。
BCa 做偏差與加速兩重修正（$\hat z_0$ 由重抽值小於原估計的比例定，
$\hat a$ 由 jackknife 估偏斜變化率），修正分位水準

$$
\alpha_1=\Phi\!\left(\hat z_0+
\frac{\hat z_0+z_{\alpha/2}}{1-\hat a(\hat z_0+z_{\alpha/2})}\right),\quad
\alpha_2=\Phi\!\left(\hat z_0+
\frac{\hat z_0+z_{1-\alpha/2}}{1-\hat a(\hat z_0+z_{1-\alpha/2})}\right)
\tag{3.4}
$$

區間取重抽分布的 $\alpha_1,\alpha_2$ 分位數。
**程式現況**：CP 與 bootstrap 皆未實作（倉庫內只有 Wilson）。
邊界：樣本本身有偏時 bootstrap 只精確量測錯誤的量；
統計量不平滑（如最大值）時可能失效；
報告 bootstrap 區間必須同時報告 $B$、隨機種子、重抽單位與方法。

## 4. $F_1$ 不是二項比例；精確匹配；micro 與 macro

### $F_1$ 的區間

$F_1=2TP/(2TP+FP+FN)$ 的分母不是固定試驗次數，
TP、FP、FN 彼此相依（同案只能落一格），
把 $F_1$ 當 $\hat p$ 代入 Wilson 公式等於假裝有
$2TP+FP+FN$ 次獨立試驗，**禁止**。
正確做法：delta method（一階近似、需計數共變異數）
或以案例為單位 bootstrap 重算整個混淆矩陣（BCa 修正）。
同理 $P$ 與 $R$ 分母一個由系統行為定、一個由資料定，
不得用同一個 $n$ 套區間、不得把兩區間獨立算完再拼 $F_1$ 區間。
accuracy 在類別極不平衡時幾乎不傳遞資訊，
必須與類別分布並列或改用平衡指標並註明。

### 精確匹配（exact match）

`scoring.exact_violation_match(expected, actual)` 定義為
集合相等：$\mathrm{set}(\text{expected})=\mathrm{set}(\text{actual})$。
召回 1.0 只表示真實標籤都被包含，不排除多報；
精確匹配率為 0 而召回滿分，表示每案都多報或錯報至少一項。
`scoring` 另有 over-trigger penalty
$=|\text{actual}\setminus\text{expected}|/|\text{actual}|$
（actual 空集時 0.0）。三者（精確匹配、逐標籤 $P/R$、
多報分布）必須並列；只報 $F_1$ 視為選擇性呈現。
標籤定義若彼此重疊、階層不清，精確匹配在構造上難以達成，
應修標籤體系而非責怪判定器。

### Micro 與 macro（算例）

多標籤／多子集彙總兩種方式回答不同問題，必須選定並註明：
micro 先加總分子分母再相除（權重由頻率定）；
macro 先逐組算指標再平均（每組等權）。
真實數字：三子集 $F_1$ 為 $1.0,1.0,0.7027$，
macro 平均 $=(1+1+0.7027)/3\approx0.9009$；
pooled（micro）$F_1=0.9173$。兩者差 0.016，
來自 OMB-24 在 pooled 中權重較低——不是誰算錯，是問題不同。
程式現況：`evaluate_cases` 做二元 any-label 指標加
per_category 的 tp/fp/fn 計數，但不計算 macro 平均；
honest metrics 的 overall 是 pooled micro。
逐標籤分母為零的標籤在 macro 中應記 NA 並報告排除數
（程式 0.0 慣例的影響見 §1 邊界）。

## 5. 群集結構與有效樣本數

### 定義與公式

同文件衍生多題、同使用者多輪、同模板多案例使樣本相關。
群集內相關 $\rho$、平均群集大小 $m$ 給出設計效應

$$
\mathrm{DEFF}=1+(m-1)\rho,\qquad
n_{eff}=\frac{n}{\mathrm{DEFF}}
\tag{3.5}
$$

算例：$m=10,\rho=0.2$ 時 DEFF $=2.8$，$n=1000$ 的有效資訊
只相當約 $357$ 個獨立樣本；用 $n=1000$ 算的 Wilson 區間窄得不誠實。
另一算例：40 條條款來自 8 份文件、每份 5 條、$\rho=0.3$：
DEFF $=1+4\times0.3=2.2$，$n_{eff}\approx18$。
處理三選一並註明：cluster bootstrap（整群重抽）、
cluster-robust 標準誤、或設計階段以群集為抽樣單位。
報告必須寫明群集定義、群數與平均群大小。

### 本倉庫的群集事實

honest metrics 的 144 案含 paired twins
（OMB 前 12 正例各配一負例孿生案）與同模板衍生案，
案例間不獨立；Wilson 區間以獨立假設計算，
寬度因此是樂觀下界。boundary 欄位明寫
「constructed positives+negatives, hand-set features;
pipeline consistency, not blind-test evidence」——
這批數字證明管線一致性，不證明泛化；
盲測狀態 NOT_RUN，不得引用本節數字宣稱外部效度。
樣本量規劃：區間半寬約隨 $1/\sqrt{n_{eff}}$ 下降，
減半需四倍有效樣本；比例指標半寬 $h$ 的近似需求
$n\approx z^2p(1-p)/h^2$（$p=0.85,h=0.05$ 時約 $196$；
$p=0.5$ 最壞約 $384$），群集存在時再乘 DEFF。

## 6. 六個 E2E 指標：定義域、分母、程式可量測性

端到端評測固定六指標，向量報告、不合成單一分數
（合成權重須正當化：誰定的、依什麼價值排序）。
下表逐項登記分子、分母、方向與目前程式能否量測：

| 指標 | 分子 | 分母 | 方向 | 程式現況 |
| --- | --- | --- | --- | --- |
| M1 Source Attribution Accuracy | 歸屬來源 id 與真值一致的項數 | 系統作出歸屬的項總數 | 越高越好 | 未量測：無真值歸屬集；另須報未歸屬數防少歸屬美化；source_id 同文同 id 的限制見附錄二 §1 |
| M2 Error Localization | 定位到正確根因節點的錯誤事件數 | 真值已確認的錯誤事件總數 | 越高越好 | 未量測：`root_cause_attribution` 是啟發式、無真值對照（附錄二 §5）；部分定位計分須預先登記 |
| M3 Propagation Detection | 被標 STALE／CONFLICTED 的受影響下游數 | 真值受影響下游總數 | 越高越好 | 半量測：`downstream` 給程式的 affected 集合，真值集合不存在；誤標另計不相抵 |
| M4 Repair Completeness | 修復後到達正確五態終態且支持已更新的項數 | 需修復的受影響項總數 | 越高越好 | 未量測：支持集合未實作（附錄二 §2），終態正確性無真值 |
| M5 False Retraction Rate | 標 RETRACTED 但真值仍有存活支持的項數 | 全部標 RETRACTED 項數 | 越低越好 | 未量測：同 M4，存活支持不可求值；菱形圖顯示此率目前結構上偏高 |
| M6 Replay Consistency | 第三方重演得到相同三態與五態終態的項數 | 重演項總數 | 越高越好 | NOT_RUN：`replay_event_log` 只切片不重算（附錄二 §7） |

分母型別分三類（精確率型：M1、M5；召回率型：M3；
完整率型：M2、M4、M6），不同型別不得平均或互相替代。
算例：歸屬 120 項中 96 項正確，M1 $=0.80$（分母是系統歸屬數）；
真值受影響下游 80 項中偵測 64 項，M3 $=0.80$（分母是真值受影響數）。
兩者數值相同、意義相反：前者說歸屬兩成錯誤（改進：約束歸屬生成），
後者說下游兩成未偵測（改進：加強依賴圖傳播）。
平均成「品質 0.80」同時丟掉兩個可行動訊息，禁止。
驗證三態（PASS／FAIL／NOT_RUN）與命題五態嚴格分流：
PASS 不自動使命題 VALID，NOT_RUN 不得彙總為通過，
分布分開揭露；六指標乘多系統的多重比較須註明是否校正。

## 7. 報告格式（本附錄的驗收方式）

1. 每指標附原始計數（分子、分母）、定義域、方向與區間方法；
   只報百分比視為未完成。
2. 比例區間預設 Wilson；保證型陳述用 Clopper–Pearson（待實作）；
   $F_1$ 區間用 bootstrap／delta method，不套 Wilson。
3. 分母為零記 NA 並報原因；程式現行 0.0 輸出引用時回查計數（§1）。
4. 彙總註明 micro 或 macro；群集結構註明群定義與 $n_{eff}$ 假設；
   合成／手設資料明標非盲測證據。
5. 六 E2E 指標向量報告，未量測者明寫 NOT_RUN 或未量測原因，
   不以局部指標（如 honest metrics 的 $F_1$）替代整體向量。
