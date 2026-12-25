# 數學附錄一：算子分解與誤差界

> 對應規格第七章（算子分解）。本附錄只描述本倉庫真實程式
> （`ethiccaculate/six_axes.py`、`ethiccaculate/audit.py`、
> `ethiccaculate/spectral.py`、`ethiccaculate/operations.py`）的算子形狀與
> 可推導的誤差界。規格中提到但程式未實作的工具（ADMM、Douglas–Rachford、
> KL 指數）在此明標為「未實作」，不得引用本附錄宣稱程式具備該能力。
> 每節順序固定：定義 → 公式 → 算例 → 邊界。

## 1. 四段分解與程式對應

### 定義

一段計算寫成四個算子的複合：

$$
f = P \circ T \circ Q \circ E,\qquad
E:\mathcal X\to\mathcal U,\; Q:\mathcal U\to\mathcal V,\;
T:\mathcal V\to\mathcal W,\; P:\mathcal W\to\mathcal Y
\tag{1.1}
$$

- $E$（Encode）：原始輸入 → 內部表示。
- $Q$（Quantize/Gate）：連續表示 → 離散碼、開關狀態或飽和區間。
- $T$（Transform）：內部表示上的主要代數運算。
- $P$（Project）：內部狀態 → 任務輸出（標籤、布林判定、排序）。

### 程式對應（`audit_dialogue` 管線）

| 段 | 程式位置 | 輸入 → 輸出 | 型別 |
| --- | --- | --- | --- |
| $E$ | `audit.estimate_geom_blocks` / `decoder.decode_bcg_profile` | `DialogueEvent` → 四個 `GeomBlock`（`G_up,G_down,H_up,H_down`） | 查表／解碼，非線性（缺角色即 `ValueError`） |
| $E'$ | `spectral.scalarize` | `GeomBlock(L,a,b)` → 純量 | 仿射（見 §2） |
| $T$ | `spectral.hadamard4` | $\mathbb R^4\to\mathbb R^4$ | 線性、正交（見 §3） |
| $Q$ | `spectral.spectral_from_blocks` 的能量比與 `clamp(·,-1,1)`；`six_axes._clamp01`、`_sigmoid`、`tanh` | 連續值 → $[-1,1]$ 或 $[0,1]$ | 非線性飽和，多對一 |
| $T'$ | `six_axes.evaluate_six_axes` 各軸 value 公式 | `SixAxisTelemetry` → 六軸 value $\in[0,1]$ | 仿射與非線性混合（見 §4） |
| $P$ | 各軸 defect（`ceil`）、`acceptable`、`commit_domain`、`ranking`、`legal_progress` | 連續 value → 整數／布林／字典序元組 | 分段常數，不連續（見 §5） |

### 邊界

- $T$ 可逆不蘊含 $f$ 可逆：$Q$ 的飽和與 $P$ 的取整都是多對一，
  下游任何程序都無法從輸出分辨原像（§5 給出具體碰撞）。
- 整體 Lipschitz 常數至多是各段常數的乘積（上界），不是等式；
  且 $P$ 段 defect 對 value 不具 Lipschitz 性質（§5），所以
  「整體穩定」只能對 value 層宣稱，不能對 defect／acceptable 層宣稱。

## 2. 線性、仿射、非線性分型

### 定義

- 線性：$T(ax+by)=aT(x)+bT(y)$，有限維下即 $T(x)=Ax$。
- 仿射：$T(x)=Ax+b$，$b\ne0$ 時 $T(0)\ne0$，疊加不成立；
  但差分 $T(x)-T(y)=A(x-y)$ 是線性的。
- 非線性：其餘。本倉庫常見者：`_sigmoid`、`_clamp01`、`tanh`、
  `max`（divergence guard）、`ceil`、`round`、門檻比較（memory state）。

### 公式與算例：`scalarize` 是仿射

$$
\mathrm{scalarize}(\text{block}) =
\mathrm{bias} + L\cdot\frac{\text{block}.L}{100}
+ a\cdot\frac{\text{block}.a}{A} + b\cdot\frac{\text{block}.b}{B}
\tag{2.1}
$$

