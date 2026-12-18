"""Step 29 / v6.0.0-rc1: Momcozy 3 real Google Ads verified legal entities + HK/US/CN location cross-verification,
Zhang Guanjia 11 verbatim production URL regression, UTF-16LE Tab Google KP CSV pool & dislocation engine,
normalized-LP 5-funnel dedup, 12-group Google Ads Editor CSV & AD-Agent staging bridge, and 68-tool MCP contract.
"""
from __future__ import annotations

import csv, io, json
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth.brand_guard_v6_rules import scan_v6_fingerprint_chain, triage_serp_ad_zero_click
from ad_growth.kb_bridge import validate_ad_agent_card
from ad_growth.mcp_catalog_meta import TOOL_METADATA, build_public_manifest
from ad_growth.official_payers_v6 import PAYER_TABLE, ensure_official_payers_table, is_verified_official_payer, list_official_payers, upsert_official_payer
from ad_growth.security import SESSION_COOKIE_NAME, create_session_token
from ad_growth.storage import AdGrowthStore
from ad_growth.strategy_delivery_v6 import analyze_dedup_funnel_and_creative_gaps, build_dual_path_strategy_and_12groups, push_strategy_draft_to_ad_agent_staging

ZHANG_GUANJIA_11_RAW_URLS = [
    ("https://uk.momcozy.com/?wgu=310992_1710328_1797586771641_cfc902f1e5&wgexpiry=1829122771&utm_source=webgains_uk&utm_medium=affiliate&siteid=1710328", "Webgains", "1710328", "310992", "310992_1710328_1797586771641_cfc902f1e5", False),
    ("https://es.momcozy.com/products/sacaleches-m5?utm_source=webgains_es&utm_medium=affiliate&wgu=311208_186581_1766012300_c41e09b772&wgexpiry=1781564300&siteid=186581&source=webgains", "Webgains", "186581", "311208", "311208_186581_1766012300_c41e09b772", False),
    ("https://momcozy.com?_ef_transaction_id=58fd5dd2417268f49e7cfe789e11ac0b&utm_source=FOSHO&utm_campaign=38340&utm_medium=affiliate&uid=2254&oid=57&affid=341&a_aid=null&a_bid=0b59f62e", "Fosho", "38340", "36099", "58fd5dd2417268f49e7cfe789e11ac0b", False),
    ("https://momcozy.com/collections/best-sellers?_ef_transaction_id=ef91b036794us02&utm_source=FOSHO&utm_campaign=36794&utm_medium=affiliate&uid=1025&oid=57&affid=36794", "Fosho", "36794", "36099", "ef91b036794us02", False),
    ("https://sea.momcozy.com/products/kleanpal-pro-baby-bottle-washer-replacement-parts?_ef_transaction_id=85e84655cc41c942a9ae92f2f8785974&utm_source=FOSHO&utm_campaign=34614&utm_medium=affiliate&uid=3011&oid=310&affid=67&a_aid=809c7a82&a_bid=c9912997", "Fosho", "34614", "39642", "85e84655cc41c942a9ae92f2f8785974", False),
    ("https://me.momcozy.com/products/nursing-bra?_ef_transaction_id=ef91d037728me04&utm_source=FOSHO&utm_campaign=37728&utm_medium=affiliate&uid=1092&oid=311&affid=37728", "Fosho", "37728", "39656", "ef91d037728me04", False),
    ("https://momcozy.com/products/momcozy-upgraded-breastmilk-storage-bags-app-exclusive?rs_ref=AUZ4spua&utm_source=Recomsale&utm_medium=affiliate&utm_campaign=383223", "Recomsale", "383223", "", "AUZ4spua", False),
    ("https://momcozy.com/products/portable-milk-warmer?rs_ref=VttjOKob&utm_source=Recomsale&utm_medium=affiliate&utm_campaign=367854", "Recomsale", "367854", "", "VttjOKob", False),
    ("https://de.momcozy.com/?utm_source=awin_82541&utm_medium=affiliate&utm_campaign=332633&sv1=affiliate&sv_campaign_id=332633&awc=82541_1797587608_4473d399306c651f09b1e50a8c78b836", "Awin", "332633", "82541", "82541_1797587608_4473d399306c651f09b1e50a8c78b836", False),
    ("https://momcozy.com/pages/offer?awc=75884_1797587787_3f7bb2fc40857a5c9d6932344809ec5c&source=aw&sscid=75884_1797587787_3f7bb2fc40857a5c9d6932344809ec5c&sv1=affiliate&sv_campaign_id=2016491&utm_campaign=2016491&utm_medium=affiliate&utm_source=awin", "Awin", "2016491", "75884", "75884_1797587787_3f7bb2fc40857a5c9d6932344809ec5c", False),
    ("https://au.momcozy.com/?utm_source=impact_au&utm_medium=affiliate&utm_campaign=3429347&utm_content=Online%20Tracking%20Link_3911330&utm_term=UMuSZfzmxxyZTy6T6eX0AzurUkrWImTJMWkzWY0&im_ref=UMuSZfzmxxyZTy6T6eX0AzurUkrWImTJMWkzWY0&irgwc=1&afsrc=1", "Impact", "3429347", "53375", "UMuSZfzmxxyZTy6T6eX0AzurUkrWImTJMWkzWY0", False),
]


