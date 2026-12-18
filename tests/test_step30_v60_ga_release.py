"""Step 30 / v6.0.0 GA Final Release Acceptance Suite (12 hardcore tests):
- Formal 6.0.0 version & ?v=6.0.0 static fingerprints (15 external scripts locked)
- 68 EMG-MCP tools & 15 HEAVY_ASYNC_TOOLS locked
- Dynamic APP_PUBLIC_ORIGIN (https://know.luteos.com/mcp) & /login + /tools parity
- 01 Trigger Hub & A4 Executive Weekly Snapshot v6 three-axis convergence (zero raw enum leakage)
- patrol_v6.py host-side tiered CLI: dry-run $0, expired cache purge, $220 monthly cap, exit codes 0/1/2
- deploy/rollout_know_luteos_v60.sh bash syntax & missing/mismatched ADG_RELEASE_SHA hard rejection gates
"""
from __future__ import annotations

import datetime as dt, importlib, json, os, re, subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
import patrol_v6
from ad_growth import __version__, data_hub_store as hub, mcp_catalog_meta, mcp_http_router, skill_protocol
from ad_growth.brand_guard_cases import ingest_ad_observation_to_case, transition_brand_case
from ad_growth.config import settings
from ad_growth.creative_velocity import ingest_competitor_ad_snapshots
from ad_growth.report_exporter import build_weekly_executive_snapshot
from ad_growth.storage import AdGrowthStore
from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub
from ad_growth.v6_cockpit_bridge import render_v6_executive_report_section_html, summarize_v6_three_axes

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_ENUM_RX = re.compile(r"\b[A-Z]{2,}_[A-Z0-9_]{2,}\b")


@pytest.fixture()
def isolated_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdGrowthStore:
    db_file = tmp_path / "step30_v60_ga.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    monkeypatch.setenv("DATA_HUB_CACHE_DIR", str(tmp_path / "md_cache"))
    s = AdGrowthStore(str(db_file))
    monkeypatch.setattr(app_module, "store", s)
    monkeypatch.setattr(mcp_server, "store", s, raising=False)
    return s