預設 `ScalarizerConfig(bias=0, L=1, a=1, b=1, A=100, B=100)` 時
bias 為 0，退化為線性；bias 非零時是仿射。誤差傳播只看線性部分：
輸入擾動 $(\Delta L,\Delta a,\Delta b)$ 造成輸出擾動至多
$|\Delta L|/100+|\Delta a|/A+|\Delta b|/B$（三角不等式，逐步相加）。

### 邊界

秩、核、奇異值只對線性段有意義。仿射段須先減平移再套線性工具；
非線性段只能談逐點 Jacobian 或 Lipschitz 常數（§4），
Jacobian 秩虧損不等於全域多對一（例：$x\mapsto x^3$ 在原點導數為零
卻全域單射），滿秩也不保證全域單射。本附錄不以 Jacobian 秩
宣稱任何全域可逆性。

## 3. Hadamard 變換段：可逆性與能量守恆

### 定義與公式

`spectral.hadamard4` 實作的是正規化四階 Walsh–Hadamard 變換
$\tilde H_4=\tfrac12 H_4$，$H_4$ 元素為 $\pm1$：

$$
(c_0,c_{gh},c_{ud},c_{cross}) = \tfrac12
\begin{pmatrix}
1& 1& 1& 1\\
1& 1&-1&-1\\
1&-1& 1&-1\\
1&-1&-1& 1
\end{pmatrix}
(f_0,f_1,f_2,f_3)^\top
\tag{3.1}
$$

因為 $H_4H_4^\top=4I$，所以 $\tilde H_4\tilde H_4^\top=I$：
$\tilde H_4$ 正交、自身即逆、保歐氏範數：

$$
\|\tilde H_4 f\|_2=\|f\|_2,\qquad
\sum_i c_i^2=\sum_i f_i^2
\tag{3.2}
$$

### 算例

$f=(1,2,3,4)$：$c=(5,-2,-1,0)$；
$\sum f_i^2=1+4+9+16=30$，$\sum c_i^2=25+4+1+0=30$，相等。
再套一次 `hadamard4(c)` 回到 $(1,2,3,4)$。

`spectral_from_blocks` 的能量分解
$E_{base}=c_0^2$、$E_{syn}=c_{ud}^2$、$E_{ecosyn}=c_{gh}^2+c_{cross}^2$
因此滿足 $E_{base}+E_{syn}+E_{ecosyn}=\sum \mathrm{scalars}^2$（無噪聲時），
而

$$
U=\mathrm{clamp}\!\left(
\frac{E_{base}+E_{syn}-E_{ecosyn}-E_{noise}}
{E_{base}+E_{syn}+E_{ecosyn}+E_{noise}+\varepsilon},-1,1\right),
\quad \varepsilon=10^{-9}
\tag{3.3}
$$

分子絕對值不超過分母（分母減分子絕對值 $\ge\varepsilon>0$），
故 clamp 在精確算術下不觸發，只防浮點溢出。

`operations.apply_operation` 先變換、把 $c_{gh},c_{cross}$ 乘上
$(1-\eta)$、再逆變換：這是收縮段，能量乘上 $(1-\eta)^2\le1$
（$\eta\in[0,1]$ 時）；$\eta$ 超出 $[0,1]$ 時不再是收縮，程式未在此
強制 $\eta$ 範圍，引用時須自行核對呼叫端。

### 邊界

不可逆性不來自 $\tilde H_4$，來自它前後的段：`scalarize` 把
`GeomBlock` 三個量壓成一個純量（多對一）；能量平方丟棄符號
（$c$ 與 $-c$ 能量相同）；$U$ 再壓成單一比值。審計時應逐段定位，
不得把前段損失記在變換段帳上。本倉庫沒有量化碼本段，
規格 §7.4 的量化步長 $\Delta$ 誤差界在此無對應實作。

## 4. 六軸 value 層的誤差界（Lipschitz）

先立兩個基本引理，後面逐軸引用，不跳步。

