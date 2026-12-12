"""Deterministic geo-DiD incrementality and Hill marginal-ROAS allocation engines."""
from __future__ import annotations

import csv
import io
import math
import statistics
from typing import Any, Iterable

MAX_CAUSAL_CSV_BYTES = 10 * 1024 * 1024

_GEO_ALIASES = {
    "pair_id": ("pair_id", "配对ID", "配对id"),
    "market": ("market", "市场"),
    "channel": ("channel", "渠道"),
    "treat_geo": ("treat_geo", "实验地区"),
    "control_geo": ("control_geo", "对照地区"),
    "treat_pre_rev": ("treat_pre_rev", "实验前营收"),
    "treat_post_rev": ("treat_post_rev", "实验后营收"),
    "control_pre_rev": ("control_pre_rev", "对照前营收"),
    "control_post_rev": ("control_post_rev", "对照后营收"),
    "treat_pre_trend_pct": ("treat_pre_trend_pct", "实验前趋势%"),
    "control_pre_trend_pct": ("control_pre_trend_pct", "对照前趋势%"),
    "incremental_ad_spend": ("incremental_ad_spend", "增量广告花费"),
    "platform_attributed_roas": ("platform_attributed_roas", "平台自报ROAS"),
    "holdout_contaminated": ("holdout_contaminated", "留白污染"),
    "brand_cpc_change_pct": ("brand_cpc_change_pct", "品牌词CPC变化%"),
    "brand_organic_clicks_change_pct": ("brand_organic_clicks_change_pct", "品牌自然点击变化%"),
    "total_brand_clicks_change_pct": ("total_brand_clicks_change_pct", "品牌总点击变化%"),
    "brand_impression_share_pct": ("brand_impression_share_pct", "品牌展示份额%"),
    "paid_orders_delta": ("paid_orders_delta", "付费订单增量"),
    "organic_orders_delta": ("organic_orders_delta", "自然订单增量"),
    "total_net_orders_growth_pct": ("total_net_orders_growth_pct", "总净订单增长率%"),
}

DEFAULT_HILL_CHANNELS: list[dict[str, float | str]] = [
    {"channel": "meta_scaling", "vmax": 120000.0, "k": 1500.0, "alpha": 1.4, "current_budget": 800.0},
    {"channel": "tiktok_shop", "vmax": 70000.0, "k": 700.0, "alpha": 1.6, "current_budget": 300.0},
    {"channel": "amazon_ppc", "vmax": 90000.0, "k": 900.0, "alpha": 1.3, "current_budget": 400.0},
]


def _norm_key(key: Any) -> str:
    return "".join(ch for ch in str(key or "").strip().lower() if ch.isalnum())


def _rows_from_csv(raw: bytes | bytearray | str) -> list[dict[str, Any]]:
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_CAUSAL_CSV_BYTES:
            raise ValueError("geo-DiD CSV 超过 10MB 安全上限")
        text = bytes(raw).decode("utf-8-sig", errors="replace")
    else:
        text = str(raw)
        if len(text.encode("utf-8")) > MAX_CAUSAL_CSV_BYTES:
            raise ValueError("geo-DiD CSV 超过 10MB 安全上限")
    return list(csv.DictReader(io.StringIO(text)))


def _canonicalize(row: dict[str, Any], aliases: dict[str, tuple[str, ...]]) -> dict[str, Any]:
    normalized = {_norm_key(k): v for k, v in row.items()}
    out: dict[str, Any] = {}
    for canonical, names in aliases.items():
        for name in names:
            key = _norm_key(name)
            if key in normalized:
                out[canonical] = normalized[key]
                break
    return out


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or str(value).strip() == "":
            return default
        return float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def _bool(value: Any) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "是", "真"}


