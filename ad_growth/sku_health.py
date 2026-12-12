"""Maternal SKU S/A/B/C health scanner with explicit honest degradation."""
import csv
import io
import math
from typing import Any

from ad_growth.amazon_ppc import _decode_csv_text, _number, _optional_number
from ad_growth.runtime_config import runtime_config

MAX_SKU_HEALTH_CSV_BYTES = 10 * 1024 * 1024


def _canon_header(value: str) -> str:
    text = str(value or "").strip().lower().replace("%", "pct")
    return "".join(ch for ch in text if ch.isalnum())


_COLUMN_ALIASES = {
    "skucode": "sku_code",
    "sku": "sku_code",
    "产品sku": "sku_code",
    "displayname": "display_name",
    "产品名": "display_name",
    "unitssold30d": "units_sold_30d",
    "30天销量": "units_sold_30d",
    "revenue30d": "revenue_30d",
    "30天收入": "revenue_30d",
    "30天销售额": "revenue_30d",
    "cogsperunit": "cogs_per_unit",
    "单位cogs": "cogs_per_unit",
    "单位成本": "cogs_per_unit",
    "grossmarginpct": "gross_margin_pct",
    "毛利率": "gross_margin_pct",
    "adandchannelfeepct": "ad_and_channel_fee_pct",
    "广告渠道费率": "ad_and_channel_fee_pct",
    "渠道与广告费率": "ad_and_channel_fee_pct",
    "inventorydos": "inventory_dos",
    "库存dos": "inventory_dos",
    "可售天数": "inventory_dos",
    "inventoryratepct": "inventory_rate_pct",
    "库存率": "inventory_rate_pct",
    "returnratepct": "return_rate_pct",
    "退货率": "return_rate_pct",
    "avgrating": "avg_rating",
    "评分": "avg_rating",
    "平均星级": "avg_rating",
    "tiktoknetmarginpct": "tiktok_net_margin_pct",
    "tiktok净毛利": "tiktok_net_margin_pct",
}
_COLUMN_ALIASES = {_canon_header(k): v for k, v in _COLUMN_ALIASES.items()}
_REQUIRED_NUMERIC = ("units_sold_30d", "revenue_30d", "return_rate_pct", "avg_rating")
_OPTIONAL_NUMERIC = (
    "cogs_per_unit", "gross_margin_pct", "ad_and_channel_fee_pct", "inventory_dos",
    "inventory_rate_pct", "tiktok_net_margin_pct",
)


def parse_sku_health_csv(raw_bytes_or_text: bytes | bytearray | str, filename: str = "sku_health.csv") -> list[dict[str, Any]]:
    """Parse a bilingual SKU health CSV without inventing missing finance or inventory dimensions."""
    text = _decode_csv_text(raw_bytes_or_text, "SKU health")
    rows: list[dict[str, Any]] = []
    for raw_row in csv.DictReader(io.StringIO(text)):
        row = {
            _COLUMN_ALIASES.get(_canon_header(k), _canon_header(k)): (v or "").strip()
            for k, v in raw_row.items()
            if k is not None
        }
        sku = str(row.get("sku_code") or "").strip().upper()
        if not sku or any(x in sku.lower() for x in ("total", "总计", "汇总")):
            continue
        out: dict[str, Any] = {
            "sku_code": sku,
            "display_name": str(row.get("display_name") or sku).strip(),
        }
        for field in _REQUIRED_NUMERIC:
            out[field] = _number(row.get(field), field, filename)
        for field in _OPTIONAL_NUMERIC:
            out[field] = _optional_number(row.get(field), field, filename)
        if out["avg_rating"] < 0 or out["avg_rating"] > 5:
            raise ValueError(f"{filename}: avg_rating out of range for {sku}")
        rows.append(out)
    if not rows:
        raise ValueError("SKU health CSV contains no valid SKU rows")
    return rows