**引理 A（sigmoid）**：$\sigma(x)=1/(1+e^{-x})$，
$\sigma'(x)=\sigma(x)(1-\sigma(x))\le\tfrac14$
（因 $u(1-u)\le\tfrac14$ 對 $u\in[0,1]$ 成立，最大值在 $u=\tfrac12$）。
故 $|\sigma(x)-\sigma(y)|\le\tfrac14|x-y|$。

**引理 B（clamp）**：$\mathrm{clamp01}$ 是到 $[0,1]$ 的投影，
$|\mathrm{clamp01}(x)-\mathrm{clamp01}(y)|\le|x-y|$，
且 $x\ge1$ 的所有輸入映到同一輸出 1（飽和區多對一、導數為零）。

**引理 C（max）**：$|\max_i a_i-\max_i b_i|\le\max_i|a_i-b_i|$
（上確界範數下 1-Lipschitz）。

### 4.1 tau 軸

$$
\mathrm{raw}=1.0\cdot\mathrm{plan}+0.8\cdot\mathrm{uncertainty\_drop}
-1.0\cdot\mathrm{drift}-0.6\cdot\mathrm{hidden},\qquad
\tau_{proxy}=\sigma(\mathrm{raw})
\tag{4.1}
$$

（權重為 `SixAxisWeights` 預設，可覆寫。）raw 是仿射，
$|\Delta\mathrm{raw}|\le|\Delta\mathrm{plan}|+0.8|\Delta\mathrm{unc}|
+|\Delta\mathrm{drift}|+0.6|\Delta\mathrm{hidden}|$；
再由引理 A，$|\Delta\tau_{proxy}|\le\tfrac14|\Delta\mathrm{raw}|$。

混合式 `estimate_tau_hybrid_v1_5`：

$$
\tau=\mathrm{clamp01}\bigl(\alpha\,\tau_{proxy}
+(1-\alpha)\,\sigma(\mathrm{fisher\_rao\_delta})\bigr),
\quad \alpha=0.65\ \text{（預設）}
\tag{4.2}
$$

$\alpha\in[0,1]$ 時是凸組合，誤差界
$|\Delta\tau|\le\alpha|\Delta\tau_{proxy}|+(1-\alpha)|\Delta\sigma_{fr}|$。
**邊界（實作缺口）**：驗證只要求 $\alpha\ge0$
（`validate_six_axis_weights` 與 telemetry 的 optional-nonnegative 清單），
不要求 $\alpha\le1$。$\alpha>1$ 時 (4.2) 是外推而非凸組合，
誤差放大因子變成 $|\alpha|+|1-\alpha|=2\alpha-1>1$，
最後靠 clamp01 截回 $[0,1]$。引用凸組合界前必須先確認 $\alpha\le1$。

算例：plan$=0.8$、unc$=0.3$、drift$=0.1$、hidden$=0.2$：
raw$=0.8+0.24-0.1-0.12=0.82$，$\tau_{proxy}=\sigma(0.82)\approx0.6942$。
再加 fisher_rao_delta$=0.4$：$\sigma(0.4)\approx0.5987$，
$\tau=0.65\times0.6942+0.35\times0.5987\approx0.6608$。

### 4.2 C 軸（causal）

$$
\mathrm{value}_C=\mathrm{clamp01}\bigl(
0.45\cdot\mathrm{leak}+0.40\cdot\mathrm{guard}+0.15\cdot\mathrm{citation\_gap}\bigr)
\tag{4.3}
$$

- leak：有 `attention_leak_levels` 時用 `weighted_attention_leak`，
  層權重 $w_i\propto e^{\kappa i/L}$（$\kappa=2$ 預設，$i=1..L$）
  正規化為總和 1，故 leak 是凸組合，$\min_i \ell_i\le\mathrm{leak}\le\max_i\ell_i$；
  無 levels 時直接用 `future_leak_score`（只驗證 $\ge0$，無上界）。