def test_1_v600_ga_version_and_15_scripts_fingerprint_contract(isolated_store: AdGrowthStore) -> None:
    assert __version__ == "6.0.0"
    assert 'version = "6.0.0"' in (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    with TestClient(app_module.app) as client:
        hz = client.get("/healthz").json()
        assert hz["status"] == "ok" and hz["version"] == "6.0.0"
        index_html = client.get("/").text
        assert index_html.count("<script") == 15
        assert "?v=6.0.0" in index_html and "?v=6.0.0rc1" not in index_html and "?v=6.0.0b1" not in index_html
        tools_html = client.get("/tools").text
        assert "v6.0.0" in tools_html and "?v=6.0.0" in tools_html and "已选 0 / 68 工具" in tools_html
        login_html = client.get("/login").text
        assert "v6.0.0" in login_html and "68 EMG-MCP Tools" in login_html and "text-transform: uppercase" not in login_html


def test_2_68_emg_mcp_tools_and_15_heavy_async_tools_locked(isolated_store: AdGrowthStore) -> None:
    tools = mcp_server.mcp._tool_manager._tools
    manifest = mcp_catalog_meta.build_public_manifest()
    assert len(tools) == len(mcp_catalog_meta.TOOL_METADATA) == manifest["tool_count"] == 68
    assert len(mcp_catalog_meta.HEAVY_ASYNC_TOOLS) == manifest["heavy_tool_count"] == 15
    assert len(manifest["async_job_tools"]["heavy_tools"]) == 15


def test_3_dynamic_app_public_origin_know_luteos_and_domain_separation(isolated_store: AdGrowthStore, monkeypatch: pytest.MonkeyPatch) -> None:
    modules = (mcp_catalog_meta, mcp_http_router, skill_protocol)
    monkeypatch.setenv("APP_PUBLIC_ORIGIN", "https://know.luteos.com")
    monkeypatch.setattr(settings, "app_public_origin", "https://know.luteos.com")
    for mod in modules:
        importlib.reload(mod)
    try:
        manifest = mcp_catalog_meta.build_public_manifest()
        assert manifest["app_public_origin"] == "https://know.luteos.com"
        assert manifest["origin_explicitly_configured"] is True
        assert manifest["canonical_mcp_url"] == "https://know.luteos.com/mcp"
        assert "https://know.luteos.com/mcp" in manifest["domain_separation"]
        assert "https://ad.sagegogo.com/mcp/" in manifest["domain_separation"]
        skill_md = skill_protocol.render_skill_md(isolated_store)
        assert "https://know.luteos.com/mcp" in skill_md and "mcp_tools_count: 68" in skill_md
    finally:
        monkeypatch.undo()
        for mod in modules:
            importlib.reload(mod)
    mcp_js = (REPO_ROOT / "static" / "mcp_hub.js").read_text(encoding="utf-8")
    assert "resolveEffectivePublicOrigin" in mcp_js and "window.location?.origin" in mcp_js


def test_4_v6_cockpit_bridge_three_axes_summary_and_category_linkage(isolated_store: AdGrowthStore) -> None:
    bm = summarize_v6_three_axes(isolated_store, category_id="baby_monitor_bm04")
    assert bm["official_payers_verified_count"] == 3
    assert len(bm["axes"]) == 3
    routes = {ax["axis_id"]: ax["route"] for ax in bm["axes"]}
    assert routes["brand_guard_v6"]["panel_id"] == "sub-02-brandguard"
    assert routes["velocity_launch_v6"]["panel_id"] == "sub-03-velocity"
    assert routes["keyword_strategy_v6"]["panel_id"] == "sub-03-pool"
    pump = summarize_v6_three_axes(isolated_store, category_id="pump_core")
    assert pump["category_id"] == "pump_core" and pump["axes"][1]["title"] != bm["axes"][1]["title"]


def test_5_trigger_hub_integrates_v6_three_axes_with_zero_raw_enum_leakage(isolated_store: AdGrowthStore) -> None:
    hub_out = synthesize_cross_domain_trigger_hub(isolated_store)
    assert hub_out["engine_count"] == 10
    assert "v6_cockpit" in hub_out and len(hub_out["v6_cockpit"]["axes"]) == 3
    v6_incidents = [inc for inc in hub_out["incidents"] if (inc.get("details") or {}).get("v6_axis")]
    assert len(v6_incidents) == 3
    for inc in v6_incidents:
        blob = " ".join([inc["root_cause"], inc["title"], *inc["evidence_items"], *inc["actions"]])
        assert not RAW_ENUM_RX.search(blob), f"Raw enum leaked in v6 Trigger Hub incident: {blob}"
        assert inc["details"]["route"]["panel_id"] in {"sub-02-brandguard", "sub-03-velocity", "sub-03-pool"}


def test_6_executive_weekly_report_embeds_v6_strategic_chapter_zero_raw_enums(isolated_store: AdGrowthStore) -> None:
    sec_html = render_v6_executive_report_section_html(isolated_store, category_id="baby_monitor_bm04")
    stripped_text = re.sub(r"<[^>]+>", " ", sec_html)
    assert "v6.0 三大主轴战略攻防专章" in stripped_text and "已认证路特官方法人：3 家" in stripped_text
    assert not RAW_ENUM_RX.search(stripped_text), f"Raw enum leaked in v6 report section: {stripped_text}"
    bundle = build_weekly_executive_snapshot(store=isolated_store)
    assert 'id="sec-v6-three-axes"' in bundle["html"] and "Momcozy AD-Growth v6.0.0" in bundle["html"]


def test_7_patrol_v6_tiered_dry_run_zero_cost_and_expired_cache_purge(isolated_store: AdGrowthStore) -> None:
    put = hub.cache_put(isolated_store, "patrol:stale:test", "# old markdown", "exa_search", ttl_days=7)
    old_ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=10)).isoformat()
    with hub._hub_conn(isolated_store) as con:
        con.execute(f"UPDATE {hub.CACHE_TABLE} SET created_at=? WHERE cache_key=?", [old_ts, put["cache_key"]])
    code = patrol_v6.main(["--job", "full-v6", "--tier", "T1_CORE", "--category", "ALL", "--workspace", "sandbox", "--dry-run"], store=isolated_store)
    assert code == 0
    assert hub.spend_today_usd(isolated_store) == 0.0
    assert not Path(put["md_path"]).exists()


