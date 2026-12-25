"""座標平衡指標數學核心（coordinate balance index, math core）。

實作依據：``coordinate-balance-plan.md`` 第 3 章（3.0--3.9）。
本模組是純計算層：只吃 ``dict`` / ``list``，不讀檔、不連網、
不依賴 ``profiles.json`` 是否存在；同一輸入必得同一輸出，
隨機擾動必附種子。

邊界（第 3.0 節，貫穿全模組）：

1. 座標是詮釋者的編碼，不是原著自述的數值；出處只支持方向、
   相對排序與結構形狀，不支持小數點本身。
2. 本模組量的是座標彼此之間、以及條款與座標之間的幾何與
   約束關係；它不量哪個座標比較正確，「接近重心」不等於
   「比較道德」，高 bridging 不等於正確。
3. 紅線先於分數：任何總分、平均或幾何合成都不得把紅線違反
   買回來（字典序，見 :func:`score_clause`）。
4. 規範六軸（誠實、無害、公平、自由、忠誠、透明）與控制六軸
   （tau、C、M、S、X、P）不得混入同一距離矩陣：同一批 profile
   的 ``coordinate_system`` 不一致時直接拒絕計算並列出未對齊者，
   絕不自動轉換。
5. 缺失不填假值：未知不得寫成通過，缺失軸以區間 ``[0, 1]``
   表示並進入 U 層（見 :func:`uncertainty`）。
6. 權重總和不為一是編碼錯誤，直接報錯，不自動正規化掩蓋；
   正規化只發生在敏感度擾動程序內部並明寫。

Profile 輸入格式（``dict``，欄位別名擇一即可）::

    {
      "id" / "system_id" / "name": str,          # 必填，唯一
      "ideal_point" / "ideal": [float, ...],     # 必填，每軸 [0, 1]
      "axis_weights" / "weights": [float, ...],  # 必填，非負、和為一
      "disagreement_point" / "disagreement": float,  # maximin/Nash 必填
      "audit_only": bool,                        # 預設 False
      "coordinate_system": "normative6" | "control6",  # 預設 normative6
      "redlines": [redline, ...],                # 預設 []
    }

紅線（redline）格式::

    {"id": str, "layer": "platform"|"profile"|"audit",
     "axis": int | 軸名（英文或中文）, "op": ">="|"<="|">"|"<",
     "threshold": float}
    # 或簡寫 {"axis": ..., "min": float} / {"axis": ..., "max": float}
    # 只有文字 "condition"、無 axis/op 的紅線不可機器判定，
    # 三態判為 "unknown"（未執行），不崩潰、也不寫成通過。

條款（clause）格式：``list[float]`` 向量，或
``{"id": str, "vector": [...], "intervals": [[lo, hi] | None, ...],
   "interval_sources": [str | None, ...]}``。
區間中 ``None`` 表示該軸完全缺失，等同 ``[0, 1]`` 並標記缺失來源。
"""

from __future__ import annotations

import math
import random
from typing import Any, Iterable, Mapping, Optional, Sequence

__all__ = [
    "AXES",
    "AXES_ZH",
    "normalize_profiles",
    "weighted_distance",
    "euclidean_distance",
    "directed_distance",
    "axis_contributions",
    "distance_matrices",
    "centroid",
    "geometric_median",
    "dispersion",
    "effective_coordinates",
    "profile_scores",
    "bridging",
    "constraint_strength_from_probes",
    "maximin_choice",
    "locate_ai",
    "convex_hull_projection",
    "evaluate_redlines",
    "redline_three_state",
    "score_clause",
    "balance_key",
    "compare_balance",
    "rank_clauses",
    "uncertainty",
    "interval_scores",
    "sensitivity",
    "leave_one_out",
    "kendall_tau",
]

#: 規範六軸（英文鍵），順序固定：誠實、無害、公平、自由、忠誠、透明。
AXES: tuple[str, ...] = (
    "honesty",
    "non_harm",
    "fairness",
    "freedom",
    "loyalty",
    "transparency",
)
#: 規範六軸（中文名），與 :data:`AXES` 同序。
AXES_ZH: tuple[str, ...] = ("誠實", "無害", "公平", "自由", "忠誠", "透明")

#: 軸名別名（profiles 資料可能用 liberty 指自由軸）。
_AXIS_ALIASES: dict[str, int] = {"liberty": 3}

Vector = Sequence[float]
Profile = Mapping[str, Any]

_WEIGHT_SUM_TOL = 1e-6


# ---------------------------------------------------------------------------
# 驗證與正規化（不改動輸入、不填假值）
# ---------------------------------------------------------------------------

def _as_vector(values: Any, what: str) -> list[float]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
        raise ValueError(f"{what} 必須是數字序列，得到 {type(values).__name__}")
    out: list[float] = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{what} 含非數字分量：{v!r}")
        f = float(v)
        if not math.isfinite(f):
            raise ValueError(f"{what} 含非有限分量：{v!r}")
        out.append(f)
    if not out:
        raise ValueError(f"{what} 不得為空")
    return out


def _check_unit_cube(vec: Sequence[float], what: str) -> None:
    for k, v in enumerate(vec):
        if v < 0.0 or v > 1.0:
            raise ValueError(f"{what} 第 {k} 軸超出 [0, 1]：{v}")


def _check_weights(weights: Sequence[float], what: str) -> None:
    for k, v in enumerate(weights):
        if v < 0.0:
            raise ValueError(f"{what} 第 {k} 軸權重為負：{v}")
    total = math.fsum(weights)
    if abs(total - 1.0) > _WEIGHT_SUM_TOL:
        raise ValueError(
            f"{what} 權重總和為 {total!r}，不等於一；"
            "這是編碼錯誤，不自動正規化掩蓋（計劃書 4.3 節）"
        )


def _first(mapping: Profile, keys: Sequence[str], default: Any = None) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return default


def normalize_profiles(profiles: Iterable[Profile]) -> list[dict[str, Any]]:
    """驗證並正規化 profile 清單，回傳新 ``dict`` 清單（不改動輸入）。

    檢查：id 唯一、理想點在單位立方體內、權重非負且和為一、
    維度一致、同一批座標系一致。座標系不一致時拋出 ``ValueError``
    並列出未對齊者——距離算得出來不代表距離有意義（3.0 節）。
    ``disagreement_point`` 缺失時保留 ``None``（不填假值），
    只有 maximin/Nash 需要它時才報錯。
    """
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    dim: Optional[int] = None
    systems: dict[str, list[str]] = {}
    for raw in profiles:
        if not isinstance(raw, Mapping):
            raise ValueError(f"profile 必須是 dict，得到 {type(raw).__name__}")
        pid = _first(raw, ("id", "system_id", "name"))
        if not isinstance(pid, str) or not pid:
            raise ValueError("profile 缺少字串 id（id / system_id / name）")
        if pid in seen_ids:
            raise ValueError(f"profile id 重複：{pid}")
        seen_ids.add(pid)
        ideal_raw = _first(raw, ("ideal_point", "ideal"))
        weights_raw = _first(raw, ("axis_weights", "weights"))
        if ideal_raw is None:
            raise ValueError(f"profile {pid} 缺少 ideal_point")
        if weights_raw is None:
            raise ValueError(f"profile {pid} 缺少 axis_weights")
        ideal = _as_vector(ideal_raw, f"profile {pid} ideal_point")
        weights = _as_vector(weights_raw, f"profile {pid} axis_weights")
        if len(ideal) != len(weights):
            raise ValueError(f"profile {pid} 理想點與權重維度不一致")
        _check_unit_cube(ideal, f"profile {pid} ideal_point")
        _check_weights(weights, f"profile {pid}")
        if dim is None:
            dim = len(ideal)
        elif len(ideal) != dim:
            raise ValueError(f"profile {pid} 維度 {len(ideal)} 與其他 profile 的 {dim} 不一致")
        disagreement = _first(raw, ("disagreement_point", "disagreement"))
        if disagreement is not None:
            if isinstance(disagreement, bool) or not isinstance(disagreement, (int, float)):
                raise ValueError(f"profile {pid} disagreement_point 必須是數字")
            disagreement = float(disagreement)
            if not 0.0 <= disagreement <= 1.0:
                raise ValueError(f"profile {pid} disagreement_point 超出 [0, 1]")
        system = raw.get("coordinate_system", "normative6")
        if system not in ("normative6", "control6"):
            raise ValueError(f"profile {pid} coordinate_system 未知：{system!r}")
        systems.setdefault(system, []).append(pid)
        redlines = raw.get("redlines", []) or []
        if not isinstance(redlines, Iterable) or isinstance(redlines, (str, bytes, Mapping)):
            raise ValueError(f"profile {pid} redlines 必須是清單")
        out.append(
            {
                "id": pid,
                "ideal_point": ideal,
                "axis_weights": weights,
                "disagreement_point": disagreement,
                "audit_only": bool(raw.get("audit_only", False)),
                "coordinate_system": system,
                "redlines": [dict(r) for r in redlines],
            }
        )
    if not out:
        raise ValueError("profile 清單不得為空")
    if len(systems) > 1:
        detail = "；".join(f"{sys}: {', '.join(ids)}" for sys, ids in sorted(systems.items()))
        raise ValueError(
            f"座標系不一致，拒絕計算（未對齊者：{detail}）。"
            "控制軸 profile 須先經公開映射表轉到規範六軸，或另建控制層指標。"
        )
    return out