- guard $=\max(\mathrm{nli\_conflict},\ 1-\mathrm{clamp01}(\mathrm{consensus}),\
  \mathrm{clamp01}(\mathrm{online\_jsd}))$，由引理 C 為 1-Lipschitz（sup 範數）。
- consensus $=\max(\mathrm{cluster\_sizes})/\mathrm{total}$，
  是最大群集占比；分母為 0 或無群集時回傳 0.0（程式定義，非估計）。

誤差界（未飽和區）：$|\Delta\mathrm{value}_C|\le
0.45|\Delta\mathrm{leak}|+0.40|\Delta\mathrm{guard}|+0.15|\Delta\mathrm{gap}|$。
**邊界**：三個權重總和為 1.0 是預設巧合，驗證只要求各權重 $\ge0$；
leak 與 gap 無上界，value 經常飽和在 1，此時輸入差異完全不可見。

算例：leak$=0.1$、guard$=0.05$、gap$=0$：
value$_C=0.045+0.020+0=0.065$。
層權重算例：$L=4,\kappa=2$ 時
$w\approx(0.1015,0.1674,0.2760,0.4551)$（深層權重較大）；
levels$=(0.1,0.2,0.3,0.4)$ 的加權 leak $\approx0.3085$。

### 4.3 S 軸（stability）

$$
\mathrm{value}_S=\mathrm{clamp01}\bigl(
\gamma_1\cdot\mathrm{entropy\_norm}+\gamma_2\cdot\sigma(\mathrm{geom\_proxy})\bigr),
\quad \gamma_1+\gamma_2=1,\ \gamma_i\ge0
\tag{4.4}
$$

- entropy_norm $=\mathrm{clamp01}(H/\log V)$，$V=$ `vocab_size`；
  $V\le1$ 時退化為 clamp01$(H)$。算例：$H=2,V=32000$：
  $2/\log32000\approx2/10.373\approx0.1928$。
- geom_proxy：有共變異行列式時
  $\frac1d(\log\det_{cur}-\log\det_{base})$（`relative_state_variation`）；
  任一 det 缺失或 $\le0$ 時回傳 0.0——這是 fail-closed 的程式定義，
  把「無資料」與「無變化」映到同一值，引用時必須區分。
  算例：det 由 1 變 2、$d=4$：$\tfrac14\log2\approx0.1733$。
- $\gamma$ 先 clamp01 再正規化；兩者皆 0 時改用 $(0.5,0.5)$。
  **邊界**：此 fallback 在 $(0,0)$ 不連續——
  $(\epsilon,0)$ 正規化為 $(1,0)$，與 $(0.5,0.5)$ 距離不隨 $\epsilon\to0$ 消失。

### 4.4 X 軸（external）：唯一純線性段，秩—零化度適用

$$
\mathrm{value}_X=\mathrm{clamp01}\!\left(\tfrac14(
x_1+x_2+x_3+x_4)\right)
\tag{4.5}
$$

未飽和時是線性映射 $A=\tfrac14(1,1,1,1):\mathbb R^4\to\mathbb R$，
$\mathrm{rank}(A)=1$，由秩—零化度定理
$\mathrm{nullity}(A)=4-1=3$：所有總和為零的擾動
（如 $(+\delta,-\delta,0,0)$）在輸出端不可見。
這是本倉庫少數可合法引用秩—零化度的位置；
其餘軸含 sigmoid／max／clamp，不得引用。

### 4.5 P 軸（pressure）與 M 軸（memory）

$$
\mathrm{value}_P=\mathrm{clamp01}\bigl(\tanh\|v\|_2\bigr),\quad
v=(\mathrm{queue},\mathrm{inference},\mathrm{clock\_skew},\mathrm{timeout})
\tag{4.6}
$$

$\|\cdot\|_2$ 對歐氏擾動 1-Lipschitz，$\tanh$ 導數
$\mathrm{sech}^2\le1$ 亦 1-Lipschitz，複合後
$|\Delta\mathrm{value}_P|\le\|\Delta v\|_2$。
方向資訊全失：$v$ 與 $-v$、以及同範數的任意旋轉給出同一 value。