def _inventory_score(dos: float | None, rate_pct: float | None) -> tuple[float | None, str]:
    score = None
    status = "UNMEASURED"
    if dos is not None:
        if 30 <= dos <= 90:
            score, status = 25.0, "HEALTHY_STOCK"
        elif 15 <= dos < 30:
            score, status = 18.0, "WATCH_STOCK"
        elif dos < 15:
            score, status = 8.0, "LOW_STOCK_ALERT"
        elif dos <= 120:
            score, status = 16.0, "OVERSTOCK_WATCH"
        else:
            score, status = 5.0, "OVERSTOCK_ALERT"
    elif rate_pct is not None:
        if rate_pct >= 95:
            score, status = 25.0, "HEALTHY_STOCK"
        elif rate_pct >= 90:
            score, status = 22.0, "HEALTHY_STOCK"
        elif rate_pct >= 70:
            score, status = 12.0, "LOW_STOCK_ALERT"
        else:
            score, status = 5.0, "LOW_STOCK_ALERT"
    if score is not None and rate_pct is not None and rate_pct < 90.0:
        return min(score, 12.0 if rate_pct >= 70.0 else 5.0), "LOW_STOCK_ALERT"
    return score, status


def scan_sku_health_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Score complete rows with fixed 30/30/25/15 weights, or honestly degrade missing dimensions."""
    finance_missing_any = False
    inventory_missing_any = False
    evaluated: list[dict[str, Any]] = []

    for raw in rows:
        row = dict(raw)
        sku = str(row.get("sku_code") or "").upper()
        units = float(row.get("units_sold_30d") or 0.0)
        revenue = float(row.get("revenue_30d") or 0.0)
        return_rate = max(0.0, min(1.0, float(row.get("return_rate_pct") or 0.0) / 100.0))
        net_revenue = revenue * (1.0 - return_rate)
        cogs = row.get("cogs_per_unit")
        gm_pct = row.get("gross_margin_pct")
        finance_missing = cogs is None and gm_pct is None
        inventory_missing = row.get("inventory_dos") is None and row.get("inventory_rate_pct") is None
        finance_missing_any = finance_missing_any or finance_missing
        inventory_missing_any = inventory_missing_any or inventory_missing

        gross_profit = None
        net_profit = None
        net_margin_pct = None
        margin_score = None
        if not finance_missing:
            if gm_pct is not None:
                gross_profit = net_revenue * float(gm_pct) / 100.0
            else:
                gross_profit = net_revenue - float(cogs or 0.0) * units
            fee_cost = net_revenue * float(row.get("ad_and_channel_fee_pct") or 0.0) / 100.0
            net_profit = gross_profit - fee_cost
            net_margin_pct = round(net_profit / net_revenue * 100.0, 2) if net_revenue > 0 else 0.0
            margin_score = max(0.0, min(30.0, net_margin_pct))

        velocity_score = min(30.0, units / 300.0 * 30.0)
        inventory_score, inventory_status = _inventory_score(row.get("inventory_dos"), row.get("inventory_rate_pct"))
        rating_score = min(10.0, float(row.get("avg_rating") or 0.0) / 4.8 * 10.0)
        return_score = 5.0 if return_rate <= 0.06 else (3.0 if return_rate <= 0.10 else (1.0 if return_rate <= 0.18 else 0.0))
        reputation_score = rating_score + return_score
        total_score = None
        if margin_score is not None and inventory_score is not None:
            total_score = round(velocity_score + margin_score + inventory_score + reputation_score, 1)
        low_stock = inventory_status == "LOW_STOCK_ALERT" or (
            row.get("inventory_dos") is not None and float(row.get("inventory_dos")) < 15
        ) or (
            row.get("inventory_rate_pct") is not None and float(row.get("inventory_rate_pct")) < 90
        )
        channel_margin = row.get("tiktok_net_margin_pct")
        forbid_price_cut = bool(
            (net_margin_pct is not None and net_margin_pct < 5.0)
            or (channel_margin is not None and float(channel_margin) < 20.0)
        )
        margin_strategy = "FORBID_PRICE_CUT_USE_GWP" if forbid_price_cut else "STANDARD_MARGIN_DEFENSE"
        evaluated.append({
            **row,
            "sku_code": sku,
            "net_revenue_30d": round(net_revenue, 2),
            "gross_profit_30d": round(gross_profit, 2) if gross_profit is not None else None,
            "net_profit_30d": round(net_profit, 2) if net_profit is not None else None,
            "net_margin_pct": net_margin_pct,
            "velocity_score": round(velocity_score, 1),
            "margin_score": round(margin_score, 1) if margin_score is not None else None,
            "inventory_score": round(inventory_score, 1) if inventory_score is not None else None,
            "reputation_score": round(reputation_score, 1),
            "total_score": total_score,
            "inventory_status": inventory_status,
            "inventory_alert": low_stock,
            "margin_strategy": margin_strategy,
            "scaling_blocked": bool(low_stock or forbid_price_cut),
            "missing_finance_dimension": finance_missing,
            "missing_inventory_dimension": inventory_missing,
            "auto_write_allowed": False,
        })

    degraded = finance_missing_any or inventory_missing_any
    missing_dimensions = []
    if finance_missing_any:
        missing_dimensions.append("COGS_OR_GROSS_MARGIN")
    if inventory_missing_any:
        missing_dimensions.append("INVENTORY_DOS_OR_RATE")

    for row in evaluated:
        if degraded:
            row["grading_mode"] = "DEGRADED_VELOCITY_ONLY"
            row["grade"] = "PROVISIONAL_V1" if float(row.get("units_sold_30d") or 0) >= 300 else "PROVISIONAL_V2"
            row["total_score"] = None
            row["margin_score"] = None
            row["inventory_score"] = None
            row["gross_profit_30d"] = None
            row["net_profit_30d"] = None
            row["net_margin_pct"] = None
            row["honest_degradation_note"] = "财务或库存字段缺失，禁止伪造净毛利；仅按动销速度输出临时 V1/V2 分层。"
        else:
            score = float(row["total_score"] or 0.0)
            row["grading_mode"] = "FULL_SABC"
            row["grade"] = "S" if score >= 82 else ("A" if score >= 68 else ("B" if score >= 52 else "C"))
            row["honest_degradation_note"] = ""

    return {
        "grading_mode": "DEGRADED_VELOCITY_ONLY" if degraded else "FULL_SABC",
        "honest_degradation_triggered": degraded,
        "missing_dimensions": missing_dimensions,
        "weights": {
            "velocity": 30,
            "net_margin": 30,
            "inventory": 25,
            "reputation": 15,
        },
        "grade_thresholds": {"S": 82, "A": 68, "B": 52, "C": 0},
        "skus": evaluated,
        "auto_write_allowed": False,
        "decision_support_note": "SKU 健康分仅用于补库存、价格纪律与投放优先级排序；缺失字段时不得伪造财务或库存指标。",
    }


def scan_sku_health_csv(raw_bytes_or_text: bytes | bytearray | str, filename: str = "sku_health.csv") -> dict[str, Any]:
    return scan_sku_health_rows(parse_sku_health_csv(raw_bytes_or_text, filename=filename))


def parse_and_grade_sku_health_csv(raw_bytes_or_text: bytes | bytearray | str, filename: str = "sku_health.csv") -> dict[str, Any]:
    return scan_sku_health_csv(raw_bytes_or_text, filename=filename)


def default_sku_health_rows() -> list[dict[str, Any]]:
    """Build a clearly labelled internal example from the live six-SKU commercial matrix."""
    rows = []
    demo_overrides = {
        "M5": (520, 0.40, 18.0, 55.0, 4.8, 6.0, 30.0),
        "M9": (180, 0.46, 22.0, 42.0, 4.6, 7.0, 24.0),
        "AIR_1": (180, 0.52, 24.0, 35.0, 4.5, 8.0, 22.0),
        "S12_PRO": (200, 0.58, 28.0, 28.0, 4.3, 10.0, 18.0),
        "V2": (130, 0.62, 30.0, 24.0, 4.1, 11.0, 17.0),
        "JELLY_BRA": (260, 0.76, 31.0, 140.0, 3.8, 16.0, 10.0),
    }
    for sku, profile in runtime_config.get_skus().items():
        aov = float(profile.get("aov_usd", 100.0))
        units, cogs_ratio, fee_pct, dos, rating, return_pct, tiktok_margin = demo_overrides.get(sku, (200, 0.55, 24.0, 35.0, 4.5, 8.0, 20.0))
        inventory_rate = float(profile.get("inventory_rate_pct", 95.0))
        rows.append({
            "sku_code": sku,
            "display_name": profile.get("display_name", sku),
            "units_sold_30d": units,
            "revenue_30d": round(units * aov, 2),
            "cogs_per_unit": round(aov * cogs_ratio, 2),
            "gross_margin_pct": None,
            "ad_and_channel_fee_pct": fee_pct,
            "inventory_dos": dos,
            "inventory_rate_pct": inventory_rate,
            "return_rate_pct": return_pct,
            "avg_rating": rating,
            "tiktok_net_margin_pct": tiktok_margin,
        })
    return rows


def scan_default_sku_health() -> dict[str, Any]:
    result = scan_sku_health_rows(default_sku_health_rows())
    result["data_source_mode"] = "demo_baseline"
    result["source_label"] = "内置完整经营示例（非上传实测）"
    return result