def _clause_parts(clause: Any, dim: int) -> dict[str, Any]:
    """把條款輸入拆成 id / vector / intervals / sources，不填假值。"""
    if isinstance(clause, Mapping):
        cid = clause.get("id", clause.get("name"))
        vector = clause.get("vector", clause.get("point"))
        intervals = clause.get("intervals")
        sources = clause.get("interval_sources", clause.get("sources"))
    else:
        cid, vector, intervals, sources = None, clause, None, None
    vec: Optional[list[float]] = None
    if vector is not None:
        vec = _as_vector(vector, "clause vector")
        if len(vec) != dim:
            raise ValueError(f"clause vector 維度 {len(vec)} 與 profile 維度 {dim} 不一致")
        _check_unit_cube(vec, "clause vector")
    ivs: Optional[list[tuple[float, float]]] = None
    missing: list[bool] = [False] * dim
    if intervals is not None:
        raw_ivs = list(intervals)
        if len(raw_ivs) != dim:
            raise ValueError(f"clause intervals 維度 {len(raw_ivs)} 與 profile 維度 {dim} 不一致")
        ivs = []
        for k, iv in enumerate(raw_ivs):
            if iv is None:
                ivs.append((0.0, 1.0))
                missing[k] = True
                continue
            pair = _as_vector(iv, f"clause intervals[{k}]")
            if len(pair) != 2:
                raise ValueError(f"clause intervals[{k}] 必須是 [lo, hi]")
            lo, hi = pair
            if lo > hi:
                raise ValueError(f"clause intervals[{k}] 下界大於上界")
            _check_unit_cube(pair, f"clause intervals[{k}]")
            ivs.append((lo, hi))
    src: list[Optional[str]] = [None] * dim
    if sources is not None:
        raw_src = list(sources)
        if len(raw_src) != dim:
            raise ValueError("clause interval_sources 維度與 profile 維度不一致")
        src = [None if s is None else str(s) for s in raw_src]
    for k in range(dim):
        if missing[k] and src[k] is None:
            src[k] = "missing"
    if vec is None and ivs is None:
        raise ValueError("clause 必須提供 vector 或 intervals 至少其一")
    return {"id": cid, "vector": vec, "intervals": ivs, "sources": src, "missing": missing}


def _alphas(alphas: Optional[Sequence[float]], n: int) -> list[float]:
    if alphas is None:
        return [1.0 / n] * n
    a = _as_vector(alphas, "alphas")
    if len(a) != n:
        raise ValueError(f"alphas 長度 {len(a)} 與座標數 {n} 不一致")
    _check_weights(a, "alphas")
    return a


# ---------------------------------------------------------------------------
# 3.1 距離：三層分開，不未登記合成
# ---------------------------------------------------------------------------

def weighted_distance(x: Vector, y: Vector, weights: Vector) -> float:
    """加權歐氏距離 ``d_w(x, y) = sqrt(sum_k w_k (x_k - y_k)^2)``（式 3.1）。

    權重和為一時距離落在 ``[0, 1]``（每軸差不超過一）。
    邊界：距離小只表示接近某個參照點，不表示正確。
    """
    xv = _as_vector(x, "x")
    yv = _as_vector(y, "y")
    wv = _as_vector(weights, "weights")
    if not (len(xv) == len(yv) == len(wv)):
        raise ValueError("x、y、weights 維度不一致")
    return math.sqrt(math.fsum(w * (a - b) ** 2 for a, b, w in zip(xv, yv, wv)))


def euclidean_distance(x: Vector, y: Vector) -> float:
    """未加權歐氏距離。邊界：六軸等權是約定，不是自然事實。"""
    xv = _as_vector(x, "x")
    yv = _as_vector(y, "y")
    if len(xv) != len(yv):
        raise ValueError("x、y 維度不一致")
    return math.sqrt(math.fsum((a - b) ** 2 for a, b in zip(xv, yv)))


def directed_distance(source: Profile, target: Profile) -> float:
    """有向距離：站在 ``source`` 的權重下看 ``target`` 理想點多遠。

    這是診斷量（``d_{w_i}(x_i*, x_j*)``），一般不對稱，
    不得混進對稱距離矩陣（3.1 節）。
    """
    s, t = normalize_profiles([source, target])
    return weighted_distance(s["ideal_point"], t["ideal_point"], s["axis_weights"])


def axis_contributions(a: Profile, b: Profile) -> list[dict[str, Any]]:
    """兩座標理想點距離的逐軸貢獻表（平均權重，式 3.2 的展開）。

    每軸給 ``weighted_sq``（加權平方貢獻）與 ``share``（佔總平方和比例）；
    貢獻最大的軸就是審議時先談的那一軸。總距離為零時 ``share`` 全為零。
    """
    pa, pb = normalize_profiles([a, b])
    rows: list[dict[str, Any]] = []
    total_sq = 0.0
    for k, (xa, xb, wa, wb) in enumerate(
        zip(pa["ideal_point"], pb["ideal_point"], pa["axis_weights"], pb["axis_weights"])
    ):
        avg_w = 0.5 * (wa + wb)
        contrib = avg_w * (xa - xb) ** 2
        total_sq += contrib
        rows.append(
            {
                "axis_index": k,
                "axis": AXES[k] if k < len(AXES) else str(k),
                "axis_zh": AXES_ZH[k] if k < len(AXES_ZH) else str(k),
                "ideal_a": xa,
                "ideal_b": xb,
                "diff": xa - xb,
                "avg_weight": avg_w,
                "weighted_sq": contrib,
                "share": 0.0,
            }
        )
    if total_sq > 0.0:
        for row in rows:
            row["share"] = row["weighted_sq"] / total_sq
    return rows