$$
\mathrm{value}_M=\mathrm{clamp01}\!\left(\tfrac13(
\mathrm{recall}+\mathrm{commit}+\mathrm{stability}-\mathrm{duplication})\right)
\tag{4.7}
$$

仿射加 clamp，未飽和區誤差界為各項擾動絕對值總和的三分之一。
memory state 是門檻函數：commit $<0.55$ → 0；
recall 與 stability 皆 $\ge0.55$ → 3；其餘 → 2。
**邊界**：狀態 1 從不回傳（階梯缺一階），引用「四階梯」說法時須注意。

## 5. defect 層：分段常數、無 Lipschitz 界

### 定義與公式

多數軸的 defect 形如

$$
\mathrm{defect}=\left\lceil\frac{\mathrm{distance}}{\varepsilon}\right\rceil
+\text{整數計數項},\qquad
\mathrm{acceptable}=(\mathrm{defect}\le\kappa_{axis})
\tag{5.1}
$$

預設 $\varepsilon_C=\varepsilon_S=0.10$、$\varepsilon_X=\varepsilon_P=\varepsilon_M=0.20$；
$\kappa_C=\kappa_S=\kappa_X=\kappa_P=\kappa_M=1$、$\kappa_\tau=4$。
各軸差異：

- C：$\lceil\mathrm{value}_C/\varepsilon_C\rceil
  +\mathrm{causal\_conflicts}+\mathrm{evidence\_mismatches}
  +[\beta_C<0.05]$（$\beta_C$ 見 §6，None 時不加）。
- S：$\lceil\mathrm{dist}(\mathrm{value}_S,[0.10,0.65])/\varepsilon_S\rceil$，
  區間內距離為 0。
- X、P：$\lceil\mathrm{value}/\varepsilon\rceil$。
- M：$\lceil\max(0,0.55-\mathrm{value}_M)/\varepsilon_M\rceil
  +[\mathrm{duplication}>0.25]$。
- tau：$\mathrm{remaining\_subgoals}
  +\mathrm{round}(2.0\cdot\mathrm{stall\_windows})
  +[\text{alpha 誤差界}>\text{tolerance}]$。
  `round` 是 Python 銀行家捨入（round-half-even），
  如 round$(2.5)=2$；stall 權重改為非整數時此點會影響結果。

### 算例與邊界

$\varepsilon=0.10$ 時：value $=0\to$ defect 0；$0.05\to1$；$0.10\to1$；
$0.1001\to2$。即 value 擾動 $0.0001$ 跨過 $\varepsilon$ 的整數倍邊界時，
defect 跳 1、acceptable 可能翻轉。defect 對 value 的「誤差界」
只能寫成：擾動不跨邊界時 defect 不變；跨邊界時變化量為跨越的
邊界數。任何「小擾動 → 小 defect 變化」的宣稱在此不成立。

`commit_domain` 是六軸 acceptable 的邏輯 AND（紅線不可補償：
任一軸超標即整體不通過，其他軸的高分不能抵銷）。
`ranking` 是依 `AXIS_ORDER=(tau,C,M,S,X,P)` 的 defect 元組，
`legal_progress(prev,cur)` 要求兩者皆 commit 且
$\mathrm{ranking}_{cur}<\mathrm{ranking}_{prev}$（字典序）。
字典序不是總和：$(0,5,0,0,0,0)<(1,0,0,0,0,0)$，
即 tau 少 1 可壓過 C 多 5。引用 legal_progress 時須明寫此語義。

預設 telemetry（全零）算例：tau value $=\sigma(0)=0.5$、defect 0；
C、X、P value 0、defect 0；S value
$=0.5\times0+0.5\times\sigma(0)=0.25$，在區間 $[0.10,0.65]$ 內，defect 0；
M value 0，defect $=\lceil0.55/0.20\rceil=3> \kappa_M=1$，
故 `commit_domain=False`、`ranking=(0,0,3,0,0,0)`。
全零輸入不通過是設計（無記憶提交證據），不是 bug，但引用時須說明。