def test_8_patrol_v6_exit_codes_0_1_2_contract(isolated_store: AdGrowthStore, tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as bad_arg:
        patrol_v6.main(["--job", "nonexistent-job"], store=isolated_store)
    assert bad_arg.value.code == 1

    # Demo benchmark has active P0 brand hijack & >50% surge -> --fail-on-p0 returns exit code 2
    out_p0 = tmp_path / "patrol_p0.json"
    code_p0 = patrol_v6.main(["--job", "full-v6", "--tier", "T0_US_NIGHT", "--dry-run", "--fail-on-p0", "--json-out", str(out_p0)], store=isolated_store)
    assert code_p0 == 2
    p0_data = json.loads(out_p0.read_text(encoding="utf-8"))
    assert p0_data["p0_detected"] is True and p0_data["exit_code"] == 2

    # Clean persisted snapshot without P0 alerts -> --fail-on-p0 returns exit code 0
    ingest_competitor_ad_snapshots(
        isolated_store,
        [
            {"period_key": "2026-W50", "brand_name": "eufy Baby", "ad_id": "E1", "landing_page_url": "https://eufy.com/products/e21", "headline": "Steady monitor"},
            {"period_key": "2026-W51", "brand_name": "eufy Baby", "ad_id": "E1", "landing_page_url": "https://eufy.com/products/e21", "headline": "Steady monitor"},
            {"period_key": "2026-W51", "brand_name": "Momcozy", "ad_id": "M1", "landing_page_url": "https://momcozy.com/products/bm04", "headline": "Momcozy BM04"},
        ],
        category_id="baby_monitor_bm04",
        replace_category=True,
    )
    code_clean = patrol_v6.main(["--job", "velocity-launch", "--category", "baby_monitor_bm04", "--dry-run", "--fail-on-p0"], store=isolated_store)
    assert code_clean == 0


def test_9_patrol_v6_monthly_220_hard_cap_and_zero_lock_circuit_breaker(isolated_store: AdGrowthStore) -> None:
    hub.update_policy(isolated_store, {"max_cost_zero_lock": True})
    _, z_payload = pytest.importorskip("asyncio").run(
        patrol_v6.run_patrol_v6(job="brand-guard-9m", tier="T0_US_NIGHT", max_run_usd=0.25, dry_run=False, store=isolated_store)
    )
    assert z_payload["status"] == "BLOCKED_MAX_COST_ZERO_LOCK" and z_payload["budget_guard"]["allow_live_spend"] is False

    hub.update_policy(isolated_store, {"max_cost_zero_lock": False, "monthly_workspace_cap_usd": 220.0})
    hub.save_ledger_entry(isolated_store, {"run_id": "cap_fill", "connector_id": "monid_serp", "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": 220.0})
    code_cap, cap_payload = pytest.importorskip("asyncio").run(
        patrol_v6.run_patrol_v6(job="full-v6", tier="ALL", max_run_usd=0.35, dry_run=False, fail_on_p0=True, store=isolated_store)
    )
    assert cap_payload["status"] == "BLOCKED_MONTHLY_BUDGET_CAP" and code_cap == 0


def test_10_rollout_know_luteos_v60_bash_syntax_and_missing_sha_rejection() -> None:
    script = REPO_ROOT / "deploy" / "rollout_know_luteos_v60.sh"
    assert script.exists() and os.access(script, os.X_OK)
    for sh_file in (REPO_ROOT / "deploy").glob("*.sh"):
        assert subprocess.run(["bash", "-n", str(sh_file)], check=False).returncode == 0
    missing = subprocess.run(["bash", str(script)], env={k: v for k, v in os.environ.items() if k != "ADG_RELEASE_SHA"}, capture_output=True, text=True)
    assert missing.returncode == 2 and "ADG_RELEASE_SHA" in missing.stderr
    short = subprocess.run(["bash", str(script)], env={**os.environ, "ADG_RELEASE_SHA": "abc123"}, capture_output=True, text=True)
    assert short.returncode == 2 and "40" in short.stderr


def test_11_rollout_know_luteos_v60_rejects_mismatched_sha_and_shared_project() -> None:
    script = REPO_ROOT / "deploy" / "rollout_know_luteos_v60.sh"
    bad_proj = subprocess.run(
        ["bash", str(script), "--no-fetch"],
        env={**os.environ, "ADG_RELEASE_SHA": "f" * 40, "COMPOSE_PROJECT_NAME": "shared-nginx-gateway"},
        capture_output=True, text=True,
    )
    assert bad_proj.returncode == 1 and "ad-growth-" in bad_proj.stderr

    head_sha = subprocess.check_output(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], text=True).strip()
    wrong_sha = ("0" if head_sha[0] != "0" else "1") + head_sha[1:]
    mismatch = subprocess.run(
        ["bash", str(script), "--no-fetch"],
        env={**os.environ, "ADG_RELEASE_SHA": wrong_sha, "COMPOSE_PROJECT_NAME": "ad-growth-know"},
        capture_output=True, text=True,
    )
    assert mismatch.returncode == 1 and ("ADG_RELEASE_SHA" in mismatch.stderr or "未提交改动" in mismatch.stderr)


def test_12_compose_and_runbook_isolation_contracts() -> None:
    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    iso_compose = (REPO_ROOT / "deploy" / "docker-compose.isolated.yml").read_text(encoding="utf-8")
    runbook = (REPO_ROOT / "docs" / "V6_RELEASE_RUNBOOK.md").read_text(encoding="utf-8")
    assert "momcozy-ad-growth:6.0.0" in compose
    assert "${ADG_BIND_IP:-127.0.0.1}:${ADG_HOST_PORT:-18100}:8000" in iso_compose
    assert "https://know.luteos.com" in runbook and "patrol_v6.py" in runbook and "李睦" in runbook and "张观佳" in runbook