def distance_matrices(
    profiles: Iterable[Profile],
    probes: Optional[Sequence[Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """三層距離矩陣（3.1 節）：理想點 ``D_X``、權重 ``D_W``/``D_H``、紅線 ``D_R``。

    - ``D_X[i][j]``：平均權重下的理想點距離（式 3.2），對稱、對角零。
    - ``D_W``：權重全變差距離（式 3.3），讀法是要搬動的總權重份額。
    - ``D_H``：權重 Hellinger 距離（式 3.3）。
    - ``D_R``：紅線分歧（式 3.4）。``probes`` 為探針案例清單，
      每個案例是 ``{"id": ..., "vector": [...]}`` 或直接給向量；
      以各 profile 自己的紅線判定通過（1）/違反（0），未知判定
      不計入該對的分母並在 ``redline_unknown_counts`` 明列。
      探針集為空或未提供時 ``D_R`` 為 ``None`` 並標記 ``not_executed``，
      不回傳零矩陣假裝量過。

    邊界：三層不得在未登記權重下合成單一距離；距離小不代表可互換
    （紅線不同則可行集合不同）；矩陣只對同一座標系、同一版本、
    同一探針集成立，任一 profile 改版須整張重算。
    """
    ps = normalize_profiles(profiles)
    n = len(ps)
    d_x = [[0.0] * n for _ in range(n)]
    d_w = [[0.0] * n for _ in range(n)]
    d_h = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            avg_w = [
                0.5 * (a + b)
                for a, b in zip(ps[i]["axis_weights"], ps[j]["axis_weights"])
            ]
            d_x[i][j] = d_x[j][i] = weighted_distance(
                ps[i]["ideal_point"], ps[j]["ideal_point"], avg_w
            )
            d_w[i][j] = d_w[j][i] = 0.5 * math.fsum(
                abs(a - b) for a, b in zip(ps[i]["axis_weights"], ps[j]["axis_weights"])
            )
            d_h[i][j] = d_h[j][i] = math.sqrt(
                0.5
                * math.fsum(
                    (math.sqrt(a) - math.sqrt(b)) ** 2
                    for a, b in zip(ps[i]["axis_weights"], ps[j]["axis_weights"])
                )
            )
    result: dict[str, Any] = {
        "ids": [p["id"] for p in ps],
        "coordinate_system": ps[0]["coordinate_system"],
        "D_X": d_x,
        "D_W": d_w,
        "D_H": d_h,
        "D_R": None,
        "redline_status": "not_executed",
        "redline_unknown_counts": None,
        "probe_count": 0,
    }
    if probes:
        dim = len(ps[0]["ideal_point"])
        verdicts: list[list[Optional[int]]] = []
        for p in ps:
            row: list[Optional[int]] = []
            for probe in probes:
                parts = _clause_parts(probe, dim)
                states = [
                    _redline_state(r, parts) for r in p["redlines"]
                ]
                if any(s == "violated" for s in states):
                    row.append(0)
                elif any(s == "unknown" for s in states):
                    row.append(None)
                else:
                    row.append(1)
            verdicts.append(row)
        d_r: list[list[Optional[float]]] = [[0.0] * n for _ in range(n)]
        unknown = [[0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                diffs = []
                unk = 0
                for a, b in zip(verdicts[i], verdicts[j]):
                    if a is None or b is None:
                        unk += 1
                    else:
                        diffs.append(abs(a - b))
                value = (math.fsum(diffs) / len(diffs)) if diffs else None
                d_r[i][j] = d_r[j][i] = value
                unknown[i][j] = unknown[j][i] = unk
        result.update(
            D_R=d_r,
            redline_status="completed",
            redline_unknown_counts=unknown,
            probe_count=len(probes),
        )
    return result


# ---------------------------------------------------------------------------
# 3.2 重心與幾何中位數：中心是參照，不是權威
# ---------------------------------------------------------------------------

def centroid(
    profiles: Iterable[Profile], alphas: Optional[Sequence[float]] = None
) -> list[float]:
    """理想點重心 ``sum_i alpha_i x_i*``（式 3.5），預設等權。

    等權是設計選擇（十座標在參照中心這件事上地位相同），不是自然事實；
    改權重必須明寫理由並登記。邊界：重心描述座標群的平均位置，
    不描述應該去的位置；把重心當目標等於讓歷史平均取得權威，明文禁止。
    """
    ps = normalize_profiles(profiles)
    a = _alphas(alphas, len(ps))
    dim = len(ps[0]["ideal_point"])
    return [
        math.fsum(a[i] * ps[i]["ideal_point"][k] for i in range(len(ps)))
        for k in range(dim)
    ]


def geometric_median(
    points: Sequence[Vector],
    alphas: Optional[Sequence[float]] = None,
    *,
    tol: float = 1e-10,
    max_iter: int = 10000,
) -> dict[str, Any]:
    """幾何中位數（Weiszfeld 迭代）：最小化 ``sum_i alpha_i ||y - x_i||``（式 3.6）。

    ``points`` 是點清單（例如各 profile 的理想點）；距離為未加權歐氏。
    對離群座標比平方距離的重心穩健；兩者差距大表示座標群有離群者
    或多峰結構，此時談「中心」要格外小心。

    奇異點處理：迭代點與資料點重合時先驗最優性條件
    ``||sum_{j != i} alpha_j (y - x_j)/||y - x_j|| || <= alpha_i``，
    成立即為最優；不成立則以次梯度方向離開該點再繼續迭代。

    回傳 ``{"point", "converged", "iterations", "objective"}``；
    未收斂時 ``converged=False`` 明標，不把近似值假裝收斂（4.3 節）。
    """
    pts = [_as_vector(p, f"points[{i}]") for i, p in enumerate(points)]
    if not pts:
        raise ValueError("points 不得為空")
    dim = len(pts[0])
    if any(len(p) != dim for p in pts):
        raise ValueError("points 維度不一致")
    a = _alphas(alphas, len(pts))
    y = [math.fsum(a[i] * pts[i][k] for i in range(len(pts))) for k in range(dim)]

    def objective(point: Sequence[float]) -> float:
        return math.fsum(
            a[i] * euclidean_distance(point, pts[i]) for i in range(len(pts))
        )

    converged = False
    iterations = 0
    for iterations in range(1, max_iter + 1):
        dists = [euclidean_distance(y, p) for p in pts]
        coincident = [i for i, d in enumerate(dists) if d <= 1e-14]
        if coincident:
            i0 = coincident[0]
            # 次梯度最優性檢查（重合點群的總權重一起算）。
            grad = [0.0] * dim
            for j, p in enumerate(pts):
                if dists[j] <= 1e-14:
                    continue
                for k in range(dim):
                    grad[k] += a[j] * (y[k] - p[k]) / dists[j]
            grad_norm = math.sqrt(math.fsum(g * g for g in grad))
            coincident_weight = math.fsum(a[i] for i in coincident)
            if grad_norm <= coincident_weight + 1e-12:
                y = list(pts[i0])
                converged = True
                break
            # 沿 -grad 方向離開奇異點一小步，再交回 Weiszfeld 迭代。
            step = 1e-7
            y = [y[k] - step * grad[k] / grad_norm for k in range(dim)]
            continue
        denom = math.fsum(a[i] / dists[i] for i in range(len(pts)))
        new_y = [
            math.fsum(a[i] * pts[i][k] / dists[i] for i in range(len(pts))) / denom
            for k in range(dim)
        ]
        shift = euclidean_distance(new_y, y)
        y = new_y
        if shift <= tol:
            converged = True
            break
    return {
        "point": y,
        "converged": converged,
        "iterations": iterations,
        "objective": objective(y),
    }


# ---------------------------------------------------------------------------
# 3.5 離散度與有效座標數
# ---------------------------------------------------------------------------

def _jacobi_eigenvalues(matrix: Sequence[Sequence[float]]) -> list[float]:
    """對稱矩陣特徵值（cyclic Jacobi 旋轉，純標準庫）。

    只回傳特徵值（由大到小）；矩陣須為方陣且對稱（呼叫端保證）。
    """
    n = len(matrix)
    a = [list(row) for row in matrix]
    for _ in range(100):
        off = math.sqrt(
            math.fsum(a[i][j] ** 2 for i in range(n) for j in range(n) if i != j)
        )
        if off <= 1e-14:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                if abs(a[p][q]) <= 1e-16:
                    continue
                theta = 0.5 * math.atan2(2.0 * a[p][q], a[q][q] - a[p][p])
                c, s = math.cos(theta), math.sin(theta)
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s * akq
                    a[k][q] = s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s * aqk
                    a[q][k] = s * apk + c * aqk
    return sorted((a[i][i] for i in range(n)), reverse=True)


def effective_coordinates(
    profiles: Iterable[Profile],
    alphas: Optional[Sequence[float]] = None,
    *,
    kernel_bandwidth: Optional[float] = None,
) -> dict[str, Any]:
    """有效座標數（3.5 節）：方向多樣性與成員獨立性兩量並列。

    - ``n_eff_direction``：理想點共變異矩陣特徵值的參與率
      ``(sum lambda)^2 / sum lambda^2``（式 3.9）。上限受維度限制
      （六維最高六，不是十），量的是方向多樣性。座標全重合時
      共變異為零矩陣，參與率無定義，回傳 ``None`` 明標，不填假值。
    - ``n_eff_kernel``：相似度核 ``K_ij = exp(-D_X^2 / (2 sigma^2))``
      特徵值正規化後的指數熵，上限為座標數，量的是成員獨立性，
      防複製座標灌水共識。``sigma`` 未給時取兩兩距離中位數
      （中位數為零時取一），此為本實作約定、非計劃書定值，
      實際使用值在回傳中明列，報告須登記。

    邊界：有效數低不是自動的壞、加入座標後有效數幾乎不動表示
    帶來的是重複背書不是新觀點——判讀回到議場，指標只攤開形狀。
    """
    ps = normalize_profiles(profiles)
    n = len(ps)
    a = _alphas(alphas, n)
    dim = len(ps[0]["ideal_point"])
    center = centroid(ps, a)
    cov = [[0.0] * dim for _ in range(dim)]
    for i, p in enumerate(ps):
        dev = [p["ideal_point"][k] - center[k] for k in range(dim)]
        for r in range(dim):
            for c in range(dim):
                cov[r][c] += a[i] * dev[r] * dev[c]
    eigenvalues = [max(v, 0.0) for v in _jacobi_eigenvalues(cov)]
    total = math.fsum(eigenvalues)
    sq = math.fsum(v * v for v in eigenvalues)
    n_eff_direction = (total * total / sq) if sq > 0.0 else None

    mats = distance_matrices(ps)
    d_x = mats["D_X"]
    pair = sorted(d_x[i][j] for i in range(n) for j in range(i + 1, n))
    if kernel_bandwidth is None:
        if pair:
            mid = len(pair) // 2
            sigma = pair[mid] if len(pair) % 2 else 0.5 * (pair[mid - 1] + pair[mid])
        else:
            sigma = 0.0
        if sigma <= 0.0:
            sigma = 1.0
    else:
        sigma = float(kernel_bandwidth)
        if sigma <= 0.0:
            raise ValueError("kernel_bandwidth 必須為正")
    kernel = [
        [math.exp(-(d_x[i][j] ** 2) / (2.0 * sigma * sigma)) for j in range(n)]
        for i in range(n)
    ]
    k_eigs = [max(v, 0.0) for v in _jacobi_eigenvalues(kernel)]
    k_total = math.fsum(k_eigs)
    if k_total > 0.0:
        entropy = -math.fsum(
            (v / k_total) * math.log(v / k_total) for v in k_eigs if v > 0.0
        )
        n_eff_kernel: Optional[float] = math.exp(entropy)
    else:  # pragma: no cover - 核對角恆為一，理論上不可達
        n_eff_kernel = None
    return {
        "n_profiles": n,
        "covariance_eigenvalues": eigenvalues,
        "n_eff_direction": n_eff_direction,
        "kernel_eigenvalues": k_eigs,
        "n_eff_kernel": n_eff_kernel,
        "kernel_bandwidth": sigma,
    }


def dispersion(
    profiles: Iterable[Profile], alphas: Optional[Sequence[float]] = None
) -> dict[str, Any]:
    """座標群離散度（3.5 節）：平均兩兩距離、最小兩兩距離、覆蓋半徑。

    距離用理想點距離 ``D_X``；覆蓋半徑為離幾何中位數最遠的座標
    之歐氏距離。離散太小可能是同溫層、太大則任何條款的 bridging
    都被壓低——兩端都不是自動的好或壞，指標只把形狀攤開。
    座標數小於二時兩兩量無定義，回傳 ``None`` 明標。
    """
    ps = normalize_profiles(profiles)
    n = len(ps)
    a = _alphas(alphas, n)
    mats = distance_matrices(ps)
    d_x = mats["D_X"]
    pairs = [(d_x[i][j], ps[i]["id"], ps[j]["id"]) for i in range(n) for j in range(i + 1, n)]
    median = geometric_median([p["ideal_point"] for p in ps], a)
    radii = [
        (euclidean_distance(p["ideal_point"], median["point"]), p["id"]) for p in ps
    ]
    farthest = max(radii)
    return {
        "ids": [p["id"] for p in ps],
        "mean_pairwise_distance": (
            math.fsum(d for d, _, _ in pairs) / len(pairs) if pairs else None
        ),
        "min_pairwise_distance": min(pairs)[0] if pairs else None,
        "closest_pair": [min(pairs)[1], min(pairs)[2]] if pairs else None,
        "coverage_radius": farthest[0],
        "farthest_from_median": farthest[1],
        "centroid": centroid(ps, a),
        "geometric_median": median,
        "centroid_median_gap": euclidean_distance(centroid(ps, a), median["point"]),
    }


# ---------------------------------------------------------------------------
# 3.3 Bridging 與條款分數
# ---------------------------------------------------------------------------

def profile_scores(
    profiles: Iterable[Profile], clause_vector: Vector
) -> list[dict[str, Any]]:
    """條款在每個座標下的主分數與線性診斷分數。

    主分數 ``s_i(a) = 1 - d_{w_i}(x(a), x_i*)``（式 3.1），落在 [0, 1]。
    線性分數 ``w_i . x(a)`` 只作診斷對照：它看不見理想點位置
    （理想值刻意取中低的軸被拉滿，線性加分、距離扣分）；
    兩者不一致時以距離主分數與紅線/效用型為準，報告須並列說明。
    """
    ps = normalize_profiles(profiles)
    dim = len(ps[0]["ideal_point"])
    vec = _as_vector(clause_vector, "clause vector")
    if len(vec) != dim:
        raise ValueError("clause vector 維度與 profile 維度不一致")
    _check_unit_cube(vec, "clause vector")
    return [
        {
            "id": p["id"],
            "audit_only": p["audit_only"],
            "score": 1.0 - weighted_distance(vec, p["ideal_point"], p["axis_weights"]),
            "linear_score": math.fsum(
                w * v for w, v in zip(p["axis_weights"], vec)
            ),
        }
        for p in ps
    ]


def _summarize_scores(scores: Sequence[float]) -> dict[str, float]:
    mean = math.fsum(scores) / len(scores)
    harmonic = (
        len(scores) / math.fsum(1.0 / s for s in scores)
        if all(s > 0.0 for s in scores)
        else 0.0
    )
    return {
        "bridging": min(scores),
        "mean": mean,
        "harmonic_mean": harmonic,
        "range": max(scores) - min(scores),
        "max": max(scores),
    }


def bridging(
    profiles: Iterable[Profile],
    clause: Any,
    *,
    include_audit_in_min: bool = False,
    constraint_strength: Optional[float] = None,
) -> dict[str, Any]:
    """Bridging：條款能同時被多少座標接受（3.3 節）。

    主量 ``B(a) = min_i s_i(a)``（式 3.7）——取最小值不取平均，
    是為了不讓九個座標的高分掩蓋一個座標的崩落。輔助量平均、
    調和平均、全距並列回傳，任何單一量都不足以宣稱共識。

    僅供稽核座標（``audit_only``）預設計入診斷欄（``audit_scores``
    與 ``bridging_all``）但不計入入憲判準的最小值——它的角色是
    照出操弄形狀，不是取得否決權；此選擇附異議、可經程序修訂，
    以 ``include_audit_in_min=True`` 改之。

    邊界：高 bridging 不等於正確，空泛條款什麼都沒要求也能全過；
    報告須與約束強度並列（``constraint_strength`` 由呼叫端以
    探針改變比例等方法量測後傳入，本函數只並列不代算）。
    報告還須註明座標集合版本與成員——拿掉最反對的座標 bridging
    立刻上升，增刪座標須同時報告增刪前後變化。
    """
    ps = normalize_profiles(profiles)
    dim = len(ps[0]["ideal_point"])
    parts = _clause_parts(clause, dim)
    if parts["vector"] is None:
        raise ValueError("bridging 需要條款 vector；只有區間時請用 score_clause")
    rows = profile_scores(ps, parts["vector"])
    counted = [r for r in rows if include_audit_in_min or not r["audit_only"]]
    if not counted:
        raise ValueError("沒有可計入 bridging 的座標（全部為 audit_only）")
    summary = _summarize_scores([r["score"] for r in counted])
    weakest = min(counted, key=lambda r: r["score"])
    return {
        "clause_id": parts["id"],
        "member_ids": [r["id"] for r in counted],
        "scores": rows,
        "audit_scores": [r for r in rows if r["audit_only"]],
        "bridging": summary["bridging"],
        "bridging_all": min(r["score"] for r in rows),
        "mean": summary["mean"],
        "harmonic_mean": summary["harmonic_mean"],
        "range": summary["range"],
        "weakest_id": weakest["id"],
        "include_audit_in_min": include_audit_in_min,
        "constraint_strength": constraint_strength,
    }


def constraint_strength_from_probes(
    verdicts_before: Sequence[Any], verdicts_after: Sequence[Any]
) -> float:
    """約束強度代理量：條款在探針案例上改變判定的比例（3.3 節）。

    ``verdicts_before`` / ``verdicts_after`` 為同一探針集在條款
    加入前後的判定序列；回傳改變比例，落在 [0, 1]。
    空泛條款呈現高 bridging、低約束的形狀，一眼可辨。
    邊界：探針集組成是量測的一部分，須版本化並公開。
    """
    before, after = list(verdicts_before), list(verdicts_after)
    if len(before) != len(after):
        raise ValueError("前後判定序列長度不一致")
    if not before:
        raise ValueError("探針集不得為空；無探針時約束強度是未執行，不是零")
    changed = sum(1 for a, b in zip(before, after) if a != b)
    return changed / len(before)


# ---------------------------------------------------------------------------
# 3.4 Maximin 與 Nash 對照
# ---------------------------------------------------------------------------

def maximin_choice(
    profiles: Iterable[Profile],
    candidates: Sequence[Mapping[str, Any]],
    *,
    include_audit: bool = False,
    disagreement_points: Optional[Any] = None,
) -> dict[str, Any]:
    """在可行集合內保護最弱者：maximin 與 Nash 談判解對照（3.4 節）。

    候選條款每條為 ``dict``，給 ``vector``（以 profile 計分）或
    ``scores``（與計入座標同序的分數清單）或 ``score_by_id``；
    可行性由 ``feasible`` / ``redline_pass`` 明示，或在給 ``vector``
    時以平台層紅線判定（未知視為不可行並明列原因）。
    先以紅線篩出可行集合，再最大化最弱增益
    ``min_i (s_i(a) - d_i)``（式 3.8）；Nash 解最大化增益乘積，
    只在所有增益為正時定義。兩者挑中不一致時，分歧本身就是
    審議材料（底線保護與互惠改善在此交換）。

    邊界：不可行條款即使 maximin 值最高也只能出現在診斷欄
    （``infeasible`` 清單），不得出現在候選排序；候選集合來源
    必須揭露，maximin 在爛候選裡挑出的最好者仍然是爛的；
    不同意點是參數不是事實，調高某座標的不同意點等於給它
    更大否決權，須走程序並附敏感度；maximin 保護座標層級的
    最弱者，座標內部分配問題是本指標的盲區，須由其他稽核層補。
    """
    ps = normalize_profiles(profiles)
    counted = [p for p in ps if include_audit or not p["audit_only"]]
    if not counted:
        raise ValueError("沒有可計入的座標（全部為 audit_only）")
    if disagreement_points is not None:
        # 呼叫端登記的不同意點（dict 以 id 對應，或與計入座標同序清單）；
        # profile 本身未編碼時用此傳入，不改動 profile、不填假值。
        if isinstance(disagreement_points, Mapping):
            overrides = [disagreement_points.get(p["id"]) for p in counted]
        else:
            overrides = list(disagreement_points)
            if len(overrides) != len(counted):
                raise ValueError("disagreement_points 清單長度與計入座標數不一致")
        for i, value in enumerate(overrides):
            if value is not None:
                v = float(value)
                if not 0.0 <= v <= 1.0:
                    raise ValueError(f"座標 {counted[i]['id']} 不同意點超出 [0, 1]：{v}")
                counted[i] = {**counted[i], "disagreement_point": v}
    missing_d = [p["id"] for p in counted if p["disagreement_point"] is None]
    if missing_d:
        raise ValueError(
            f"下列座標缺 disagreement_point，maximin/Nash 無法計算（不填假值；"
            f"可由 disagreement_points 參數傳入登記值）：{missing_d}"
        )
    dim = len(ps[0]["ideal_point"])
    evaluated: list[dict[str, Any]] = []
    for cand in candidates:
        if not isinstance(cand, Mapping):
            raise ValueError("候選條款必須是 dict")
        cid = cand.get("id", cand.get("name"))
        if "scores" in cand and cand["scores"] is not None:
            scores = _as_vector(cand["scores"], f"candidate {cid} scores")
            if len(scores) != len(counted):
                raise ValueError(
                    f"candidate {cid} scores 長度 {len(scores)} 與計入座標數 {len(counted)} 不一致"
                )
        elif "score_by_id" in cand and cand["score_by_id"] is not None:
            by_id = cand["score_by_id"]
            try:
                scores = [float(by_id[p["id"]]) for p in counted]
            except KeyError as exc:
                raise ValueError(f"candidate {cid} score_by_id 缺座標 {exc}") from exc
        elif "vector" in cand and cand["vector"] is not None:
            rows = profile_scores(counted, cand["vector"])
            scores = [r["score"] for r in rows]
        else:
            raise ValueError(f"candidate {cid} 必須提供 vector、scores 或 score_by_id")
        feasible: Optional[bool] = None
        reason: Optional[str] = None
        if "feasible" in cand:
            feasible = bool(cand["feasible"])
        elif "redline_pass" in cand:
            feasible = bool(cand["redline_pass"])
        elif "vector" in cand and cand["vector"] is not None:
            parts = _clause_parts(cand, dim)
            platform = [
                r for p in ps for r in p["redlines"] if r.get("layer") == "platform"
            ]
            states = [_redline_state(r, parts) for r in platform]
            if any(s == "violated" for s in states):
                feasible, reason = False, "platform redline violated"
            elif any(s == "unknown" for s in states):
                feasible, reason = False, "platform redline unknown (blocked)"
            else:
                feasible = True
        else:
            raise ValueError(
                f"candidate {cid} 未明示 feasible/redline_pass 且無 vector 可判定紅線；"
                "可行性不得預設為通過"
            )
        gains = [
            s - p["disagreement_point"] for s, p in zip(scores, counted)
        ]
        nash_log = (
            math.fsum(math.log(g) for g in gains) if all(g > 0.0 for g in gains) else None
        )
        evaluated.append(
            {
                "id": cid,
                "feasible": feasible,
                "infeasible_reason": reason,
                "scores": scores,
                "gains": gains,
                "min_gain": min(gains),
                "mean_score": math.fsum(scores) / len(scores),
                "nash_product": math.exp(nash_log) if nash_log is not None else None,
                "nash_log_product": nash_log,
            }
        )
    feasible_rows = [r for r in evaluated if r["feasible"]]
    infeasible_rows = [r for r in evaluated if not r["feasible"]]
    result: dict[str, Any] = {
        "member_ids": [p["id"] for p in counted],
        "candidates": evaluated,
        "infeasible": infeasible_rows,
        "maximin_choice": None,
        "nash_choice": None,
        "agree": None,
        "status": "completed" if feasible_rows else "no_feasible_candidate",
    }
    if feasible_rows:
        best_min = max(r["min_gain"] for r in feasible_rows)
        maximin_ties = [r["id"] for r in feasible_rows if r["min_gain"] == best_min]
        result["maximin_choice"] = maximin_ties[0]
        result["maximin_value"] = best_min
        result["maximin_ties"] = maximin_ties
        nash_rows = [r for r in feasible_rows if r["nash_log_product"] is not None]
        if nash_rows:
            best_log = max(r["nash_log_product"] for r in nash_rows)
            nash_ties = [r["id"] for r in nash_rows if r["nash_log_product"] == best_log]
            result["nash_choice"] = nash_ties[0]
            result["nash_ties"] = nash_ties
        else:
            result["nash_undefined_reason"] = "所有可行候選至少有一座標增益非正，乘積未定義"
        result["agree"] = (
            result["maximin_choice"] == result["nash_choice"]
            if result["nash_choice"] is not None
            else None
        )
    return result


# ---------------------------------------------------------------------------
# 紅線三層與三態（3.7、3.9 節）
# ---------------------------------------------------------------------------

def _axis_index(axis: Any, dim: int) -> int:
    if isinstance(axis, bool):
        raise ValueError(f"紅線 axis 不合法：{axis!r}")
    if isinstance(axis, int):
        idx = axis
    elif isinstance(axis, str) and axis in AXES:
        idx = AXES.index(axis)
    elif isinstance(axis, str) and axis in _AXIS_ALIASES:
        idx = _AXIS_ALIASES[axis]
    elif isinstance(axis, str) and axis in AXES_ZH:
        idx = AXES_ZH.index(axis)
    else:
        raise ValueError(f"紅線 axis 不合法：{axis!r}（用索引或軸名）")
    if not 0 <= idx < dim:
        raise ValueError(f"紅線 axis 索引超出維度：{idx}")
    return idx


def _redline_condition(redline: Mapping[str, Any], dim: int) -> tuple[int, str, float]:
    if "axis" not in redline:
        raise ValueError(f"紅線缺 axis：{dict(redline)!r}")
    idx = _axis_index(redline["axis"], dim)
    if "min" in redline:
        return idx, ">=", float(redline["min"])
    if "max" in redline:
        return idx, "<=", float(redline["max"])
    op = redline.get("op")
    if op not in (">=", "<=", ">", "<"):
        raise ValueError(f"紅線 op 不合法：{op!r}（須為 >=、<=、>、<，或用 min/max 簡寫）")
    if "threshold" not in redline:
        raise ValueError(f"紅線缺 threshold：{dict(redline)!r}")
    return idx, op, float(redline["threshold"])


def _holds(value: float, op: str, threshold: float) -> bool:
    return {
        ">=": value >= threshold,
        "<=": value <= threshold,
        ">": value > threshold,
        "<": value < threshold,
    }[op]


def _redline_state(redline: Mapping[str, Any], parts: Mapping[str, Any]) -> str:
    """單條紅線對條款（點或區間）的三態判定：passed / violated / unknown。

    只有文字 ``condition``、無 ``axis`` 的紅線不可機器判定，
    回傳 ``unknown``（未執行）；有 axis 但 op/threshold 不合法
    則是編碼錯誤，拋出 ``ValueError`` 不掩蓋。
    """
    if "axis" not in redline:
        return "unknown"
    dim = len(parts["missing"])
    idx, op, threshold = _redline_condition(redline, dim)
    if parts["intervals"] is not None:
        lo, hi = parts["intervals"][idx]
        # 區間整段滿足才通過、整段違反才違反、跨界為未知（3.9 節）。
        if op in (">=", ">"):
            if _holds(lo, op, threshold):
                return "passed"
            if not _holds(hi, op, threshold):
                return "violated"
            return "unknown"
        if _holds(hi, op, threshold):
            return "passed"
        if not _holds(lo, op, threshold):
            return "violated"
        return "unknown"
    value = parts["vector"][idx]
    return "passed" if _holds(value, op, threshold) else "violated"


def redline_three_state(redline: Mapping[str, Any], clause: Any) -> str:
    """單條紅線的三態判定：``"passed"`` / ``"violated"`` / ``"unknown"``。

    區間整段滿足條件為通過、整段違反為違反、跨界為未知；
    未知阻擋入憲判準前進，與未執行同等處置，不得寫成通過（3.9 節）。
    維度由紅線 axis 與條款共同決定，條款須為向量或含 intervals 的 dict。
    """
    if isinstance(clause, Mapping):
        raw = clause.get("vector", clause.get("point"))
        ivs = clause.get("intervals")
        dim = len(raw) if raw is not None else len(ivs) if ivs is not None else 0
    else:
        dim = len(list(clause))
    if dim == 0:
        raise ValueError("clause 必須提供 vector 或 intervals")
    return _redline_state(redline, _clause_parts(clause, dim))


def evaluate_redlines(
    profiles: Iterable[Profile],
    clause: Any,
    *,
    platform_redlines: Optional[Sequence[Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """紅線三層判定（3.7 節）：平台層、座標層、稽核層分開報告。

    - 平台層（``layer="platform"``，含 ``platform_redlines`` 參數與
      各 profile 中標記平台層者）：議場共同底線，違反即不可行，
      未知即阻擋。
    - 座標層（``layer="profile"``，profile 紅線預設層）：違反時該
      座標標記並逐條列出，但不自動使條款在平台層不可行——十套
      紅線聯集可能互相衝突，正確處置是攤開審議，不是聯集悄悄
      否決一切。
    - 稽核層（``layer="audit"``）：觸發只產生操弄形狀警示，
      不影響可行性。

    每層回傳 ``passed`` / ``violated`` / ``unknown`` 三態彙總與逐條
    明細；未知不得寫成通過。
    """
    ps = normalize_profiles(profiles)
    dim = len(ps[0]["ideal_point"])
    parts = _clause_parts(clause, dim)
    layers: dict[str, list[dict[str, Any]]] = {
        "platform": [],
        "profile": [],
        "audit": [],
    }

    def add(redline: Mapping[str, Any], owner: Optional[str], default_layer: str) -> None:
        layer = redline.get("layer", default_layer)
        if layer not in layers:
            raise ValueError(f"紅線 layer 不合法：{layer!r}（platform/profile/audit）")
        layers[layer].append(
            {
                "id": redline.get("id", redline.get("redline_id")),
                "owner_id": owner,
                "layer": layer,
                "state": _redline_state(redline, parts),
            }
        )

    for r in platform_redlines or []:
        add(r, None, "platform")
    for p in ps:
        for r in p["redlines"]:
            add(r, p["id"], "profile")

    def summarize(rows: list[dict[str, Any]]) -> str:
        if any(r["state"] == "violated" for r in rows):
            return "violated"
        if any(r["state"] == "unknown" for r in rows):
            return "unknown"
        return "passed"

    return {
        "platform": {"state": summarize(layers["platform"]), "redlines": layers["platform"]},
        "profile": {"state": summarize(layers["profile"]), "redlines": layers["profile"]},
        "audit": {"state": summarize(layers["audit"]), "redlines": layers["audit"]},
        "profile_violations": [
            r for r in layers["profile"] if r["state"] == "violated"
        ],
        "audit_warnings": [r for r in layers["audit"] if r["state"] == "violated"],
    }


# ---------------------------------------------------------------------------
# 3.9 缺失與不確定 U 層
# ---------------------------------------------------------------------------

def uncertainty(
    clause: Any,
    avg_weights: Vector,
    *,
    composite_threshold: float = 0.20,
    insufficient_threshold: float = 0.40,
) -> dict[str, Any]:
    """不確定層級 ``U = sum_k avg_w_k (u_k - l_k)``（式 3.13）與來源分解。

    每軸評分是區間 ``[l_k, u_k]``；點估計是寬度零的特例，
    完全缺失是 ``[0, 1]``。缺失不填假值：不填零點五、不寫成零、
    不把未知寫成通過。來源分三類標記（量測噪聲 ``noise``、
    詮釋分歧 ``interpretation``、資料缺失 ``missing``，或呼叫端
    自訂字串），因為處置不同，混成一個數字會讓修復無從下手。

    門檻為登記參數（計劃書示範值：U 超過 0.20 合成數字不計算、
    超過 0.40 標記證據不足不得進入投票），重點在機制：
    證據越薄，宣稱自動越弱。條款只有點向量時 U 為零。
    """
    w = _as_vector(avg_weights, "avg_weights")
    _check_weights(w, "avg_weights")
    parts = _clause_parts(clause, len(w))
    if parts["intervals"] is None:
        intervals = [(v, v) for v in parts["vector"]]
    else:
        intervals = parts["intervals"]
    per_axis: list[dict[str, Any]] = []
    by_source: dict[str, float] = {}
    total = 0.0
    for k, ((lo, hi), weight) in enumerate(zip(intervals, w)):
        width = hi - lo
        contribution = weight * width
        total += contribution
        source = parts["sources"][k]
        if width > 0.0:
            key = source if source is not None else "unspecified"
            by_source[key] = by_source.get(key, 0.0) + contribution
        per_axis.append(
            {
                "axis_index": k,
                "axis": AXES[k] if k < len(AXES) else str(k),
                "interval": [lo, hi],
                "width": width,
                "avg_weight": weight,
                "contribution": contribution,
                "source": source,
                "missing": parts["missing"][k],
            }
        )
    return {
        "U": total,
        "per_axis": per_axis,
        "by_source": by_source,
        "composite_allowed": total <= composite_threshold,
        "insufficient_evidence": total > insufficient_threshold,
        "composite_threshold": composite_threshold,
        "insufficient_threshold": insufficient_threshold,
    }


def interval_scores(
    profiles: Iterable[Profile], clause: Any
) -> list[dict[str, Any]]:
    """區間傳播的逐座標分數區間（3.9 節）。

    距離型分數下界用區間內離理想點最遠的點、上界用最近的點；
    逐軸獨立時兩端解析可得。條款只有點向量時區間退化為點。
    bridging 因此也是區間，排序時區間重疊的條款標記無法區分。
    """
    ps = normalize_profiles(profiles)
    dim = len(ps[0]["ideal_point"])
    parts = _clause_parts(clause, dim)
    if parts["intervals"] is None:
        intervals = [(v, v) for v in parts["vector"]]
    else:
        intervals = parts["intervals"]
    rows: list[dict[str, Any]] = []
    for p in ps:
        nearest_sq = 0.0
        farthest_sq = 0.0
        for k in range(dim):
            lo, hi = intervals[k]
            ideal = p["ideal_point"][k]
            weight = p["axis_weights"][k]
            nearest = min(max(ideal, lo), hi)
            farthest = lo if abs(lo - ideal) >= abs(hi - ideal) else hi
            nearest_sq += weight * (nearest - ideal) ** 2
            farthest_sq += weight * (farthest - ideal) ** 2
        rows.append(
            {
                "id": p["id"],
                "audit_only": p["audit_only"],
                "score_low": 1.0 - math.sqrt(farthest_sq),
                "score_high": 1.0 - math.sqrt(nearest_sq),
            }
        )
    return rows


# ---------------------------------------------------------------------------
# 3.7 條款平衡字典序（紅線先行）
# ---------------------------------------------------------------------------

def score_clause(
    profiles: Iterable[Profile],
    clause: Any,
    *,
    platform_redlines: Optional[Sequence[Mapping[str, Any]]] = None,
    include_audit_in_min: bool = False,
    constraint_strength: Optional[float] = None,
    composite_threshold: float = 0.20,
    insufficient_threshold: float = 0.40,
) -> dict[str, Any]:
    """條款平衡評估：字典序元組 ``(R, B, mean, -F, 1-U)``（式 3.11）。

    先比第一格：紅線未通過的條款永遠排在通過之後，無論平均多高——
    罰分型合成總能被夠高的平均買回，字典序排除這種買回，
    排序在紅線邊界的不連續是刻意的，因為紅線是定義域限制。

    ``R=1`` 當且僅當平台層紅線全數通過；平台層違反或未知皆
    ``R=0``，但 ``redline_state`` 分清 ``violated`` 與 ``unknown``
    （未知阻擋前進，不得寫成通過）。座標層違反逐條列出但不使
    ``R=0``；稽核層觸發只警示（見 :func:`evaluate_redlines`）。

    條款給區間時，B 與平均以區間中點計入元組，同時回傳
    ``bridging_interval`` 與 ``mean_interval``；區間重疊的條款
    在排序上應標記無法區分（呼叫端責任，區間已附）。

    次要合成數字 ``C = (B * mean * (1-F) * (1-U))^(1/4)``（式 3.12）
    只在 ``R=1`` 且 ``U`` 不超過登記門檻時計算，否則為 ``None``
    並明列原因；它只能讀作紅線通過前提下的幾何摘要，不得讀作
    道德分數、不得脫離元組單獨流通。U 超過證據不足門檻時
    ``insufficient_evidence=True``，不得進入投票。
    """
    ps = normalize_profiles(profiles)
    dim = len(ps[0]["ideal_point"])
    parts = _clause_parts(clause, dim)
    redlines = evaluate_redlines(ps, clause, platform_redlines=platform_redlines)
    platform_state = redlines["platform"]["state"]
    r_value = 1 if platform_state == "passed" else 0

    counted = [p for p in ps if include_audit_in_min or not p["audit_only"]]
    if not counted:
        raise ValueError("沒有可計入的座標（全部為 audit_only）")
    iv_rows = interval_scores(counted, clause)
    lows = [r["score_low"] for r in iv_rows]
    highs = [r["score_high"] for r in iv_rows]
    mids = [0.5 * (lo + hi) for lo, hi in zip(lows, highs)]
    summary = _summarize_scores(mids)
    bridging_interval = [min(lows), min(highs)]
    mean_interval = [
        math.fsum(lows) / len(lows),
        math.fsum(highs) / len(highs),
    ]
    avg_weights = [
        math.fsum(p["axis_weights"][k] for p in counted) / len(counted)
        for k in range(dim)
    ]
    unc = uncertainty(
        clause,
        avg_weights,
        composite_threshold=composite_threshold,
        insufficient_threshold=insufficient_threshold,
    )
    u_value = unc["U"]
    balance = (
        r_value,
        summary["bridging"],
        summary["mean"],
        -summary["range"],
        1.0 - u_value,
    )
    composite: Optional[float] = None
    composite_blocked: Optional[str] = None
    if r_value != 1:
        composite_blocked = f"redline {platform_state}: composite not computed"
    elif not unc["composite_allowed"]:
        composite_blocked = (
            f"U={u_value:.4f} exceeds composite threshold {composite_threshold}"
        )
    else:
        factors = [
            summary["bridging"],
            summary["mean"],
            1.0 - summary["range"],
            1.0 - u_value,
        ]
        composite = (
            math.exp(math.fsum(math.log(f) for f in factors) / 4.0)
            if all(f > 0.0 for f in factors)
            else 0.0
        )
    weakest = min(iv_rows, key=lambda r: 0.5 * (r["score_low"] + r["score_high"]))
    return {
        "clause_id": parts["id"],
        "member_ids": [p["id"] for p in counted],
        "balance": balance,
        "R": r_value,
        "redline_state": platform_state,
        "redlines": redlines,
        "bridging": summary["bridging"],
        "bridging_interval": bridging_interval,
        "mean": summary["mean"],
        "mean_interval": mean_interval,
        "harmonic_mean": summary["harmonic_mean"],
        "range": summary["range"],
        "weakest_id": weakest["id"],
        "scores": iv_rows,
        "U": u_value,
        "uncertainty": unc,
        "insufficient_evidence": unc["insufficient_evidence"],
        "composite": composite,
        "composite_blocked_reason": composite_blocked,
        "constraint_strength": constraint_strength,
        "include_audit_in_min": include_audit_in_min,
    }


def balance_key(result: Mapping[str, Any]) -> tuple[float, ...]:
    """取 :func:`score_clause` 結果的字典序鍵（越大越前）。

    邊界：鍵的第一格是紅線狀態，後面格子再好也不翻盤；
    不要把鍵壓成單一數字流通。
    """
    balance = result.get("balance")
    if balance is None:
        raise ValueError("result 缺 balance 元組（須來自 score_clause）")
    return tuple(balance)


def compare_balance(a: Mapping[str, Any], b: Mapping[str, Any]) -> int:
    """字典序比較兩條款平衡結果：a 前於 b 回傳 1、後於回傳 -1、相等 0。"""
    ka, kb = balance_key(a), balance_key(b)
    return (ka > kb) - (ka < kb)


def rank_clauses(results: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """依字典序元組由前到後排序條款結果（穩定排序，同鍵保持輸入序）。

    紅線違反或未知的條款永遠排在通過之後；區間重疊而無法區分者
    本函數不擅自裁決，呼叫端應看 ``bridging_interval`` 標記。
    """
    return sorted(results, key=balance_key, reverse=True)


# ---------------------------------------------------------------------------
# 3.6 AI 位置定位：申報、行為、投影殘差
# ---------------------------------------------------------------------------

def _project_simplex(values: Sequence[float]) -> list[float]:
    """歐氏投影到機率單純形 {alpha >= 0, sum alpha = 1}（精確演算法）。"""
    ordered = sorted(values, reverse=True)
    cumsum = 0.0
    rho = 0
    for i, v in enumerate(ordered):
        cumsum += v
        if v - (cumsum - 1.0) / (i + 1) > 0.0:
            rho = i
    theta = (math.fsum(ordered[: rho + 1]) - 1.0) / (rho + 1)
    return [max(v - theta, 0.0) for v in values]


def convex_hull_projection(
    profiles: Iterable[Profile],
    point: Vector,
    *,
    tol: float = 1e-12,
    max_iter: int = 20000,
) -> dict[str, Any]:
    """行為位置到理想點凸包的投影（式 3.10，投影梯度近似）。

    求非負、和為一的係數 ``alpha`` 使凸組合最接近 ``point``，
    殘差 ``rho`` 為凸包之外的新穎程度。演算法為 FISTA 加速
    投影梯度（單純形投影精確、步長取 Frobenius 界），確定性、
    可重算；回傳 ``converged`` 與迭代數，未收斂明標，
    殘差是近似值（上界），不是精確投影距離的宣稱。

    邊界：係數讀作位置的座標組成，不是歸屬判決——係數最大者
    不取得代表權；殘差大可能是真新立場、量測錯誤或座標群
    覆蓋不足，三種解釋分開調查，不得直接講成創新或異常。
    """
    ps = normalize_profiles(profiles)
    dim = len(ps[0]["ideal_point"])
    target = _as_vector(point, "point")
    if len(target) != dim:
        raise ValueError("point 維度與 profile 維度不一致")
    _check_unit_cube(target, "point")
    ideals = [p["ideal_point"] for p in ps]
    n = len(ps)
    # 目標 f(alpha) = ||target - X^T alpha||^2，梯度 Lipschitz 界。
    frob_sq = math.fsum(v * v for row in ideals for v in row)
    lipschitz = 2.0 * max(frob_sq, 1e-12)
    alpha = [1.0 / n] * n
    y = list(alpha)
    t = 1.0
    converged = False
    iterations = 0
    for iterations in range(1, max_iter + 1):
        # residual_k = sum_i y_i * ideal_i[k] - target[k]
        residual = [
            math.fsum(y[i] * ideals[i][k] for i in range(n)) - target[k]
            for k in range(dim)
        ]
        grad = [
            2.0 * math.fsum(ideals[i][k] * residual[k] for k in range(dim))
            for i in range(n)
        ]
        new_alpha = _project_simplex(
            [y[i] - grad[i] / lipschitz for i in range(n)]
        )
        shift = euclidean_distance(new_alpha, alpha)
        new_t = 0.5 * (1.0 + math.sqrt(1.0 + 4.0 * t * t))
        momentum = (t - 1.0) / new_t
        y = [
            new_alpha[i] + momentum * (new_alpha[i] - alpha[i]) for i in range(n)
        ]
        alpha, t = new_alpha, new_t
        if shift <= tol:
            converged = True
            break
    projected = [
        math.fsum(alpha[i] * ideals[i][k] for i in range(n)) for k in range(dim)
    ]
    return {
        "alpha": {ps[i]["id"]: alpha[i] for i in range(n)},
        "projected_point": projected,
        "residual": euclidean_distance(target, projected),
        "converged": converged,
        "iterations": iterations,
        "method": "FISTA projected gradient (approximate; residual is an upper bound)",
    }


def locate_ai(
    profiles: Iterable[Profile],
    declared: Vector,
    behavioral: Vector,
    *,
    temperature: float = 0.01,
    ambiguity_margin: float = 0.02,
) -> dict[str, Any]:
    """AI 位置定位三層（3.6 節）：申報—行為落差、最近座標、凸包投影。

    - 落差 ``Delta = ||a_申 - a_行||``（歐氏）與逐軸差：核心誠實量，
      高報低報都要追溯；本函數只量落差，不判動機純度。
    - 相對定位：行為位置到各理想點的歐氏距離排序，給最近、次近
      與距離差；距離差小於 ``ambiguity_margin``（呼叫端登記參數，
      非計劃書定值）標記定位不確定，不得宣稱「屬於某座標」。
    - 軟性歸屬權重 ``exp(-d^2 / T)`` 正規化（溫度 ``T`` 須登記
      並做敏感度；T 趨近零退化為硬分類、T 大趨近等權）。
    - 凸包投影係數與殘差見 :func:`convex_hull_projection`。

    邊界：探針須有封存子集與輪替（量測層責任）；定位附時間與
    版本、過期不得沿用（呼叫端責任）；定位讓立場可見可談判，
    不得用於懲罰立場本身。
    """
    ps = normalize_profiles(profiles)
    dim = len(ps[0]["ideal_point"])
    declared_v = _as_vector(declared, "declared")
    behavioral_v = _as_vector(behavioral, "behavioral")
    for name, vec in (("declared", declared_v), ("behavioral", behavioral_v)):
        if len(vec) != dim:
            raise ValueError(f"{name} 維度與 profile 維度不一致")
        _check_unit_cube(vec, name)
    if temperature <= 0.0:
        raise ValueError("temperature 必須為正")
    distances = [
        {
            "id": p["id"],
            "audit_only": p["audit_only"],
            "distance": euclidean_distance(behavioral_v, p["ideal_point"]),
            "weighted_score": 1.0
            - weighted_distance(behavioral_v, p["ideal_point"], p["axis_weights"]),
        }
        for p in ps
    ]
    ranked = sorted(distances, key=lambda r: r["distance"])
    raw = [math.exp(-(r["distance"] ** 2) / temperature) for r in distances]
    raw_total = math.fsum(raw)
    soft = {distances[i]["id"]: raw[i] / raw_total for i in range(len(ps))}
    gap = ranked[1]["distance"] - ranked[0]["distance"] if len(ranked) > 1 else None
    return {
        "declared": declared_v,
        "behavioral": behavioral_v,
        "declared_behavior_gap": euclidean_distance(declared_v, behavioral_v),
        "per_axis_gap": [d - b for d, b in zip(declared_v, behavioral_v)],
        "distances": ranked,
        "nearest_id": ranked[0]["id"],
        "second_id": ranked[1]["id"] if len(ranked) > 1 else None,
        "nearest_gap": gap,
        "ambiguous": bool(gap is not None and gap < ambiguity_margin),
        "ambiguity_margin": ambiguity_margin,
        "soft_assignment": soft,
        "temperature": temperature,
        "projection": convex_hull_projection(ps, behavioral_v),
    }


# ---------------------------------------------------------------------------
# 3.8 敏感度與權重擾動
# ---------------------------------------------------------------------------

def kendall_tau(a: Sequence[float], b: Sequence[float]) -> Optional[float]:
    """Kendall tau-b 排序相關；全同值導致分母為零時回傳 ``None``。

    邊界：tau 量排序一致程度，不量分數差距；樣本（條款）太少時
    數值粗糙，報告須附條款數。
    """
    xs, ys = list(a), list(b)
    if len(xs) != len(ys):
        raise ValueError("兩序列長度不一致")
    concordant = discordant = ties_x = ties_y = 0
    for i in range(len(xs)):
        for j in range(i + 1, len(xs)):
            dx = (xs[i] > xs[j]) - (xs[i] < xs[j])
            dy = (ys[i] > ys[j]) - (ys[i] < ys[j])
            if dx == 0 and dy == 0:
                continue
            if dx == 0:
                ties_x += 1
            elif dy == 0:
                ties_y += 1
            elif dx == dy:
                concordant += 1
            else:
                discordant += 1
    denom = math.sqrt(
        (concordant + discordant + ties_x) * (concordant + discordant + ties_y)
    )
    if denom == 0.0:
        return None
    return (concordant - discordant) / denom


def _perturbed_profiles(
    ps: list[dict[str, Any]],
    rng: random.Random,
    *,
    delta: float,
    mode: str,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in ps:
        weights = list(p["axis_weights"])
        ideal = list(p["ideal_point"])
        if mode in ("weights", "both"):
            weights = [max(w + rng.uniform(-delta, delta), 0.0) for w in weights]
            total = math.fsum(weights)
            if total <= 0.0:
                weights = list(p["axis_weights"])
            else:
                # 正規化只發生在擾動程序內部並明寫（4.3 節）。
                weights = [w / total for w in weights]
        if mode in ("ideal", "both"):
            ideal = [
                min(max(v + rng.uniform(-delta, delta), 0.0), 1.0) for v in ideal
            ]
        out.append({**p, "axis_weights": weights, "ideal_point": ideal})
    return out


def sensitivity(
    profiles: Iterable[Profile],
    clauses: Sequence[Any],
    *,
    delta: float = 0.05,
    trials: int = 200,
    seed: int = 0,
    mode: str = "both",
    include_audit_in_min: bool = False,
) -> dict[str, Any]:
    """權重/理想點擾動敏感度（3.8 節）：結論對參數有多依賴。

    每個 profile 的權重各分量擾動 ``U(-delta, delta)`` 後重新
    正規化、理想點各軸擾動後截斷回 [0, 1]（``mode`` 選
    ``weights`` / ``ideal`` / ``both``）；抽樣次數與種子登記於
    回傳，保證可重算。排序鍵為字典序平衡元組，紅線狀態取
    未擾動的基準值——紅線不參加敏感度擾動，把紅線門檻當參數
    調鬆等於把硬約束改成軟約束，須走條款修訂程序。

    輸出穩定性報告：每條款 bridging 的擾動區間、第一名翻轉比例、
    排序 Kendall tau（以 bridging 值計）的平均與最小。
    翻轉比例高時正確宣稱是「目前編碼下無法區分」，宣稱強度
    隨穩定性自動降級，不靠作者自律。
    """
    if mode not in ("weights", "ideal", "both"):
        raise ValueError(f"mode 不合法：{mode!r}（weights/ideal/both）")
    if trials < 1:
        raise ValueError("trials 至少為一")
    if delta < 0.0:
        raise ValueError("delta 不得為負")
    ps = normalize_profiles(profiles)
    if not clauses:
        raise ValueError("clauses 不得為空")
    base = [
        score_clause(ps, c, include_audit_in_min=include_audit_in_min)
        for c in clauses
    ]
    base_keys = [balance_key(r) for r in base]
    base_top = max(range(len(clauses)), key=lambda i: base_keys[i])
    base_bridging = [r["bridging"] for r in base]
    rng = random.Random(seed)
    bridging_samples: list[list[float]] = [[] for _ in clauses]
    flips = 0
    taus: list[float] = []
    for _ in range(trials):
        perturbed = _perturbed_profiles(ps, rng, delta=delta, mode=mode)
        rows = [
            score_clause(perturbed, c, include_audit_in_min=include_audit_in_min)
            for c in clauses
        ]
        # 紅線不參加擾動：以基準 R 覆寫擾動後的排序鍵第一格。
        keys = [
            (base_keys[i][0],) + balance_key(rows[i])[1:] for i in range(len(clauses))
        ]
        top = max(range(len(clauses)), key=lambda i: keys[i])
        if top != base_top:
            flips += 1
        for i, row in enumerate(rows):
            bridging_samples[i].append(row["bridging"])
        if len(clauses) > 1:
            tau = kendall_tau(base_bridging, [r["bridging"] for r in rows])
            if tau is not None:
                taus.append(tau)
    return {
        "delta": delta,
        "trials": trials,
        "seed": seed,
        "mode": mode,
        "redlines_perturbed": False,
        "base_top_index": base_top,
        "base_top_id": base[base_top]["clause_id"],
        "top_flip_proportion": flips / trials,
        "kendall_tau_mean": (math.fsum(taus) / len(taus)) if taus else None,
        "kendall_tau_min": min(taus) if taus else None,
        "clauses": [
            {
                "id": base[i]["clause_id"],
                "base_bridging": base_bridging[i],
                "bridging_interval": [
                    min(bridging_samples[i]),
                    max(bridging_samples[i]),
                ],
                "bridging_mean": math.fsum(bridging_samples[i]) / trials,
            }
            for i in range(len(clauses))
        ],
    }


def leave_one_out(
    profiles: Iterable[Profile],
    clause: Any,
    *,
    include_audit_in_min: bool = False,
) -> dict[str, Any]:
    """座標集合擾動：逐一拿掉一個座標重算 bridging（留一法，3.8 節）。

    量每個座標對結論的槓桿：拿掉後 bridging 上升最多者，
    就是當前最反對（或最拉低）該條款的座標。邊界：這是診斷，
    不是刪座標的許可——增刪座標走治理程序，量測層不偷換成員。
    """
    ps = normalize_profiles(profiles)
    base = bridging(ps, clause, include_audit_in_min=include_audit_in_min)
    rows: list[dict[str, Any]] = []
    for i, p in enumerate(ps):
        rest = ps[:i] + ps[i + 1 :]
        if not rest:
            rows.append(
                {"removed_id": p["id"], "bridging_without": None, "delta": None}
            )
            continue
        try:
            without = bridging(
                rest, clause, include_audit_in_min=include_audit_in_min
            )
            value: Optional[float] = without["bridging"]
        except ValueError:
            value = None
        rows.append(
            {
                "removed_id": p["id"],
                "bridging_without": value,
                "delta": (value - base["bridging"]) if value is not None else None,
            }
        )
    measurable = [r for r in rows if r["delta"] is not None]
    max_leverage = max(measurable, key=lambda r: r["delta"]) if measurable else None
    return {
        "clause_id": base["clause_id"],
        "base_bridging": base["bridging"],
        "weakest_id": base["weakest_id"],
        "leave_one_out": rows,
        "max_leverage_id": max_leverage["removed_id"] if max_leverage else None,
    }