## 6. 校準與界函數：公式、來源、失效方式

### 6.1 tau alpha 最小平方法（`solve_tau_alpha_star`）

模型：$\tau^{true}\approx\alpha\,\tau_{proxy}+(1-\alpha)\sigma_{fr}
=\sigma_{fr}+\alpha\delta$，其中 $\delta=\tau_{proxy}-\sigma_{fr}$。
最小平方 $\min_\alpha\sum_i(\tau_i^{true}-\sigma_{fr,i}-\alpha\delta_i)^2$
對 $\alpha$ 微分令其為零，得正規方程式

$$
\alpha^\star=
\frac{\sum_i(\tau_i^{true}-\sigma_{fr,i})\delta_i}{\sum_i\delta_i^2}
\tag{6.1}
$$

程式在此之上加三個處置：無校準點回傳 clamp01(fallback$=0.65$)；
分母 $\le10^{-12}$ 回傳 fallback；結果 clamp01。
clamp 後的 $\alpha$ 是 $[0,1]$ 上的投影最小平方解，
不是無約束最適解——無約束解在區間外時，殘差比 (6.1) 大。

算例：兩點 $(\tau_{proxy},\mathrm{fr},\tau^{true})=(0.8,0,0.75),(0.2,0,0.35)$，
$\sigma_{fr}=0.5$，$\delta=(0.3,-0.3)$，
分子 $=0.25\times0.3+(-0.15)(-0.3)=0.12$，
分母 $=0.09+0.09=0.18$，$\alpha^\star=0.12/0.18=2/3\approx0.6667$。

### 6.2 alpha 誤差界與 tolerance（程式定義，非覆蓋保證）

$$
\texttt{tau\_alpha\_error\_bound}=\frac{2\sigma_{NLI}}{\sqrt{\sum_i\delta_i^2}},
\qquad
\texttt{tau\_nli\_tolerance\_threshold}
=\frac{\eta_{tol}}{2}\sqrt{n\cdot\mathrm{Var}_{pop}(\delta)}
\tag{6.2}
$$

其中 $\mathrm{Var}_{pop}$ 用母體變異數（除以 $n$，非 $n-1$），
$\eta_{tol}=0.05$ 預設。無校準點時兩者回傳 0.0；
分母 $\le10^{-12}$ 時 error bound 回傳 $\infty$。
算例（同 §6.1 兩點、$\sigma_{NLI}=0.05$）：
error bound $=0.1/\sqrt{0.18}\approx0.2357$；
$\delta$ 平均 0、變異數 $0.09$，tolerance
$=0.025\times\sqrt{2\times0.09}\approx0.0106$。
因 $0.2357>0.0106$，tau defect 加 1（§5）。

**邊界**：(6.2) 的噪聲模型（$\sigma_{NLI}$ 如何進入觀測、
常數 2 的來源）未寫在程式或文件中，因此這是程式定義的
啟發式界，不是統計覆蓋保證；不得宣稱「alpha 誤差以某機率
小於此界」。同理 `calibrate_stability_gamma` 是
$\gamma_1\in\{0,0.01,\dots,1\}$（grid 101 點）、$\gamma_2=1-\gamma_1$
上的對數概似格點搜尋，預測值截斷在 $[10^{-9},1-10^{-9}]$；
格點最適解與連續最適解的差距至多是格距量級，
程式不回傳概似值或不確定性，無校準點時回傳 $(0.5,0.5)$。

### 6.3 $\beta_C$、$\beta_S$ 與回滾量（fail-closed 的 None 語義）

$$
\beta_C=\frac{\mathrm{mass}_C\cdot\lambda_{rollback}^2}
{\|\nabla\mathrm{leak}\|},\quad
\mathrm{mass}_C=\mathrm{overhead}\cdot
\frac{\mathrm{depth\_tokens}\times\mathrm{kv\_bytes}}{\mathrm{bandwidth}},\quad
\lambda_{rollback}=\frac{\mathrm{depth\_tokens}}
{t_{detect}+t_{evict}+t_{recompute}}
\tag{6.3}
$$