@pytest.fixture()
def isolated_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdGrowthStore:
    db_file = tmp_path / "step29_rc1.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    s = AdGrowthStore(str(db_file))
    monkeypatch.setattr(app_module, "store", s)
    monkeypatch.setattr(mcp_server, "store", s, raising=False)
    return s


def test_1_three_official_google_payers_and_location_cross_verification(isolated_store: AdGrowthStore) -> None:
    with duckdb.connect(str(isolated_store.root_db_path)) as con:
        con.execute(f"CREATE TABLE IF NOT EXISTS {PAYER_TABLE} (payer_id VARCHAR PRIMARY KEY, payer_name VARCHAR NOT NULL, platform VARCHAR DEFAULT 'ALL', authorization_type VARCHAR NOT NULL, allowed_domains_json VARCHAR NOT NULL, notes VARCHAR, updated_at TIMESTAMP)")
        con.execute(f"INSERT OR REPLACE INTO {PAYER_TABLE} (payer_id, payer_name, platform, authorization_type, allowed_domains_json, notes) VALUES ('momcozy_official', 'Momcozy Official', 'ALL', 'OFFICIAL_SELF', '[\"momcozy.com\"]', 'legacy')")
    upsert_official_payer({"payer_id": "manual_agency_de", "payer_name": "Berlin Authorized Partner GmbH", "registered_location": "DE", "allowed_domains": ["de.momcozy.com"]}, isolated_store)
    ensure_official_payers_table(isolated_store)
    payers = {p["payer_id"]: p for p in list_official_payers(isolated_store)}
    assert {"payer_hk_lute", "payer_us_root", "payer_cn_sz_root", "manual_agency_de"} <= set(payers)
    assert "momcozy_official" not in payers

    assert is_verified_official_payer("香港路特科技有限公司", domain="uk.momcozy.com", payer_country="香港", store=isolated_store) is True
    assert is_verified_official_payer("Hong Kong Lute Technology Co., Limited", domain="momcozy.com", payer_country="HK", store=isolated_store) is True
    assert is_verified_official_payer("Hong Kong Lute Technology Co., Ltd.", domain="es.momcozy.com", payer_country="中国香港", store=isolated_store) is True
    assert is_verified_official_payer("美国路特创新科技有限公司", domain="momcozy.com", payer_country="美国", store=isolated_store) is True
    assert is_verified_official_payer("ROOT INNOVATION TECHNOLOGY CO.,LTD", domain="momcozy.com", payer_country="US", store=isolated_store) is True
    assert is_verified_official_payer("ROOT INNOVATION TECHNOLOGY CO., LTD.", domain="ca.momcozy.com", payer_country="United States", store=isolated_store) is True
    assert is_verified_official_payer("深圳市路特创新科技有限公司", domain="sea.momcozy.com", payer_country="中国", store=isolated_store) is True
    assert is_verified_official_payer("Shenzhen Root Innovation Technology Co., Ltd.", domain="au.momcozy.com", payer_country="CN", store=isolated_store) is True

    assert is_verified_official_payer("Momcozy Official", domain="momcozy.com", store=isolated_store) is False
    assert is_verified_official_payer("Momcozy Vip Co., Ltd.", domain="momcozy.com", store=isolated_store) is False
    assert is_verified_official_payer("ROOT INNOVATION TECHNOLOGY CO.,LTD", domain="momcozy.com", payer_country="VN", store=isolated_store) is False
    assert is_verified_official_payer("TIAN, YU", domain="momcozy.com", payer_country="CN", store=isolated_store) is False
    res = triage_serp_ad_zero_click(isolated_store, {"market": "US", "keyword": "momcozy", "display_domain": "momcozy.com", "ad_url": "https://momcozy.com/", "verified_payer_name": "TIAN, YU", "payer_country": "CN"})
    assert res["triage_verdict"] == "P0_AD_HIJACKING_DIRECT" and res.get("zero_click_cleared") is not True


