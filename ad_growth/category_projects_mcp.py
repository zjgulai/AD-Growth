"""EMG-MCP v6.0 tools for multi-category strategic profiles and official search-ad payer whitelist."""
from __future__ import annotations

import json
import sys
from typing import Any, Callable

from ad_growth.category_projects import (
    delete_official_payer,
    get_category_project,
    is_verified_official_payer,
    list_category_projects,
    list_official_payers,
    upsert_category_project,
    upsert_official_payer,
)


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, allow_nan=False)


def _parse_obj(value: dict[str, Any] | str | None) -> dict[str, Any]:
    if value is None or value == "":
        return {}
    if isinstance(value, dict):
        return value
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("JSON payload must decode to an object")
    return parsed


def register_category_projects_mcp_tools(mcp: Any, store: Any) -> dict[str, Callable[..., Any]]:
    def active_store() -> Any:
        mcp_mod = sys.modules.get("mcp_server")
        if mcp_mod is not None and "store" in getattr(mcp_mod, "__dict__", {}):
            return mcp_mod.__dict__["store"]
        return store

    @mcp.tool()
    def list_category_strategic_profiles(
        category_id: str = "ALL",
        include_official_payers: bool = True,
        verify_payer_name: str = "",
        verify_payer_country: str = "",
        verify_domain: str = "momcozy.com",
    ) -> str:
        """Read multi-category dual-camp competitor profiles, BM04 redlines, and official search-ad payer whitelist."""
        st = active_store()
        cid = (category_id or "ALL").strip()
        if cid.upper() == "ALL":
            categories = list_category_projects(st)
        else:
            one = get_category_project(cid, st)
            if not one:
                return _json({"status": "not_found", "category_id": cid})
            categories = [one]
        payload: dict[str, Any] = {"status": "ok", "count": len(categories), "categories": categories}
        if include_official_payers:
            payload["official_payers"] = list_official_payers(st)
        if verify_payer_name.strip():
            payload["payer_verification"] = {
                "payer_name": verify_payer_name.strip(),
                "payer_country": verify_payer_country.strip(),
                "domain": verify_domain,
                "is_verified_official": is_verified_official_payer(verify_payer_name, domain=verify_domain, payer_country=verify_payer_country, store=st),
            }
        return _json(payload)

    @mcp.tool()
    def upsert_category_profile_and_payer_whitelist(
        action: str = "upsert_category",
        category_payload: dict[str, Any] | str | None = None,
        payer_payload: dict[str, Any] | str | None = None,
        delete_payer_id: str = "",
    ) -> str:
        """Create/update a category strategic profile or mutate the official Google/Bing payer whitelist on root DB."""
        st = active_store()
        mode = (action or "").strip().lower()
        try:
            if mode == "upsert_category":
                saved = upsert_category_project(_parse_obj(category_payload), st)
                return _json({"status": "saved", "action": mode, "category": saved})
            if mode == "upsert_payer":
                saved = upsert_official_payer(_parse_obj(payer_payload), st)
                return _json({"status": "saved", "action": mode, "payer": saved})
            if mode == "delete_payer":
                if not delete_payer_id.strip():
                    raise ValueError("delete_payer_id is required")
                ok = delete_official_payer(delete_payer_id, st)
                return _json({"status": "deleted" if ok else "not_found", "payer_id": delete_payer_id.strip()})
            raise ValueError("action must be upsert_category, upsert_payer, or delete_payer")
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            return _json({"status": "error", "error": str(exc)})

    return {
        "list_category_strategic_profiles": list_category_strategic_profiles,
        "upsert_category_profile_and_payer_whitelist": upsert_category_profile_and_payer_whitelist,
    }