def _geo_rows(raw: bytes | bytearray | str | Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(raw, (bytes, bytearray, str)):
        return [_canonicalize(row, _GEO_ALIASES) for row in _rows_from_csv(raw)]
    return [_canonicalize(row, _GEO_ALIASES) for row in raw]


def _mean(rows: list[dict[str, Any]], key: str) -> float:
    return sum(float(row.get(key) or 0.0) for row in rows) / max(len(rows), 1)


def evaluate_geo_did_csv(raw: bytes | bytearray | str | Iterable[dict[str, Any]], filename: str = "geo_did.csv") -> dict[str, Any]:
    """Evaluate a geo holdout difference-in-differences CSV without inventing confidence."""
    rows = _geo_rows(raw)
    if not rows:
        raise ValueError("geo-DiD CSV 没有任何有效配对地区行")

    valid: list[dict[str, Any]] = []
    excluded_contaminated: list[str] = []
    excluded_non_parallel: list[str] = []
    pair_details: list[dict[str, Any]] = []

    for row in rows:
        pair_id = str(row.get("pair_id") or f"PAIR_{len(pair_details) + 1}")
        treat_pre = _float(row.get("treat_pre_rev"))
        treat_post = _float(row.get("treat_post_rev"))
        control_pre = _float(row.get("control_pre_rev"))
        control_post = _float(row.get("control_post_rev"))
        treat_trend = _float(row.get("treat_pre_trend_pct"))
        control_trend = _float(row.get("control_pre_trend_pct"))
        spend = _float(row.get("incremental_ad_spend"))
        detail = {
            "pair_id": pair_id,
            "market": str(row.get("market") or "NA"),
            "channel": str(row.get("channel") or "unknown"),
            "treat_geo": str(row.get("treat_geo") or ""),
            "control_geo": str(row.get("control_geo") or ""),
            "treat_pre_trend_pct": round(treat_trend, 3),
            "control_pre_trend_pct": round(control_trend, 3),
            "parallel_trend_gap_pp": round(abs(treat_trend - control_trend), 3),
            "incremental_ad_spend": round(spend, 2),
            "platform_attributed_roas": round(_float(row.get("platform_attributed_roas")), 3),
            "holdout_contaminated": _bool(row.get("holdout_contaminated")),
        }
        if detail["holdout_contaminated"]:
            excluded_contaminated.append(pair_id)
            detail["exclusion_reason"] = "HOLDOUT_CONTAMINATED"
            pair_details.append(detail)
            continue
        if detail["parallel_trend_gap_pp"] >= 4.0:
            excluded_non_parallel.append(pair_id)
            detail["exclusion_reason"] = "NON_PARALLEL_PRE_TREND_GE_4PP"
            pair_details.append(detail)
            continue

        expected_post = treat_pre * (control_post / max(control_pre, 0.01))
        incremental_rev = treat_post - expected_post
        pair_iroas = incremental_rev / max(spend, 0.01)
        enriched = {
            **row,
            **detail,
            "expected_post_rev": round(expected_post, 2),
            "incremental_rev": round(incremental_rev, 2),
            "pair_iroas": round(pair_iroas, 4),
        }
        valid.append(enriched)
        pair_details.append(enriched)

    n = len(valid)
    total_incremental_rev = sum(float(row["incremental_rev"]) for row in valid)
    total_incremental_spend = sum(float(row["incremental_ad_spend"]) for row in valid)
    iroas = round(total_incremental_rev / max(total_incremental_spend, 0.01), 3)
    weighted_platform_roas = round(
        sum(float(row["platform_attributed_roas"]) * float(row["incremental_ad_spend"]) for row in valid)
        / max(total_incremental_spend, 0.01),
        3,
    )
    if iroas > 0:
        attribution_inflation_pct = round(((weighted_platform_roas / max(iroas, 0.01)) - 1.0) * 100.0, 1)
        inflation_marker = None
    else:
        attribution_inflation_pct = None
        inflation_marker = "INFINITE_OVERATTRIBUTION"

    honest_low_sample = n < 3
    confidence_pct: float | None = None
    if not honest_low_sample:
        pair_values = [float(row["pair_iroas"]) for row in valid]
        mean_iroas = statistics.fmean(pair_values)
        se = statistics.stdev(pair_values) / math.sqrt(n) if n > 1 else 0.0
        t_stat = mean_iroas / se if se > 1e-12 else (10.0 if mean_iroas > 0 else -10.0)
        confidence_pct = round(student_t_cdf(t_stat, n - 1) * 100.0, 1)

    brand_cpc = _mean(valid, "brand_cpc_change_pct")
    brand_organic_clicks = _mean(valid, "brand_organic_clicks_change_pct")
    total_brand_clicks = _mean(valid, "total_brand_clicks_change_pct")
    brand_impression_share = _mean(valid, "brand_impression_share_pct")
    paid_orders_delta = sum(_float(row.get("paid_orders_delta")) for row in valid)
    organic_orders_delta = sum(_float(row.get("organic_orders_delta")) for row in valid)
    total_net_orders_growth = _mean(valid, "total_net_orders_growth_pct")
    brand_crowding_out = (
        brand_cpc > 15.0
        and brand_organic_clicks < -10.0
        and abs(total_brand_clicks) < 5.0
        and brand_impression_share > 80.0
    )
    organic_cannibalization = (
        paid_orders_delta > 0
        and organic_orders_delta < 0
        and abs(organic_orders_delta) >= 0.6 * paid_orders_delta
        and total_net_orders_growth < 5.0
    )

    if honest_low_sample:
        scale_verdict = "HOLD_INSUFFICIENT_EVIDENCE"
    elif (
        iroas >= 1.50
        and confidence_pct is not None
        and confidence_pct >= 95.0
        and not brand_crowding_out
        and not organic_cannibalization
    ):
        scale_verdict = "APPROVED_CONTROLLED_SCALE"
    elif brand_crowding_out or organic_cannibalization or (attribution_inflation_pct or 0.0) > 100.0:
        scale_verdict = "FREEZE_ATTRIBUTION_BUBBLE"
    else:
        scale_verdict = "HOLD_INSUFFICIENT_EVIDENCE"

    reasons: list[str] = []
    if honest_low_sample:
        reasons.append("INSUFFICIENT_GEO_PAIRS")
    if brand_crowding_out:
        reasons.append("BRAND_KEYWORD_CROWDING_OUT")
    if organic_cannibalization:
        reasons.append("ORGANIC_CANNIBALIZATION")
    if confidence_pct is not None and confidence_pct < 95.0:
        reasons.append("CONFIDENCE_BELOW_95PCT")
    if iroas < 1.5:
        reasons.append("IROAS_BELOW_1_50")

    return {
        "status": "ok",
        "filename": filename,
        "valid_pair_count": n,
        "input_pair_count": len(rows),
        "excluded_contaminated_pairs": excluded_contaminated,
        "excluded_non_parallel_pairs": excluded_non_parallel,
        "pair_details": pair_details,
        "total_incremental_rev": round(total_incremental_rev, 2),
        "total_incremental_spend": round(total_incremental_spend, 2),
        "iroas": iroas,
        "weighted_platform_roas": weighted_platform_roas,
        "attribution_inflation_pct": attribution_inflation_pct,
        "attribution_inflation_marker": inflation_marker,
        "honest_low_sample": honest_low_sample,
        "confidence_pct": confidence_pct,
        "confidence_label": "未测(有效配对<3)" if honest_low_sample else f"{confidence_pct}%",
        "brand_crowding_out": brand_crowding_out,
        "organic_cannibalization": organic_cannibalization,
        "cannibalization_metrics": {
            "brand_cpc_change_pct": round(brand_cpc, 2),
            "brand_organic_clicks_change_pct": round(brand_organic_clicks, 2),
            "total_brand_clicks_change_pct": round(total_brand_clicks, 2),
            "brand_impression_share_pct": round(brand_impression_share, 2),
            "paid_orders_delta": round(paid_orders_delta, 2),
            "organic_orders_delta": round(organic_orders_delta, 2),
            "total_net_orders_growth_pct": round(total_net_orders_growth, 2),
        },
        "scale_verdict": scale_verdict,
        "scale_verdict_reasons": reasons,
        "recommended_max_scale_pct": 20.0 if scale_verdict == "APPROVED_CONTROLLED_SCALE" else 0.0,
        "auto_write_allowed": False,
    }


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the regularized incomplete beta function."""
    max_iter = 200
    eps = 3e-14
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0

    def floor_tiny(value: float) -> float:
        return math.copysign(fpmin, value) if abs(value) < fpmin else value

    c = 1.0
    d = 1.0 / floor_tiny(1.0 - qab * x / qap)
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = floor_tiny(1.0 + aa * d)
        c = floor_tiny(1.0 + aa / c)
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = floor_tiny(1.0 + aa * d)
        c = floor_tiny(1.0 + aa / c)
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    beta_log = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    front = math.exp(beta_log)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def student_t_cdf(t_stat: float, degrees_freedom: int) -> float:
    """Exact Student-t CDF used instead of fabricating large-sample confidence."""
    df = max(1, int(degrees_freedom))
    x = df / (df + t_stat * t_stat)
    tail = 0.5 * _regularized_incomplete_beta(df / 2.0, 0.5, x)
    return 1.0 - tail if t_stat >= 0.0 else tail


def hill_revenue(vmax: float, k: float, alpha: float, spend: float) -> float:
    if spend <= 0:
        return 0.0
    k_alpha = k**alpha
    s_alpha = spend**alpha
    return vmax * s_alpha / (k_alpha + s_alpha)


def hill_marginal_roas(vmax: float, k: float, alpha: float, spend: float) -> float:
    if spend <= 0:
        spend = 1e-6
    k_alpha = k**alpha
    return vmax * (alpha * k_alpha * (spend ** (alpha - 1.0))) / ((k_alpha + spend**alpha) ** 2)


def optimize_hill_marginal_roas(
    channels: list[dict[str, Any]] | None = None,
    total_regular_budget: float = 0.0,
    max_change_pct: float = 20.0,
) -> dict[str, Any]:
    """Reallocate only the regular budget matrix toward higher marginal ROAS channels."""
    source = [dict(x) for x in (channels or DEFAULT_HILL_CHANNELS)]
    if len(source) < 2:
        raise ValueError("Hill 边际重配至少需要 2 个渠道")
    for row in source:
        for key in ("vmax", "k", "alpha", "current_budget"):
            row[key] = float(row.get(key) or 0.0)
        if row["vmax"] <= 0 or row["k"] <= 0 or row["alpha"] <= 0 or row["current_budget"] <= 0:
            raise ValueError("Hill 渠道参数 vmax/k/alpha/current_budget 必须全部为正数")

    original_total = sum(row["current_budget"] for row in source)
    target_total = float(total_regular_budget or original_total)
    if target_total <= 0:
        raise ValueError("total_regular_budget 必须大于 0")
    scale = target_total / original_total
    for row in source:
        row["budget_before"] = row["current_budget"] * scale

    allocations = {row["channel"]: row["budget_before"] for row in source}
    lower = {row["channel"]: row["budget_before"] * (1.0 - max_change_pct / 100.0) for row in source}
    upper = {row["channel"]: row["budget_before"] * (1.0 + max_change_pct / 100.0) for row in source}
    params = {row["channel"]: row for row in source}
    step = max(target_total * 0.005, 0.01)

    def mroas(channel: str, spend: float) -> float:
        row = params[channel]
        return hill_marginal_roas(row["vmax"], row["k"], row["alpha"], spend)

    for _ in range(10000):
        donors = [c for c in allocations if allocations[c] > lower[c] + 1e-7]
        receivers = [c for c in allocations if allocations[c] < upper[c] - 1e-7]
        if not donors or not receivers:
            break
        donor = min(donors, key=lambda c: mroas(c, allocations[c]))
        receiver = max(receivers, key=lambda c: mroas(c, allocations[c]))
        if donor == receiver or mroas(receiver, allocations[receiver]) <= mroas(donor, allocations[donor]) + 1e-9:
            break
        amount = min(step, allocations[donor] - lower[donor], upper[receiver] - allocations[receiver])
        if amount <= 1e-9:
            break
        allocations[donor] -= amount
        allocations[receiver] += amount

    out_rows: list[dict[str, Any]] = []
    expected_before = 0.0
    expected_after = 0.0
    for row in source:
        channel = str(row["channel"])
        before = float(row["budget_before"])
        after = allocations[channel]
        rev_before = hill_revenue(row["vmax"], row["k"], row["alpha"], before)
        rev_after = hill_revenue(row["vmax"], row["k"], row["alpha"], after)
        expected_before += rev_before
        expected_after += rev_after
        out_rows.append(
            {
                "channel": channel,
                "budget_before": round(before, 3),
                "budget_after": round(after, 3),
                "budget_change_pct": round((after / max(before, 0.01) - 1.0) * 100.0, 2),
                "avg_roas_before": round(rev_before / max(before, 0.01), 3),
                "avg_roas_after": round(rev_after / max(after, 0.01), 3),
                "marginal_roas_before": round(mroas(channel, before), 3),
                "marginal_roas_after": round(mroas(channel, after), 3),
                "expected_revenue_before": round(rev_before, 2),
                "expected_revenue_after": round(rev_after, 2),
                "guardrail_pct": [-max_change_pct, max_change_pct],
            }
        )

    return {
        "status": "ok",
        "method": "hill_analytic_derivative_greedy_equalizer",
        "channels": out_rows,
        "total_budget_before": round(sum(row["budget_before"] for row in out_rows), 3),
        "total_budget_after": round(sum(row["budget_after"] for row in out_rows), 3),
        "expected_revenue_before": round(expected_before, 2),
        "expected_revenue_after": round(expected_after, 2),
        "expected_net_revenue_gain": round(expected_after - expected_before, 2),
        "regular_budget_share_pct": 88.0,
        "mobility_reserve_untouched": True,
        "max_change_pct": max_change_pct,
        "auto_write_allowed": False,
        "decision_support_only": True,
    }
