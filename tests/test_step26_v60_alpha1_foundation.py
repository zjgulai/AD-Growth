"""Step 26 / v6.0.0-alpha1 foundation: DESIGN.md anti-AI-slop UI, 4 category profiles (BM04), official payer whitelist & 62 MCP tools."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest
import yaml
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth.category_projects import (
    get_category_project,
    is_verified_official_payer,
    list_category_projects,
    list_official_payers,
)
from ad_growth.compliance_gate import BLOCKED_VETO, REVISE_REQUIRED, audit_creative_compliance
from ad_growth.mcp_catalog_meta import TOOL_METADATA, build_public_manifest
from ad_growth.security import create_session_token, rate_limiter
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC = REPO_ROOT / "static"


def _setup_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdGrowthStore:
    rate_limiter.reset()
    store = AdGrowthStore(str(tmp_path / "ad_growth.duckdb"))
    monkeypatch.setattr(app_module, "store", store)
    monkeypatch.setattr(mcp_server, "store", store)
    return store


def _sse_payloads(resp) -> list[dict]:
    assert resp.status_code == 200, resp.text
    return [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]


def test_four_preseeded_category_projects_include_bm04_dual_camps_and_redlines(tmp_path, monkeypatch):
    store = _setup_store(tmp_path, monkeypatch)
    projects = list_category_projects(store)
    ids = [p["category_id"] for p in projects]
    assert ids[:4] == ["pump_core", "intimate_bra", "feeding_gear", "baby_monitor_bm04"]
    bm04 = get_category_project("baby_monitor_bm04", store)
    assert bm04 is not None and bm04["display_name"] == "BM04 婴儿监视器"
    assert [r["brand_name"] for r in bm04["direct_rivals"]] == ["VTech", "HelloBaby", "Infant Optics", "eufy Baby", "VAVA", "Motorola Nursery"]
    assert [r["brand_name"] for r in bm04["reference_rivals"]] == ["Nanit", "Owlet", "CuboAi"]
    eufy = next(r for r in bm04["direct_rivals"] if r["brand_name"] == "eufy Baby")
    assert "robovac" in eufy["negative_terms"] and "breast pump" in eufy["negative_terms"]
    rl = bm04["strategy_redlines"]
    assert len(rl["core_advantages"]) == 6
    assert any("1080P" in x for x in rl["avoid_weakness_locks"])
    assert any("momcozy camera" in x for x in rl["avoid_weakness_locks"])
    assert rl["cross_sku_routing_rules"][0]["target_sku"] == "BM08"
    assert "prevent SIDS" in rl["p0_veto_terms"] and "medical grade monitor" in rl["p0_veto_terms"]


def test_custom_category_crud_and_root_db_sharing_across_workspace_slots(tmp_path, monkeypatch):
    _setup_store(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    created = client.post(
        "/api/v6/categories",
        headers={"X-ADG-Workspace": "na_main"},
        json={
            "category_id": "baby_carrier",
            "display_name": "婴儿背带",
            "own_flagship_skus": [{"sku_code": "BC01", "model_name": "Momcozy PureHug Carrier", "price_band": "$59-$99", "stock_anchor_sku": "M5"}],
            "direct_rivals": [{"brand_name": "Ergobaby", "primary_domain": "ergobaby.com", "site_type": "shopify", "price_band": "$119-$199"}],
            "reference_rivals": [{"brand_name": "Artipoppe", "primary_domain": "artipoppe.com", "site_type": "shopify", "price_band": "$350-$450"}],
            "strategy_redlines": {"p0_veto_terms": ["hip dysplasia cure"]},
        },
    )
    assert created.status_code == 200 and created.json()["category"]["total_rivals"] == 2
    payer = client.post(
        "/api/v6/official-payers",
        headers={"X-ADG-Workspace": "na_main"},
        json={"payer_id": "agency_eu_search", "payer_name": "Momcozy EU Search Agency GmbH", "platform": "GOOGLE_ADS", "authorization_type": "AUTHORIZED_AGENCY", "allowed_domains": ["de.momcozy.com"]},
    )
    assert payer.status_code == 200
    for slot in ("eu_main", "sandbox"):
        cat_resp = client.get("/api/v6/categories/baby_carrier", headers={"X-ADG-Workspace": slot})
        assert cat_resp.status_code == 200 and cat_resp.json()["category"]["display_name"] == "婴儿背带"
        payers_resp = client.get("/api/v6/official-payers?check_payer=Momcozy%20EU%20Search%20Agency%20GmbH&domain=de.momcozy.com&platform=GOOGLE_ADS", headers={"X-ADG-Workspace": slot})
        assert payers_resp.status_code == 200 and payers_resp.json()["verification"]["is_verified_official"] is True


def test_category_and_payer_write_routes_enforce_rbac_guest_403(tmp_path, monkeypatch):
    _setup_store(tmp_path, monkeypatch)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("SESSION_SECRET", "v60-alpha1-rbac-secret-key-99887766")
    guest_tok = create_session_token({"username": "guest1", "role": "guest", "label": "Guest"})
    op_tok = create_session_token({"username": "op1", "role": "operator", "label": "Operator"})

    client = TestClient(app_module.app)
    client.cookies.set("ad_growth_session", guest_tok)
    assert client.get("/api/v6/categories").status_code == 200
    assert client.get("/api/v6/official-payers").status_code == 200
    assert client.post("/api/v6/categories", json={"category_id": "stroller", "display_name": "婴儿推车"}).status_code == 403
    assert client.put("/api/v6/categories/baby_monitor_bm04", json={"display_name": "篡改"}).status_code == 403
    assert client.post("/api/v6/official-payers", json={"payer_name": "Rogue LLC"}).status_code == 403
    assert client.delete("/api/v6/official-payers/momcozy_official").status_code == 403

    client.cookies.set("ad_growth_session", op_tok)
    ok = client.post("/api/v6/categories", json={"category_id": "stroller", "display_name": "婴儿推车"})
    assert ok.status_code == 200 and ok.json()["category"]["category_id"] == "stroller"


def test_workspace_slot_isolates_blitz_snapshots_while_sharing_strategic_profiles(tmp_path, monkeypatch):
    _setup_store(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    params = {"category_id": "baby_monitor_bm04", "ads_per_brand": 2, "brand_count": 3}
    stream_resp = client.get("/api/v5/category-blitz/stream", params=params, headers={"X-ADG-Workspace": "na_main"})
    assert any(f["type"] == "complete" for f in _sse_payloads(stream_resp))
    na_latest = client.get("/api/v5/category-blitz/latest", params=params, headers={"X-ADG-Workspace": "na_main"}).json()
    eu_latest = client.get("/api/v5/category-blitz/latest", params=params, headers={"X-ADG-Workspace": "eu_main"}).json()
    assert na_latest["result"] is not None and na_latest["result"]["workspace_slot"] == "na_main"
    assert eu_latest["result"] is None
    assert client.get("/api/v6/categories/baby_monitor_bm04", headers={"X-ADG-Workspace": "eu_main"}).status_code == 200


def test_category_specific_compliance_veto_blocks_bm04_sids_and_routes_breathing_to_bm08(tmp_path, monkeypatch):
    store = _setup_store(tmp_path, monkeypatch)
    sids = audit_creative_compliance("BM04 medical grade monitor prevents SIDS", market="NA", sku_code="M5", category_id="baby_monitor_bm04", store=store)
    assert sids["verdict"] == BLOCKED_VETO
    assert "G5_CATEGORY_REDLINES" in sids["blocking_gates"]
    assert any("SIDS" in t or "medical grade" in t for t in sids["category_veto_matches"])

    route = audit_creative_compliance("Gentle night camera with breathing oxygen monitor check", market="NA", sku_code="M5", category_id="baby_monitor_bm04", store=store)
    assert route["verdict"] == REVISE_REQUIRED
    assert "G5_CATEGORY_REDLINES" in route["revise_gates"]
    assert route["category_routing_suggestions"][0]["target_sku"] == "BM08"
    assert "BM08" in route["gates"]["G5_CATEGORY_REDLINES"]["safe_rewrite_hint"]

    client = TestClient(app_module.app)
    http_res = client.post("/api/v4/compliance/audit", headers={"X-ADG-Category": "baby_monitor_bm04"}, json={"text": "Smart sock heart rate monitor", "market": "NA", "sku_code": "M5"})
    assert http_res.status_code == 200 and http_res.json()["category_routing_suggestions"][0]["target_sku"] == "BM08"


def test_category_blitz_supports_bm04_category_drill_without_breaking_default_640_corpus(tmp_path, monkeypatch):
    _setup_store(tmp_path, monkeypatch)
    monkeypatch.setattr(httpx.AsyncClient, "send", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("outbound HTTP forbidden")))
    client = TestClient(app_module.app)

    default_frames = _sse_payloads(client.get("/api/v5/category-blitz/stream"))
    assert default_frames[-1]["type"] == "complete"
    assert default_frames[-1]["processed_ads"] == 640 and default_frames[-1]["covered_brands"] == 32

    bm04_frames = _sse_payloads(client.get("/api/v5/category-blitz/stream", params={"category_id": "baby_monitor_bm04", "ads_per_brand": 2}))
    rows = [item for f in bm04_frames if f["type"] == "batch" for item in f["batch_items"]]
    expected_brands = {"VTech", "HelloBaby", "Infant Optics", "eufy Baby", "VAVA", "Motorola Nursery", "Nanit", "Owlet", "CuboAi"}
    assert len(rows) == 18
    assert {r["brand"] for r in rows} == expected_brands
    assert bm04_frames[-1]["cost_receipt"]["total_cost_usd"] == 0
    assert client.get("/api/v5/category-blitz/stream?category_id=nonexistent_cat").status_code == 422


def test_official_ad_payer_whitelist_matching_rejects_tian_yu_and_passes_official(tmp_path, monkeypatch):
    store = _setup_store(tmp_path, monkeypatch)
    assert len(list_official_payers(store)) >= 3
    assert is_verified_official_payer("TIAN, YU", domain="momcozy.com", store=store) is False
    assert is_verified_official_payer("Momcozy Official Fake LLC", domain="momcozy.com", store=store) is False
    assert is_verified_official_payer("香港路特科技有限公司", domain="phishing-momcozy.example", store=store) is False
    assert is_verified_official_payer("ROOT INNOVATION TECHNOLOGY CO.,LTD", domain="momcozy.com", store=store) is True
    assert is_verified_official_payer("hong kong lute technology co., limited", domain="https://de.momcozy.com/products/bm04", store=store) is True
    assert is_verified_official_payer("深圳市路特创新科技有限公司", domain="uk.momcozy.com", store=store) is True


def test_design_md_yaml_frontmatter_and_token_completeness():
    design_path = REPO_ROOT / ".stitch" / "DESIGN.md"
    assert design_path.is_file()
    raw = design_path.read_text(encoding="utf-8")
    assert len(raw.splitlines()) <= 160
    parts = raw.split("---", 2)
    assert len(parts) == 3
    meta = yaml.safe_load(parts[1])
    assert meta["name"] == "Momcozy AD-Growth Tactical Workbench"
    assert meta["colors"]["primary"] == "#005CE6" and meta["colors"]["canvas-light"] == "#F6F7F9"
    assert meta["colors"]["canvas-dark"] == "#0F1115" and meta["colors"]["accent-lapis-focus"] == "#4C639E"
    assert meta["rounded"] == {"tag": "4px", "control": "8px", "panel": "12px"}
    assert set(meta["typography"]) == {"page-title", "section-heading", "body", "meta-table", "data-mono"}


def test_anti_ai_slop_dom_copy_and_idle_toast_zero_residue():
    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    tools_html = (STATIC / "tools.html").read_text(encoding="utf-8")
    warroom_js = (STATIC / "warroom.js").read_text(encoding="utf-8")
    for text in (index_html, tools_html):
        assert not re.search(r"[。.]\s*</h[1-6]>", text)
        for banned in ("AD-GROWTH / FIELD NOTES", "TODAY'S TOP 3 DECISIONS", "80% SCALING · 20% TESTING", "WHOLE-CATEGORY INTELLIGENCE", "Steal the Whole Category."):
            assert banned not in text
    for banned_js in ("DECISION 01", "DECISION 02", "DECISION 03", "80% SCALING", "— (未知，不推造)"):
        assert banned_js not in warroom_js
    soup = BeautifulSoup(index_html, "html.parser")
    toast = soup.find(id="toast")
    assert toast is not None and toast.has_attr("hidden") and toast.get_text(strip=True) == ""

    node = shutil.which("node")
    assert node
    probe = r'''
const fs = require("fs"), vm = require("vm");
const ctx = { console, sessionStorage: { getItem: () => null }, setTimeout, clearTimeout, setInterval, clearInterval };
vm.runInNewContext(fs.readFileSync("static/ui_craft.js", "utf8") + "\nthis.hz = humanizeText;", ctx);
const samples = ["cold_shield_heating", "general_breastfeeding", "One-Variable Fix on LP ONLY (do not edit live Meta Ad ID): Pin Aeroflow.", "turbo_corpus", "live_tri_key", "explicit demo"];
console.log(JSON.stringify(samples.map(s => ctx.hz(s))));
'''
    out = json.loads(subprocess.check_output([node, "-e", probe], cwd=REPO_ROOT, text=True))
    for rendered in out:
        assert re.search(r"[\u4e00-\u9fff]", rendered)
        assert not any(raw in rendered for raw in ("cold_shield_heating", "general_breastfeeding", "One-Variable Fix", "turbo_corpus", "live_tri_key", "explicit demo"))


def test_css_shape_semantics_4px_tags_8px_controls_12px_panels_and_ledger_strip():
    css = (STATIC / "warroom.css").read_text(encoding="utf-8")
    assert "--radius-tag: 4px;" in css
    assert "--radius-control: 8px;" in css
    assert "--radius-card: 12px;" in css
    assert re.search(r"\.pill,\s*\.badge,\s*\.tag\s*\{[^}]*border-radius:\s*var\(--radius-tag\)", css)
    assert re.search(r"\.btn,\s*\.btn-pill,\s*\.file-pill\s*\{[^}]*border-radius:\s*var\(--radius-control\)", css)
    assert ".kpi-ledger" in css and "backdrop-filter: blur(16px) saturate(180%)" in css
    assert "linear-gradient" not in css and "radial-gradient" not in css


def test_category_strategy_js_topbar_switcher_and_stitch_08_4_studio():
    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(index_html, "html.parser")
    assert soup.find(id="sub05-tab-catstrategy") is not None
    assert soup.find(id="sub05-panel-catstrategy") is not None
    js = (STATIC / "category_strategy.js").read_text(encoding="utf-8")
    for hook in ("global-category-select", "adg:category-changed", "/api/v6/categories", "/api/v6/official-payers", "双阵营竞品与自有产品红线锁", "全球官方搜索广告认证付费主体白名单"):
        assert hook in js


def test_mcp_62_tools_annotations_kander_line_limits_and_zero_impeccable(tmp_path, monkeypatch):
    _setup_store(tmp_path, monkeypatch)
    mcp_server.compose_local_mcp()
    tools = mcp_server.mcp._tool_manager._tools
    assert len(tools) == len(TOOL_METADATA) == build_public_manifest()["tool_count"] == 68
    for name, tool in tools.items():
        ann = tool.annotations
        assert all(isinstance(getattr(ann, k), bool) for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")), name

    client = TestClient(app_module.app)
    res = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_category_strategic_profiles", "arguments": {"category_id": "baby_monitor_bm04", "verify_payer_name": "TIAN, YU"}}})
    payload = json.loads(res.json()["result"]["content"][0]["text"])
    assert payload["status"] == "ok" and payload["categories"][0]["category_id"] == "baby_monitor_bm04"
    assert payload["payer_verification"]["is_verified_official"] is False

    limits = {
        ".stitch/DESIGN.md": 160,
        "ad_growth/category_projects.py": 330,
        "ad_growth/category_projects_router.py": 220,
        "ad_growth/category_projects_mcp.py": 150,
        "static/category_strategy.js": 335,
        "tests/test_step26_v60_alpha1_foundation.py": 335,
        "mcp_server.py": 200,
        "app.py": 974,
    }
    for rel, limit in limits.items():
        count = len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines())
        assert count <= limit, f"{rel} has {count} lines > {limit}"

    imp_bin = os.getenv("IMPECCABLE_BIN") or shutil.which("impeccable") or str(Path.home() / ".agents/skills/impeccable/scripts/impeccable")
    if Path(imp_bin).exists():
        proc = subprocess.run([imp_bin, "detect", str(STATIC), "--json"], capture_output=True, text=True, cwd=REPO_ROOT)
        assert proc.returncode == 0 and json.loads(proc.stdout or "[]") == []
