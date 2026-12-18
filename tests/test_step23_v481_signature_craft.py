"""Step 23 / v5.0.1-live-collection acceptance: workspace slots, sandbox boundary, zero-enum UI and visual debt."""
from __future__ import annotations

import json
import re
import shutil
import statistics
import subprocess
import time
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

import app as app_module
from ad_growth import credential_vault as vault, data_hub_store as hub, mcp_auth
from ad_growth.causal_store import CausalStore
from ad_growth.security import check_route_authorization
from ad_growth.storage import AdGrowthStore
from ad_growth.workspace_slots import VALID_SLOTS, resolve_request_slot, set_current_slot, reset_current_slot, slot_db_path

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC = REPO_ROOT / "static"


def _store_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdGrowthStore:
    store = AdGrowthStore(str(tmp_path / "ad_growth.duckdb"))
    monkeypatch.setattr(app_module, "store", store)
    return store


def _slot_header(slot: str) -> dict[str, str]:
    return {"X-ADG-Workspace": slot}


def test_workspace_slots_isolate_na_eu_and_sandbox_uploads_physically(tmp_path, monkeypatch):
    store = _store_client(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    sample = (REPO_ROOT / "data" / "sample_meta_ads_manager_en.csv").read_bytes()
    uploaded = {}
    for slot, filename in (("na_main", "na.csv"), ("eu_main", "eu.csv"), ("sandbox", "sandbox.csv")):
        resp = client.post("/api/upload-meta-csv?daily_budget_usd=1500", files={"file": (filename, sample, "text/csv")}, headers=_slot_header(slot))
        assert resp.status_code == 200, resp.text
        uploaded[slot] = resp.json()["batch_snapshot"]["batch_id"]
    assert len(set(uploaded.values())) == 3
    for slot in ("na_main", "eu_main", "sandbox"):
        batches = client.get("/api/v4/history-batches", headers=_slot_header(slot)).json()["batches"]
        assert [b["batch_id"] for b in batches] == [uploaded[slot]]
    assert client.get("/api/v4/history-batches").json()["batches"][0]["batch_id"] == uploaded["na_main"]
    assert store.db_path == store.root_db_path
    for slot in ("eu_main", "sandbox"):
        assert slot_db_path(store.root_db_path, slot) in (str(tmp_path / "ad_growth__eu_main.duckdb"), str(tmp_path / "ad_growth__sandbox.duckdb"))
        assert Path(slot_db_path(store.root_db_path, slot)).exists()
    assert client.get("/api/v4/workspace-status", headers={"X-ADG-Workspace": "../../etc"}).headers["x-adg-workspace"] == "na_main"
    assert resolve_request_slot("../../etc") == "na_main"


def test_workspace_status_distinguishes_demo_sandbox_from_live_and_flags_72h_stale(tmp_path, monkeypatch):
    store = _store_client(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    initial = client.get("/api/v4/workspace-status").json()
    assert initial["slot"] == "na_main" and initial["mode"] == "DEMO_SANDBOX"
    assert initial["last_updated_at"] is None and initial["age_hours"] is None and initial["is_stale_72h"] is False
    sample = (REPO_ROOT / "data" / "sample_meta_ads_manager_en.csv").read_bytes()
    assert client.post("/api/upload-meta-csv", files={"file": ("live.csv", sample, "text/csv")}).status_code == 200
    live = client.get("/api/v4/workspace-status").json()
    assert live["mode"] == "LIVE_PRODUCTION" and live["has_persisted_snapshot"] is True
    assert live["age_hours"] is not None and live["age_hours"] < 1 and live["is_stale_72h"] is False
    assert live["tables"]["meta_performance_batches"]["last_updated_at"] is not None
    import datetime as dt
    old = (dt.datetime.now() - dt.timedelta(hours=80)).isoformat()
    with store._conn() as con:
        con.execute("UPDATE meta_performance_batches SET created_at=?", [old])
    stale = client.get("/api/v4/workspace-status").json()
    assert stale["mode"] == "LIVE_PRODUCTION" and stale["is_stale_72h"] is True and stale["age_hours"] >= 79.0
    assert stale["tables"]["meta_performance_batches"]["is_stale_72h"] is True
    assert client.post("/api/upload-meta-csv", files={"file": ("sandbox.csv", sample, "text/csv")}, headers=_slot_header("sandbox")).status_code == 200
    assert client.get("/api/v4/workspace-status", headers=_slot_header("sandbox")).json()["mode"] == "DEMO_SANDBOX"


def test_slot_aliases_middleware_echo_and_causal_store_dynamic_path(tmp_path, monkeypatch):
    store = _store_client(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    assert VALID_SLOTS == ("na_main", "eu_main", "sandbox")
    assert resolve_request_slot("eu*") == "eu_main" and resolve_request_slot("demo*") == "sandbox"
    assert resolve_request_slot("sandbox-2") == "sandbox" and resolve_request_slot("EU_MAIN") == "eu_main"
    resp = client.get("/api/v4/workspace-status", headers={"X-Sage-Workspace": "eu*"})
    assert resp.status_code == 200 and resp.json()["slot"] == "eu_main" and resp.headers["x-adg-workspace"] == "eu_main"
    export_resp = client.get("/api/export-weekly-report?daily_budget_usd=1500&workspace=sandbox")
    assert export_resp.status_code == 200 and export_resp.headers["x-adg-workspace"] == "sandbox"
    assert "workspace=" in (STATIC / "warroom.js").read_text(encoding="utf-8")
    assert check_route_authorization("GET", "/api/v4/workspace-status", "guest") is True
    token = set_current_slot("eu_main")
    try:
        assert CausalStore(store).db_path == slot_db_path(store.root_db_path, "eu_main")
        assert str(store.db_path).endswith("ad_growth__eu_main.duckdb")
    finally:
        reset_current_slot(token)
    assert store.db_path == store.root_db_path


def test_global_credentials_mcp_tokens_and_budget_ledger_shared_across_slots(tmp_path, monkeypatch):
    store = _store_client(tmp_path, monkeypatch)
    vault.save_provider_credential(store, "MONID_API_KEY", "test-slot-shared-key-123", updated_by="pytest")
    mcp_auth.save_mcp_role_token(store, "operator", "test-slot-shared-token-456", updated_by="pytest")
    hub.update_policy(store, {"daily_workspace_cap_usd": 4.25, "per_run_cap_usd": 0.4})
    token = set_current_slot("eu_main")
    try:
        hub.save_ledger_entry(store, {"run_id": "eu-spend", "connector_id": "x", "status": "COMPLETED", "billing_type": "PAID", "cost_usd": 0.5})
        assert vault.resolve_secret(store, "MONID_API_KEY") == "test-slot-shared-key-123"
        assert mcp_auth.resolve_mcp_token(store, "operator") == "test-slot-shared-token-456"
        assert hub.get_policy(store)["daily_workspace_cap_usd"] == 4.25
    finally:
        reset_current_slot(token)
    assert hub.spend_today_usd(store) >= 0.5
    assert vault.resolve_secret(store, "MONID_API_KEY") == "test-slot-shared-key-123"
    for slot in ("eu_main", "sandbox"):
        token = set_current_slot(slot)
        try:
            slot_path = store.db_path
            assert slot_path == slot_db_path(store.root_db_path, slot) and Path(slot_path).exists()
            assert vault.resolve_secret(store, "MONID_API_KEY") == "test-slot-shared-key-123"
            assert mcp_auth.resolve_mcp_token(store, "operator") == "test-slot-shared-token-456"
        finally:
            reset_current_slot(token)


def test_humanize_dictionary_eliminates_all_raw_backend_enums():
    source_text = "\n".join(p.read_text(encoding="utf-8") for p in (REPO_ROOT / "ad_growth").glob("*.py"))
    act_ano = sorted(set(re.findall(r"\b((?:ACT|ANO)_[A-Z0-9_]+)\b", source_text)))
    required = [
        "ACT_IMMEDIATE_PAUSE", "ACT_BID_UP_5_TO_12_PCT", "ACT_2H_TROUBLESHOOT", "ACT_FORBID_BUDGET_ADD",
        "ANO_SURGE", "ANO_FRONT_LOAD", "ANO_STALL", "ANO_NIGHT_SPIKE", "PASS_PRELIMINARY_SCREEN",
        "HUMAN_FINAL_REVIEW_REQUIRED", "BLOCKED_VETO", "REVISE_REQUIRED", "P0_AFFILIATE_TM_HIJACK",
        "explicit demo baseline", "demo_baseline", "P0_CLICK_FRAUD_SUSPECTED", "WHITELIST_SPARK_SCALE",
        "DETOX_ELIMINATE", "FORBID_PRICE_CUT_USE_GWP", "NEGATIVE_EXACT_BAYES", "HARVEST_EXACT",
        "ROLLBACK_REQUIRED", "PENDING_REVIEW", "GREEN_HEALTHY", "BLOCKED_MAX_COST_ZERO_LOCK",
    ]
    codes = sorted(set(act_ano + required))
    script = r'''
const fs = require("fs"), vm = require("vm");
const ctx = { console, sessionStorage: { getItem() { return null; } }, setTimeout, clearTimeout, setInterval, clearInterval };
vm.runInNewContext(fs.readFileSync("static/ui_craft.js", "utf8") + "\nthis.__h = humanizeCode;", ctx);
const codes = JSON.parse(process.argv[1]);
console.log(JSON.stringify(codes.map(c => [c, ctx.__h(c)])));
'''
    proc = subprocess.run(["node", "-e", script, json.dumps(codes, ensure_ascii=False)], cwd=REPO_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    outputs = json.loads(proc.stdout)
    for code, out in outputs:
        assert re.search(r"[一-鿿]", out), f"{code} not translated: {out}"
        assert not re.search(r"[A-Z][A-Z0-9]*_[A-Z0-9]+", out), f"{code} leaked enum: {out}"
        assert out != code or code == "OK"
    assert len(act_ano) >= 9


def test_index_and_tools_html_enforce_cache_busting_and_no_cache_headers():
    client = TestClient(app_module.app)
    for path in ("/", "/tools", "/login"):
        resp = client.get(path)
        assert resp.status_code == 200
        cache = resp.headers.get("cache-control", "").lower()
        assert "no-cache" in cache and "must-revalidate" in cache
    for name in ("index.html", "tools.html"):
        html = (STATIC / name).read_text(encoding="utf-8")
        refs = re.findall(r'(?:href|src)="(/static/[^"]+\.(?:css|js))(?:\?[^"]*)?"', html)
        assert refs, name
        for ref in refs:
            assert f'{ref}?v=6.0.0rc1' in html, f"{name} missing cache busting for {ref}"
        assert "ui_craft.js" in html if name == "index.html" else "tools.js" in html
    script = (REPO_ROOT / "scripts" / "measure_craft_baseline.py").read_text(encoding="utf-8")
    assert len(script.splitlines()) <= 180 and "/api/v4/workspace-status" in script


def test_zero_undersized_fonts_zero_border_left_and_heading_hierarchy():
    files = sorted(STATIC.glob("*.js")) + sorted(STATIC.glob("*.css")) + sorted(STATIC.glob("*.html"))
    for path in files:
        text = path.read_text(encoding="utf-8")
        for value, unit in re.findall(r"font-size\s*:\s*([0-9.]+)(px|rem)", text):
            px = float(value) * (16.0 if unit == "rem" else 1.0)
            assert px >= 12.0, f"{path.name} has undersized font {value}{unit}"
        assert not re.search(r"border-left\s*:\s*[2-9](?:\.\d+)?px\s+solid", text), path.name
        assert "linear-gradient" not in text and "radial-gradient" not in text or path.name.endswith(".html") is False
    css = (STATIC / "warroom.css").read_text(encoding="utf-8")
    assert "linear-gradient" not in css and "radial-gradient" not in css
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    assert index.count('<button class="nav-link') == 5
    assert len(index.splitlines()) < 1000 and len(css.splitlines()) < 1000 and len((STATIC / "warroom.js").read_text(encoding="utf-8").splitlines()) < 1000
    soup = BeautifulSoup(index, "html.parser")
    levels = [int(h.name[1]) for h in soup.find_all(re.compile(r"^h[1-6]$"))]
    assert levels and levels[0] == 1
    for prev, cur in zip(levels, levels[1:]):
        assert cur <= prev + 1, f"heading skip {prev}->{cur}"
    assert soup.find(id="drawer-title").name == "h2"
    referenced_scripts = {
        Path(tag["src"].split("?")[0]).name
        for page in ("index.html", "tools.html")
        for tag in BeautifulSoup((STATIC / page).read_text(), "html.parser").select("script[src]")
    }
    assert referenced_scripts == {path.name for path in STATIC.glob("*.js")}
    assert "category_blitz.js" in referenced_scripts


def test_sticky_param_bar_hidden_by_default_and_backup_script_covers_all_slots(tmp_path):
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    dock = BeautifulSoup(index, "html.parser").find(id="save-dock")
    assert dock is not None and dock.has_attr("hidden")
    warroom = (STATIC / "warroom.js").read_text(encoding="utf-8")
    assert 'activeView === "config"' in warroom and "dock.hidden" in warroom
    css = (STATIC / "warroom.css").read_text(encoding="utf-8")
    assert "[hidden] { display: none !important; }" in css
    app_dir = tmp_path / "app"
    (app_dir / "deploy").mkdir(parents=True)
    (app_dir / "runtime_data").mkdir()
    shutil.copy(REPO_ROOT / "deploy" / "backup_duckdb.sh", app_dir / "deploy" / "backup_duckdb.sh")
    for name in ("ad_growth.duckdb", "ad_growth__eu_main.duckdb", "ad_growth__sandbox.duckdb"):
        (app_dir / "runtime_data" / name).write_bytes(b"duckdb")
    (app_dir / "runtime_data" / "ad_growth__eu_main.duckdb.wal").write_bytes(b"wal")
    script_text = (REPO_ROOT / "deploy" / "backup_duckdb.sh").read_text(encoding="utf-8")
    assert "ad_growth*.duckdb" in script_text and "wal" in script_text
    backup_dir = tmp_path / "backups"
    proc = subprocess.run(["bash", str(app_dir / "deploy" / "backup_duckdb.sh")], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "BACKUP_DIR": str(backup_dir)})
    assert proc.returncode == 0, proc.stderr
    names = sorted(p.name for p in backup_dir.iterdir())
    assert any(n.startswith("ad_growth_") and n.endswith(".duckdb") for n in names)
    assert any(n.startswith("ad_growth__eu_main_") for n in names)
    assert any(n.startswith("ad_growth__sandbox_") for n in names)
    assert any(n.endswith(".duckdb.wal") for n in names)


def test_ui_craft_contracts_for_slots_banner_progress_drawers_and_trigger_jump():
    index = (STATIC / "index.html").read_text(encoding="utf-8")
    soup = BeautifulSoup(index, "html.parser")
    slot_buttons = soup.select("#workspace-slot-seg .seg-item")
    assert [b.get("data-slot") for b in slot_buttons] == ["na_main", "eu_main", "sandbox"]
    nav_right = soup.select_one(".nav-right")
    assert len(nav_right.find_all(recursive=False)) == 4
    account_menu = soup.find(id="account-menu")
    assert account_menu is not None and account_menu.has_attr("hidden")
    for legacy_id in ("skill-md-btn", "theme-light", "theme-dark", "nav-user-badge", "nav-logout-btn", "header-preset-btn", "cmdk-trigger"):
        assert soup.find(id=legacy_id) is not None, legacy_id
    assert soup.find(id="workspace-banner") is not None and soup.find(id="voc-write-controls") is not None
    craft = (STATIC / "ui_craft.js").read_text(encoding="utf-8")
    for token in ("humanizeCode", "演练沙盒模式", "实测生产数据", "数据已陈旧", "示例演练", "AbortController", "取消", "数据源与样本", "X-ADG-Workspace", "setWorkspaceSlot"):
        assert token in craft, token
    causal = (STATIC / "causal_os.js").read_text(encoding="utf-8")
    assert "直达处置 →" in causal and "jumpFromTriggerHub" in causal
    assert len(craft.splitlines()) <= 330


def test_workspace_status_fast_warm_response_and_mcp_context_slot_propagation(tmp_path, monkeypatch):
    _store_client(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    assert client.get("/api/v4/workspace-status").status_code == 200
    times = []
    for _ in range(5):
        started = time.perf_counter()
        assert client.get("/api/v4/workspace-status").status_code == 200
        times.append((time.perf_counter() - started) * 1000.0)
    assert statistics.median(times) < 15.0, times
    import asyncio
    from ad_growth.mcp_jobs import McpJobRegistry
    registry = McpJobRegistry(max_running=2)
    async def run():
        token = set_current_slot("eu_main")
        try:
            seen = {}
            async def runner():
                seen["slot"] = app_module.store.db_path
                return "ok"
            outcome, result, _job = await registry.run_bounded("probe", "admin", "admin", 2.0, runner)
            return outcome, result, seen.get("slot")
        finally:
            reset_current_slot(token)
    try:
        outcome, result, path = asyncio.run(run())
        assert outcome == "completed" and result == "ok"
        assert path == slot_db_path(app_module.store.root_db_path, "eu_main")
    finally:
        registry.shutdown()
