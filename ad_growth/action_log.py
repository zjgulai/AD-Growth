import csv
import datetime as dt
import io
import math
import uuid
from typing import Any

ACTION_LOG_21_COLUMNS = [
    "log_id",
    "created_at",
    "operator",
    "market",
    "channel",
    "sku_code",
    "ad_id",
    "campaign_role",
    "priority",
    "automation_level",
    "anomaly",
    "root_cause_layer",
    "action_type",
    "action_detail",
    "baseline_spend_usd",
    "baseline_cpa_usd",
    "baseline_roas",
    "review_status",
    "review_checked_at",
    "post_cpa_usd",
    "rollback_reason",
]


def record_ticket_execution(store, payload: dict[str, Any], operator_name: str) -> dict[str, Any]:
    if not str(payload.get("ad_id") or "").strip():
        raise ValueError("ad_id is required for Action-Log execution trace")
    for key in ("baseline_spend_usd", "baseline_cpa_usd", "baseline_roas"):
        value = float(payload.get(key) or 0)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{key} must be a finite non-negative number")

    now = dt.datetime.now().isoformat(timespec="seconds")
    row = {column: payload.get(column, "") for column in ACTION_LOG_21_COLUMNS}
    row.update({
        "log_id": "LOG-" + uuid.uuid4().hex[:12],
        "created_at": now,
        "operator": operator_name,
        "market": payload.get("market", "NA"),
        "review_status": "PENDING_REVIEW",
        "review_checked_at": "",
        "post_cpa_usd": None,
        "rollback_reason": "",
    })
    for key in ("baseline_spend_usd", "baseline_cpa_usd", "baseline_roas"):
        row[key] = float(payload.get(key) or 0)
    return store.insert_action_log(row)


def _metrics(ad) -> tuple[float, float, float]:
    conversions = float(getattr(ad, "conversions", 0) or 0)
    spend = float(getattr(ad, "spend_usd", 0) or 0)
    revenue = float(getattr(ad, "revenue_usd", 0) or 0)
    cpa = spend / max(1e-9, conversions) if conversions else 0.0
    roas = revenue / max(1e-9, spend) if spend else 0.0
    return spend, cpa, roas


def evaluate_pending_action_logs(store, current_ads) -> list[dict[str, Any]]:
    ads = {str(ad.ad_id): ad for ad in (current_ads or [])}
    reviews = []
    for log in store.list_action_logs("PENDING_REVIEW", 500):
        ad = ads.get(str(log["ad_id"]))
        if not ad:
            continue

        spend, cpa, roas = _metrics(ad)
        baseline_cpa = float(log["baseline_cpa_usd"] or 0)
        baseline_roas = float(log["baseline_roas"] or 0)
        baseline_spend = float(log["baseline_spend_usd"] or 0)
        if spend <= baseline_spend and int(getattr(ad, "conversions", 0) or 0) == 0:
            continue
        if not baseline_cpa or not baseline_roas:
            continue

        cpa_change_pct = (cpa - baseline_cpa) / baseline_cpa * 100
        roas_change_pct = (roas - baseline_roas) / baseline_roas * 100
        if cpa_change_pct >= 20 or roas_change_pct <= -20:
            status = "ROLLBACK_REQUIRED"
            reason = f"CPA变化{cpa_change_pct:+.1f}%，ROAS变化{roas_change_pct:+.1f}%；触发G8自动回滚：建议砍预算20–30%稳2周。"
        else:
            status = "PASSED"
            reason = f"CPA变化{cpa_change_pct:+.1f}%，ROAS变化{roas_change_pct:+.1f}%，未触发回滚。"

        checked_at = dt.datetime.now().isoformat(timespec="seconds")
        store.update_action_log_review(log["log_id"], status, checked_at, round(cpa, 2), reason)
        reviews.append({
            "log_id": log["log_id"],
            "review_status": status,
            "cpa_change_pct": round(cpa_change_pct, 1),
            "roas_change_pct": round(roas_change_pct, 1),
            "rollback_reason": reason,
        })
    return reviews


def export_action_logs_csv(logs) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=ACTION_LOG_21_COLUMNS)
    writer.writeheader()
    writer.writerows([{column: row.get(column, "") for column in ACTION_LOG_21_COLUMNS} for row in logs])
    return "\ufeff" + buffer.getvalue()