@pytest.mark.parametrize(("raw_url", "exp_net", "exp_pub", "exp_sub", "exp_ref", "exp_banner"), ZHANG_GUANJIA_11_RAW_URLS)
def test_2_zhang_guanjia_11_verbatim_production_urls_regression(
    raw_url: str, exp_net: str, exp_pub: str, exp_sub: str, exp_ref: str, exp_banner: bool,
) -> None:
    attr = scan_v6_fingerprint_chain([raw_url])
    assert attr["network"] == exp_net
    assert attr["publisher_id"] == exp_pub
    assert attr["sub_id"] == exp_sub
    assert attr["click_ref"] == exp_ref
    assert attr["banner_misuse_detected"] is exp_banner


def test_3_google_kp_utf16le_tab_and_search_terms_csv_upload(isolated_store: AdGrowthStore) -> None:
    kp_tsv = (
        "Keyword Stats 2026-01-01 to 2026-12-31\n"
        "Currency: USD\n"
        "Keyword\tAvg. monthly searches\tYoY change\tTop of page bid (high range)\tSearches: Jan 2026\tSearches: Jun 2026\tSearches: Nov 2026\n"
        "hellobaby monitor\t41000\t12%\t$1.60\t46000\t28000\t52000\n"
        "eufy baby monitor\t18000\t35%\t$1.95\t21000\t14000\t25000\n"
        "eufy spaceview monitor\t6800\t-56%\t$1.75\t7200\t5100\t7900\n"
        "eufy e21 vs momcozy\t2900\t68%\t$2.05\t3100\t2100\t3800\n"
        "dual mode video baby monitor\t22000\t18%\t$1.85\t25000\t16000\t29000\n"
    ).encode("utf-16-le")
    st_csv = "Search term report\nSearch term,Impressions,YoY change\nmomcozy camera,4800,+81%\nmomcozy bm04,950,+12%\n".encode("utf-8-sig")

    with TestClient(app_module.app) as client:
        resp = client.post(
            "/api/v6/keyword-pool/upload-csv",
            data={"category_id": "baby_monitor_bm04"},
            files={
                "kp_file": ("Google_KP_BM04.csv", kp_tsv, "text/csv"),
                "search_terms_file": ("search_terms.csv", st_csv, "text/csv"),
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["kp_word_count"] == 5 and body["own_search_term_count"] == 2
        s = body["summary"]
        assert s["data_source_mode"] == "uploaded_csv_pool"
        assert s["seasonality"]["peak_trough_ratio"] > 1.4
        assert any(r["brand_name"] == "HelloBaby" for r in s["dislocation_matrix"])
        assert any("spaceview" in r["model"].lower() and r["yoy_change_pct"] == -56.0 for r in s["legacy_collapse_pool"])
        assert s["comparison_vs_terms"][0]["keyword"] == "eufy e21 vs momcozy"
        assert s["own_term_migration"]["rising_entry_term"] == "momcozy camera"


def test_4_bm04_demo_sandbox_stitch_083_benchmark_contract(isolated_store: AdGrowthStore) -> None:
    with TestClient(app_module.app) as client:
        bm = client.get("/api/v6/keyword-pool/summary?category_id=baby_monitor_bm04").json()
        assert bm["kp_word_count"] == 1887 and bm["own_search_term_count"] == 1359
        assert bm["seasonality"]["peak_trough_ratio"] == 1.68 and bm["brand_keyword_share_pct"] == 58.4
        brands = {r["brand_name"]: r for r in bm["dislocation_matrix"]}
        assert brands["HelloBaby"]["meta_active_ads"] == 0 and brands["VTech"]["meta_active_ads"] == 0
        assert brands["eufy Baby"]["meta_active_ads"] == 92 and brands["Nanit"]["meta_active_ads"] == 115
        assert "momcozy camera (+81%)" in bm["own_term_migration"]["note"]
        pump = client.get("/api/v6/keyword-pool/summary?category_id=pump_core").json()
        assert pump["category_id"] == "pump_core" and pump["kp_word_count"] == 2140


def test_5_lp_dedup_80pct_cost_savings_and_5_funnel_4d_tagging(isolated_store: AdGrowthStore) -> None:
    base_urls = [
        "https://eufy.com/products/eufy-e21-monitor",
        "https://nanit.com/blogs/parent-stories/why-pro-camera",
        "https://babylist.com/hello-baby/best-5-video-monitors-compare",
        "https://owletcare.com/pages/nursery-monitor-finder-quiz",
        "https://amazon.com/collections/baby-registry-deals",
    ]
    lp_rows = [{"landing_page_url": f"{base_urls[i % 5]}?utm_source=meta&utm_campaign=c{i}&fbclid=fb_{i}", "headline": "Smart monitor"} for i in range(25)]
    res = analyze_dedup_funnel_and_creative_gaps(isolated_store, category_id="baby_monitor_bm04", lp_rows=lp_rows)
    assert res["raw_ad_count"] == 25 and res["unique_lp_count"] == 5 and res["dedup_cost_saved_pct"] == 80.0
    by_type = {f["funnel_type"]: f["count"] for f in res["funnel_distribution"]}
    assert by_type == {"PDP": 1, "ADVERTORIAL": 1, "LISTICLE": 1, "QUIZ": 1, "COLLECTION": 1}
    assert res["traffic_routing_audit"] == {"dtc_share_pct": 80.0, "amazon_share_pct": 20.0}


def test_6_own_creative_selling_point_gap_audit(isolated_store: AdGrowthStore) -> None:
    default_gap = analyze_dedup_funnel_and_creative_gaps(isolated_store, category_id="baby_monitor_bm04")["own_creative_gap"]
    assert default_gap["missing_selling_points"] == ["20人共享", "智能安全区检测"]
    closed_gap = analyze_dedup_funnel_and_creative_gaps(
        isolated_store,
        category_id="baby_monitor_bm04",
        own_creatives=["5 inch 1080P dual mode monitor with no monthly fee, 20-user family share and smart safety zone alert"],
    )["own_creative_gap"]
    assert closed_gap["missing_selling_points"] == []


def test_7_dual_path_strategy_and_3_duration_compliant_storyboards(isolated_store: AdGrowthStore) -> None:
    plan = build_dual_path_strategy_and_12groups(isolated_store, category_id="baby_monitor_bm04")
    assert plan["dual_paths"]["route_a"]["group_count"] == 6 and plan["dual_paths"]["route_b"]["group_count"] == 6
    assert [s["duration"] for s in plan["storyboards"]] == ["6s", "15s", "30s"]
    assert all(s["compliance_passed"] is True for s in plan["storyboards"])


def test_8_12group_google_ads_editor_csv_export_and_negative_wall(isolated_store: AdGrowthStore) -> None:
    with TestClient(app_module.app) as client:
        resp = client.get("/api/v6/strategy-delivery/export-12groups-csv?category_id=baby_monitor_bm04")
        assert resp.status_code == 200 and resp.content.startswith(b"\xef\xbb\xbf")
        rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
        assert list(rows[0].keys()) == ["Campaign", "Ad Group", "Keyword", "Criterion Type", "Suggested Max CPC", "Target Funnel LP", "Strategy Guardrail"]
        groups = sorted({r["Ad Group"] for r in rows})
        assert len(groups) == 12
        g04 = [r for r in rows if r["Ad Group"].startswith("04 ")]
        assert all("compare" in r["Target Funnel LP"] for r in g04)
        g12 = {r["Keyword"].lower(): r for r in rows if r["Ad Group"].startswith("12 ")}
        for must_neg in ("prevent sids", "medical grade", "hsa", "fsa", "breathing", "oxygen", "owlet sock"):
            assert must_neg in g12 and g12[must_neg]["Criterion Type"].startswith("Negative")
        assert "BM08" in g12["breathing"]["Strategy Guardrail"]


def test_9_workspace_slot_isolation_on_pool_upload_and_12group_csv(isolated_store: AdGrowthStore) -> None:
    na_kp = "Keyword,Avg. monthly searches,Top of page bid (high range)\narlo baby vs momcozy,3100,$2.25\n".encode("utf-8")
    with TestClient(app_module.app) as client:
        up = client.post("/api/v6/keyword-pool/upload-csv", headers={"X-ADG-Workspace": "na_main"}, data={"category_id": "baby_monitor_bm04"}, files={"kp_file": ("na.csv", na_kp, "text/csv")})
        assert up.status_code == 200
        na_csv = client.get("/api/v6/strategy-delivery/export-12groups-csv?category_id=baby_monitor_bm04&workspace=na_main")
        sb_csv = client.get("/api/v6/strategy-delivery/export-12groups-csv?category_id=baby_monitor_bm04&workspace=sandbox")
        assert na_csv.headers["X-ADG-Workspace"] == "na_main" and "arlo baby vs momcozy" in na_csv.content.decode("utf-8-sig")
        assert sb_csv.headers["X-ADG-Workspace"] == "sandbox" and "arlo baby vs momcozy" not in sb_csv.content.decode("utf-8-sig")


def test_10_push_strategy_draft_to_ad_agent_staging_and_cards_guardrail(isolated_store: AdGrowthStore, tmp_path: Path) -> None:
    staging_target = tmp_path / "staging" / "ad-growth"
    res = push_strategy_draft_to_ad_agent_staging(isolated_store, category_id="baby_monitor_bm04", staging_dir=str(staging_target))
    assert res["status"] == "staged_for_review" and res["kb_audit_passed"] is True
    md_file = Path(res["staged_markdown_path"])
    assert md_file.exists() and validate_ad_agent_card(md_file.read_text(encoding="utf-8"))["passed"] is True
    with pytest.raises(ValueError, match="cards"):
        push_strategy_draft_to_ad_agent_staging(isolated_store, staging_dir=str(tmp_path / "cards" / "illegal"))
    with TestClient(app_module.app) as client:
        bad = client.post("/api/v6/strategy-delivery/push-ad-agent", json={"category_id": "baby_monitor_bm04", "staging_subdir": "cards/direct"})
        assert bad.status_code == 400


def test_11_rbac_guest_readonly_on_keyword_pool_and_strategy_writes(isolated_store: AdGrowthStore, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "step29-rc1-session-secret-long-key-2026")
    guest_tok = create_session_token({"username": "guest1", "role": "guest", "label": "Guest"})
    with TestClient(app_module.app) as client:
        client.cookies.set(SESSION_COOKIE_NAME, guest_tok)
        assert client.get("/api/v6/keyword-pool/summary?category_id=baby_monitor_bm04").status_code == 200
        assert client.get("/api/v6/strategy-delivery/export-12groups-csv?category_id=baby_monitor_bm04").status_code == 200
        assert client.post("/api/v6/keyword-pool/reset", json={"category_id": "baby_monitor_bm04"}).status_code == 403
        assert client.post("/api/v6/strategy-delivery/push-ad-agent", json={"category_id": "baby_monitor_bm04", "dry_run": True}).status_code == 403


def test_12_68_emg_mcp_tools_annotations_and_stitch_083_static_contract(isolated_store: AdGrowthStore) -> None:
    tools = mcp_server.mcp._tool_manager._tools
    assert len(tools) == len(TOOL_METADATA) == build_public_manifest()["tool_count"] == 68
    for name in ("analyze_category_search_pool_and_dislocation", "export_category_12group_wordlist_and_strategy"):
        ann = tools[name].annotations
        assert all(isinstance(getattr(ann, k), bool) for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"))
    with TestClient(app_module.app) as client:
        r1 = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "analyze_category_search_pool_and_dislocation", "arguments": {"category_id": "baby_monitor_bm04"}}})
        assert json.loads(r1.json()["result"]["content"][0]["text"])["kp_word_count"] == 1887
        r2 = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "export_category_12group_wordlist_and_strategy", "arguments": {"action": "summary", "category_id": "baby_monitor_bm04"}}})
        assert json.loads(r2.json()["result"]["content"][0]["text"])["wordlist_group_count"] == 12
        html = client.get("/").text
        assert html.count("<script") == 15 and "词池与策略交付舱" in html