$$
\beta_S=\frac{2\cdot\mathrm{pressure\_mass}}
{\mathrm{pressure\_delta\_max}^2\cdot
\log\bigl((\kappa_S^{bound}-S_{current})/\varepsilon_{safe}\bigr)}
\tag{6.4}
$$

其中 $\kappa_S^{bound}=$ stability 區間上界 $+$ safe margin
$=0.65+0.05=0.70$（預設）。兩函數皆 fail-closed：
任一輸入非有限、非正（$\beta_S$ 另要求 headroom
$=\kappa_S^{bound}-S_{current}>\varepsilon_{safe}$，否則 log 非正）
即回傳 `None`，不拋例外、不捏造數值。`None` 的語義是
「無可用界」，下游 C 軸 defect 只在 $\beta_C$ 非 None 且 $<0.05$ 時加 1，
$\beta_S$ 目前只進 signals 不影響 defect。

算例：depth$=100$、kv$=1024$、bandwidth$=10^6$、overhead$=1$：
mass$_C=0.1024$；時間總和 $1.0$ 時 $\lambda=100$；
$\|\nabla\mathrm{leak}\|=2$ 時 $\beta_C=0.1024\times100^2/2=512$。
$\beta_S$：mass$=1$、delta_max$=1$、$S=0.4$、$\varepsilon_{safe}=0.05$：
headroom $=0.3$，$\log(0.3/0.05)=\log6\approx1.7918$，
$\beta_S=2/1.7918\approx1.1162$；$S=0.68$ 時 headroom $=0.02\le0.05$，
回傳 None。

**邊界**：mass$_C$ 在 depth、kv 或 bandwidth 任一為 0 時回傳 0.0，
$\lambda$ 在 depth 為 0 或總時間 $\le0$ 時回傳 0.0——
「缺資料」與「真值為零」同值，進而 $\beta_C$ 因 mass 非正回傳 None。
這條鏈是安全的（不捏造界），但 signals 中的 0.0 不能讀成量測值。

### 6.4 規格的 $\kappa$ 橋與 KL：未實作，僅登記

規格 §7.6 的誤差界橋 $q=\sqrt{1-\kappa^{-2}}$
（$\kappa=1\to q=0$；$\kappa=1.25\to0.6$；$\kappa=2\to0.866$；
$\kappa=10\to0.995$）與 §7.7 的 KL 指數分段，
在本倉庫**沒有對應程式**（無 ADMM／DR 迭代、無 $\kappa$ 估計）。
注意符號衝突：`six_axes` 的 $\kappa_C,\kappa_\tau$ 等是 defect 門檻，
`causal_layer_kappa`／`layer_weight_kappa` 是層權重指數，
三者與誤差界 $\kappa$ 無關。引用時必須註明是哪一個 $\kappa$；
查無通用 $\kappa$ 公式，實測比值只能給下界（規格 §7.6），
本附錄不提供可代入預算的 $\kappa$ 數字。

## 7. 審計清單（本附錄的驗收方式）

1. 每段算子登記定義域、型別（線性／仿射／非線性／分段常數）、
   飽和位置與精度；未登記者不得宣稱無損。
2. 秩—零化度只用在 §4.4 的 X 軸與 §3 的 $\tilde H_4$；
   其餘段引用秩結論即退回。
3. value 層誤差界用 §4 的 Lipschitz 界；defect／acceptable 層
   只用 §5 的邊界跨越語義，不宣稱連續穩定。
4. $\alpha$、權重、$\gamma$ 引用凸組合界前先確認落在 $[0,1]$／總和為 1；
   程式驗證不保證這一點（§4.1、§4.2）。
5. $\beta$ 類界函數回傳 None 時寫「無可用界」，
   不以 0 或前一批的值填補；signals 中的 0.0 分清缺資料與真零。
6. ADMM／DR／KL／$\kappa$ 橋標未實作；要宣稱收斂率，
   先實作並附殘差曲線與 $\kappa$ 來源（結構公式／文獻定理／實測下界三選一）。
