"""CSV sample and enforcement-evidence export formatting for v4.8 Brand Guard."""
from __future__ import annotations

import csv
import io
import json
from typing import Any

from ad_growth.brand_aff_service import sample_brand_serp_rows, sample_competitor_aff_rows


def sample_csv_text(kind: str) -> str:
    rows = sample_brand_serp_rows() if kind == "brand" else sample_competitor_aff_rows()
    output = io.StringIO()
    fieldnames = sorted({key for row in rows for key in row})
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _csv_injection_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def brand_evidence_csv_text(incidents: list[dict[str, Any]]) -> str:
    output = io.StringIO()
    fields = ["evidence_id", "keyword", "market", "position", "verdict", "network", "publisher_id", "final_domain", "final_url", "final_url_basis", "terminal_observed", "est_monthly_commission_bleed_usd", "title", "description", "enforcement_document", "ad_url", "display_url", "matched_param", "hop_chain_json"]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in incidents:
        fp = row.get("fingerprint") or {}
        hops = ((row.get("uncloak_result") or {}).get("hops") or [])
        merged = {**row, "network": fp.get("network", ""), "publisher_id": fp.get("publisher_id", ""), "matched_param": fp.get("matched_param", ""), "hop_chain_json": json.dumps(hops, ensure_ascii=False, allow_nan=False)}
        writer.writerow({key: _csv_injection_safe(value) for key, value in merged.items()})
    return output.getvalue()
