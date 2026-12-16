"""Step 22 / v4.8 scan evidence honesty, verdict integrity, CSV export, and batch-isolation tests."""
import asyncio, hashlib, json, urllib.parse
from pathlib import Path
import pytest
from ad_growth import data_router as dr, data_hub_store as hub, provider_clients as pc
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def store(tmp_path):
    return AdGrowthStore(str(tmp_path / "v48.duckdb"))



def test_trigger_hub_brand_guard_collector_ignores_builtin_sample_but_folds_persisted_incidents(tmp_path):
    from ad_growth.storage import AdGrowthStore
    from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub
    from ad_growth.brand_aff_service import scan_brand_guard

    store = AdGrowthStore(str(tmp_path / "trigger-v48.duckdb"))
    empty = synthesize_cross_domain_trigger_hub(store)
    assert "brand_guard" in empty["scanned_engines"]
    assert not any(x["root_cause"].startswith("RC_BRAND_") for x in empty["incidents"])
    csv_text = "keyword,market,position,ad_url,display_url,title,description\nmomcozy m9,US,1,https://pxf.io/c/482910/123/456?irclickid=abc,www.momcozy.com,Momcozy M9,Official sale\n"
    asyncio.run(scan_brand_guard(store, csv_text=csv_text))
    folded = synthesize_cross_domain_trigger_hub(store)
    brand = [x for x in folded["incidents"] if "brand_guard" in x.get("source_engines", [])]
    assert brand
    assert brand[0]["severity"] == "P0"
    assert "482910" in json.dumps(brand[0], ensure_ascii=False)


def test_amazon_lookalike_suffix_domain_is_not_treated_as_official_store():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad

    row = {
        "keyword": "momcozy", "market": "US", "position": 1,
        "ad_url": "https://amazon.com.momcozyvip.shop/stores/momcozy",
        "display_url": "amazon.com.momcozyvip.shop", "title": "Momcozy official", "description": "sale",
    }
    incident = evaluate_brand_ad(row)
    assert incident["verdict"] != "PASS_OFFICIAL_OR_AUTHORIZED"
    assert incident["whitelist_kind"] == ""
    assert incident["verdict"] == "P0_COPYCAT_PHISHING"


def test_csv_upload_reads_at_most_cap_plus_one_byte_before_rejecting():
    from ad_growth.brand_aff_router import _read_csv_upload, MAX_INLINE_CSV_BYTES

    class TrackingUpload:
        filename = "oversized.csv"

        def __init__(self):
            self.requested = []

        async def read(self, size=-1):
            self.requested.append(size)
            return b"x" * (MAX_INLINE_CSV_BYTES + 1)

    upload = TrackingUpload()
    with pytest.raises(Exception) as excinfo:
        asyncio.run(_read_csv_upload(upload, "Brand Guard"))
    assert getattr(excinfo.value, "status_code", None) == 413
    assert upload.requested == [MAX_INLINE_CSV_BYTES + 1]


def test_brand_scan_excludes_rows_not_normalized_as_paid_serp_evidence(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {
            "status": "COMPLETED", "provider_mode": "monid_generic_serp", "charged_data_api_cost_usd": 0.00015,
            "cost_receipt": {"calls": 1}, "waterfall_trace": [],
            "rows": [{"position": 1, "title": "organic row", "description": "not paid evidence", "url": "https://eufy.com", "display_url": "eufy.com"}],
        }

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", persist=False))
    assert result["incidents"] == []
    assert result["paid_coverage"]["paid_items"] == 0


def test_brand_evidence_csv_neutralizes_spreadsheet_formula_injection():
    import csv
    import io
    from ad_growth.brand_aff_exports import brand_evidence_csv_text

    text = brand_evidence_csv_text([{
        "evidence_id": "BG-X", "keyword": "=HYPERLINK(\"https://evil.example\")", "market": "US", "position": 1,
        "verdict": "P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW", "final_domain": "evil.example", "final_url": "https://evil.example",
        "est_monthly_commission_bleed_usd": 0, "title": "+cmd", "description": "@evil", "enforcement_document": "", "fingerprint": {},
    }])
    row = next(csv.DictReader(io.StringIO(text)))
    assert row["keyword"].startswith("'=")
    assert row["title"].startswith("'+")
    assert row["description"].startswith("'@")


def test_csv_row_limit_is_rejected_instead_of_truncated(store, monkeypatch):
    import pytest
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_bidding_guard as guard

    monkeypatch.setattr(guard, "MAX_CSV_ROWS", 1)
    csv_text = "\n".join([
        "keyword,market,position,ad_url,display_url,title,description",
        "momcozy,US,1,https://momcozy.com,momcozy.com,t,d",
        "momcozy m9,US,1,https://momcozy.com/m9,momcozy.com,t,d",
    ])
    with pytest.raises(ValueError, match="row_limit"):
        asyncio.run(scan_brand_guard(store, csv_text=csv_text, persist=False))


def test_summary_contract_keys_include_cache_hit_and_normalization_warnings(store):
    from ad_growth.brand_aff_service import brand_guard_summary, competitor_aff_summary

    brand = brand_guard_summary(store)
    aff = competitor_aff_summary(store)
    for payload in (brand, aff):
        assert "cache_hit" in payload
        assert "normalization_warnings" in payload
        assert "cost_receipt" in payload and "waterfall_trace" in payload
    assert brand["paid_coverage"]["is_complete_paid_serp_coverage"] is False


def test_scan_max_cost_rejects_negative_nan_and_infinity(store):
    import pytest
    from ad_growth.brand_aff_service import scan_brand_guard, scan_competitor_aff

    for bad in (-0.1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="max_cost_usd"):
            asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=bad, persist=False))
        with pytest.raises(ValueError, match="max_cost_usd"):
            asyncio.run(scan_competitor_aff(store, market="NA", max_cost_usd=bad, refresh=True, persist=False))


def test_brand_scan_does_not_treat_missing_paid_coverage_as_successful_coverage(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "litescrape_paid_direct", "charged_data_api_cost_usd": 0.00015, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": [], "empty_success": True, "provider_paid_coverage": False}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", persist=False))
    assert result["data_source_mode"] == "live_provider"
    assert result["paid_coverage"]["is_complete_paid_serp_coverage"] is False


def test_brand_scan_surfaces_network_uncloak_truncation_warning(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc
    rows = [{"serp_item_type": "paid", "position": 1, "title": "ad", "description": "ad", "ad_url": f"https://tracker.example/{i}", "display_url": "momcozy.com"} for i in range(21)]
    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "litescrape_paid_direct", "charged_data_api_cost_usd": 0.00015, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": rows, "provider_paid_coverage": True}
    calls = []
    async def fake_uncloak(url, *, allow_network=False):
        calls.append(url)
        return {"fingerprint": {}, "final_url": url}
    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    monkeypatch.setattr(svc, "uncloak_redirect_chain", fake_uncloak)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", allow_network=True, persist=False))
    assert len(calls) == 20
    assert any("network_uncloak_truncated=20_of_21" in item for item in result["normalization_warnings"])


def test_amazon_lookalike_path_is_not_treated_as_official_storefront():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad

    row = {"keyword": "momcozy", "market": "US", "position": 1, "ad_url": "https://www.amazon.com/momcozyvip", "display_url": "amazon.com", "title": "Momcozy sale", "description": "shop"}
    incident = evaluate_brand_ad(row)
    assert incident["whitelist_kind"] != "AMAZON_OFFICIAL_STORE"
    assert incident["verdict"] == "P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW"


def test_brand_csv_rows_explicitly_marked_organic_are_not_enforcement_evidence(store):
    import pytest
    from ad_growth.brand_aff_service import scan_brand_guard

    csv_text = "keyword,market,position,ad_url,display_url,title,description,serp_item_type\nmomcozy,US,1,https://eufy.com/x,eufy.com,Organic result,Not an ad,organic\n"
    with pytest.raises(ValueError, match="serp_item_type=paid"):
        asyncio.run(scan_brand_guard(store, csv_text=csv_text, persist=False))


def test_brand_evidence_csv_neutralizes_whitespace_padded_formula_injection():
    from ad_growth.brand_aff_exports import brand_evidence_csv_text

    text = brand_evidence_csv_text([{"evidence_id": "E1", "keyword": "momcozy", "market": "US", "position": 1, "verdict": "P0_COPYCAT_PHISHING", "final_domain": "bad.example", "final_url": "https://bad.example", "title": "  =HYPERLINK(\"https://evil.example\")", "description": "x", "fingerprint": {}}])
    assert "'  =HYPERLINK" in text
    evidence = brand_evidence_csv_text([{"evidence_id": "E2", "keyword": "momcozy", "market": "US", "position": 0, "verdict": "P0_AFFILIATE_TM_HIJACK", "final_domain": "momcozy.com", "final_url": "https://momcozy.com", "ad_url": "https://tracker.example/go", "display_url": "momcozy.com", "est_monthly_commission_bleed_usd": 0.0, "fingerprint": {"network": "Impact", "matched_param": "irclickid"}, "uncloak_result": {"hops": [{"url": "https://tracker.example/go", "status": 302}]}}])
    import csv, io
    parsed = next(csv.DictReader(io.StringIO(evidence)))
    assert parsed["ad_url"] == "https://tracker.example/go" and parsed["matched_param"] == "irclickid"
    assert json.loads(parsed["hop_chain_json"])[0]["status"] == 302 and parsed["position"] == "0" and parsed["est_monthly_commission_bleed_usd"] == "0.0"


def test_copycat_detection_catches_brand_abusing_subdomain_before_registrable_domain():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad

    incident = evaluate_brand_ad({"keyword": "momcozy", "market": "US", "position": 1, "title": "Momcozy official", "description": "sale", "display_url": "momcozy.com.evil-example.shop", "ad_url": "https://momcozy.com.evil-example.shop/checkout"})
    assert incident["final_domain"] == "evil-example.shop"
    assert incident["verdict"] == "P0_COPYCAT_PHISHING"
    for lookalike in ("mom-cozy.shop", "momczy.shop", "momcoze.shop", "m0mcozy.shop"):
        assert evaluate_brand_ad({"keyword": "momcozy", "market": "US", "position": 1, "title": "Momcozy official", "description": "sale", "display_url": lookalike, "ad_url": "https://" + lookalike})["verdict"] == "P0_COPYCAT_PHISHING"


def test_inline_csv_text_accepts_utf8_bom_without_false_missing_column_error(store):
    from ad_growth.brand_aff_service import scan_brand_guard

    csv_text = "\ufeffkeyword,market,position,ad_url,display_url,title,description\nmomcozy,US,1,https://momcozy.com/m9,momcozy.com,Momcozy M9,Official\n"
    result = asyncio.run(scan_brand_guard(store, market="US", csv_text=csv_text, persist=False))
    assert result["status"] == "OK"
    assert result["incidents"][0]["keyword"] == "momcozy"


def test_brand_guard_does_not_pass_display_only_official_claim_without_destination_url():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad

    incident = evaluate_brand_ad({"keyword": "momcozy", "market": "US", "position": 1, "title": "Momcozy official", "description": "Official store", "display_url": "www.momcozy.com", "ad_url": ""})
    assert incident["whitelist_kind"]
    assert incident["verdict"] == "P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW"


def test_brand_scan_explicit_replay_or_missing_key_states_honest_scan_error(store, monkeypatch):
    import ad_growth.brand_aff_service as svc

    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: False)
    missing = asyncio.run(svc.scan_brand_guard(store, market="US", max_cost_usd=0.01, provider="litescrape", persist=False))
    assert missing["data_source_mode"] == "deterministic_replay"
    assert any(row.get("status") == "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY" for row in missing["scan_errors"])

    zero = asyncio.run(svc.scan_brand_guard(store, market="US", max_cost_usd=0.0, provider="auto", persist=False))
    assert zero["data_source_mode"] == "deterministic_replay"
    assert zero["status"] == "OK"
    assert any(row.get("status") == "PAID_SERP_SKIPPED_MAX_COST_ZERO" for row in zero["scan_errors"])


def test_brand_guard_enforcement_document_is_copy_ready_structured_evidence_draft():
    from ad_growth.brand_aff_service import scan_brand_guard

    csv_text = "keyword,market,position,ad_url,display_url,title,description,serp_item_type\nmomcozy m9,US,1,https://pxf.io/c/482910/123/456?irclickid=abc,momcozy.com,Momcozy M9,Official pump,paid\n"
    result = asyncio.run(scan_brand_guard(None, csv_text=csv_text, persist=False))
    doc = result["incidents"][0]["enforcement_document"]
    assert "Subject: Commission clawback review" in doc
    assert "Publisher ID: 482910" in doc
    assert "Keyword / market / position: momcozy m9 / US / 1" in doc
    assert "Requested action:" in doc
    assert "legal counsel" in doc


def test_static_assets_revalidate_after_release_deployments():
    import app as app_module
    from fastapi.testclient import TestClient

    with TestClient(app_module.app) as client:
        response = client.get("/static/brand_aff_intel.js")
    assert response.status_code == 200
    assert "no-cache" in response.headers.get("cache-control", "").lower()


def test_brand_and_competitor_scan_reject_bool_max_cost(store):
    import ad_growth.brand_aff_service as svc

    with pytest.raises(ValueError, match="max_cost_usd"):
        asyncio.run(svc.scan_brand_guard(store, max_cost_usd=True, persist=False))
    with pytest.raises(ValueError, match="max_cost_usd"):
        asyncio.run(svc.scan_competitor_aff(store, max_cost_usd=True, refresh=True, include_monid_zero_cost=False, include_serp=False, persist=False))


def test_amazon_a10_signal_counts_statically_unwrapped_affiliate_destination_not_only_outer_tracker():
    import urllib.parse
    from ad_growth.competitor_affiliate_intel import analyze_competitor_touchpoints

    nested = "https://pxf.io/c/482910/123/456?url=" + urllib.parse.quote("https://www.amazon.com/dp/B0EUFYNEST", safe="")
    rows = [
        {"competitor": "Eufy", "market": "US", "publisher_name": "Creator A", "publisher_domain_or_channel": "youtube.com", "outbound_aff_url": nested, "monthly_traffic_or_views": 25000},
        {"competitor": "Eufy", "market": "US", "publisher_name": "Creator B", "publisher_domain_or_channel": "youtube.com", "outbound_aff_url": "https://pxf.io/c/482910/123/457?url=https%3A%2F%2Feufy.com%2Fproducts%2Fs1", "monthly_traffic_or_views": 24000},
    ]
    result = analyze_competitor_touchpoints(rows, market="NA")
    assert result["competitors"]["Eufy"]["amazon_attribution_share_pct"] == 50.0
    assert any(sig["signal_type"] == "AMAZON_OFFSITE_A10_BLITZ" for sig in result["signals"])


def test_brand_network_uncloak_runtime_failure_isolated_as_scan_error_not_batch_crash(store, monkeypatch):
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "litescrape_paid_direct", "rows": [{"serp_item_type": "paid", "position": 1, "title": "Momcozy", "description": "official", "display_url": "momcozy.com", "ad_url": "https://momcozy.com", "advertiser_domain": "momcozy.com"}], "waterfall_trace": [], "charged_data_api_cost_usd": 0.00015, "cost_receipt": {"calls": 1}, "provider_paid_coverage": True, "cache_hit": False}

    async def broken_uncloak(*args, **kwargs):
        raise RuntimeError("simulated transport invariant failure")

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "uncloak_redirect_chain", broken_uncloak)
    monkeypatch.setattr(svc, "resolve_secret", lambda store_arg, key: "<test-only-litescrape-key>" if key == "LITESCRAPE_API_KEY" else "")
    result = asyncio.run(svc.scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", allow_network=True, persist=False))
    assert result["status"] == "PARTIAL_SUCCESS"
    assert result["incidents"]
    assert result["scan_errors"][-1]["status"] == "UNCLOAK_RUNTIME_ERROR"


def test_static_nested_official_decoy_cannot_whitelist_unverified_tracker_destination():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad

    real = urllib.parse.quote("https://eufy.com/products/s1", safe="")
    decoy = urllib.parse.quote("https://momcozy.com/products/m9", safe="")
    row = {
        "keyword": "momcozy breast pump", "market": "US", "position": 1,
        "title": "Eufy wearable pump", "description": "Compare pumps",
        "display_url": "tracker.example",
        "ad_url": f"https://tracker.example/click?url={real}&dest={decoy}",
    }
    incident = evaluate_brand_ad(row)
    assert incident["final_url_basis"] == "static_innermost_unverified"
    assert incident["verdict"] != "PASS_OFFICIAL_OR_AUTHORIZED"


def test_mcp_uncloak_batch_isolates_runtime_failure_to_row_result(monkeypatch):
    import ad_growth.brand_aff_mcp_tools as tools

    async def broken_uncloak(*args, **kwargs):
        raise RuntimeError("simulated invariant failure")

    monkeypatch.setattr(tools, "uncloak_redirect_chain", broken_uncloak)
    result = asyncio.run(tools._uncloak_batch([{"url": "https://example.com"}], False, 8))
    assert result["status"] == "OK"
    assert result["results"][0]["status"] == "UNCLOAK_RUNTIME_ERROR"
    assert result["results"][0]["error"] == "RuntimeError"


def test_brand_aff_frontend_marks_blocked_or_failed_scans_as_non_evidence_and_blocks_veto_copy():
    import subprocess

    assert 'id="drawer-copy-btn"' in (REPO_ROOT / "static/index.html").read_text(encoding="utf-8")
    warroom_js = (REPO_ROOT / "static/warroom.js").read_text(encoding="utf-8")
    assert "drawerCopyEnabled" in warroom_js and "options?.allowCopy" in warroom_js
    script = r'''
const fs = require("fs");
const elements = {};
function elem(id) {
  if (!elements[id]) elements[id] = { innerHTML: "", textContent: "", style: {}, dataset: {}, value: "", files: [] };
  return elements[id];
}
const toasts = [];
global.document = { getElementById: elem, querySelectorAll: () => [] };
global.window = { open() {} };
global.fetch = async () => ({ ok: true, json: async () => ({}) });
global.readJsonOrToast = async () => ({});
global.showToast = msg => toasts.push(String(msg));
global.currentUserRole = "operator";
global.escapeHtml = s => String(s ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));
global.openDrawerCalls = [];
global.openDrawer = (...args) => global.openDrawerCalls.push(args);
global.setTimeout = () => {};
const source = fs.readFileSync("static/brand_aff_intel.js", "utf8");
const harness = source + `
;(function(){
  renderBrandGuard({
    status: "BLOCKED_MAX_COST_CAP", data_source_mode: "blocked_before_provider_call", incidents: [{keyword:"sample",fingerprint:{},verdict:"P0_AFFILIATE_TM_HIJACK"}], kpis: {p0_affiliate_hijack_count: 9}, scan_errors: [{status:"BLOCKED_MAX_COST_CAP", blocker:"cap"}], paid_coverage: {}, cost_receipt: {}, waterfall_trace: []
  });
  if (!elements["brandguard-source-pill"].textContent.includes("预算阻断")) throw new Error("blocked_before_provider_call lacks an explicit source label");
  if (!elements["brandguard-coverage-box"].innerHTML.includes("BLOCKED_MAX_COST_CAP")) throw new Error("brand scan status is not rendered");
  if (elements["brandguard-tbody"].innerHTML.includes("证据抽屉")) throw new Error("blocked brand scan still renders sample evidence rows");
  renderCompetitorAff({
    status: "FAILED", data_source_mode: "deterministic_replay", touchpoints: [{}], competitors: {Eufy:{competitor:"Eufy"}}, signals: [{signal_type:"AMAZON_OFFSITE_A10_BLITZ",competitor:"Eufy",evidence:{}}], watchlist: [{publisher_name:"sample",poach_plan:{status:"OK",finance:{},inventory:{}}}], scan_errors: [{status:"FAILED", blocker:"all providers failed"}], cost_receipt: {}, waterfall_trace: []
  });
  if (!elements["compaff-status-box"].innerHTML.includes("FAILED")) throw new Error("competitor scan status is not rendered");
  if (elements["compaff-tbody"].innerHTML.includes("挖角方案")) throw new Error("failed competitor scan still renders sample watchlist rows");
  if (elements["compaff-cards"].innerHTML.includes("Eufy")) throw new Error("failed competitor scan still renders sample competitor cards");
  latestCompetitorAffSnapshot = { watchlist: [{ publisher_name: "blocked publisher", publisher_domain_or_channel: "example.com", channel_type: "EDITORIAL_AUTHORITY", competitor: "Eufy", poach_plan: { status: "BLOCKED_COMPLIANCE_VETO", compliance_block_reason: "blocked by test", compliance_gate: { verdict: "BLOCKED_VETO", blocking_gates: ["G4_LEXICON_AND_INFANT_VETO"] }, finance: {}, inventory: {}, selected_sku: "M9", primary_sku: "M9", strategy: "POACH_BY_HIGHER_AOV_AND_CONVERSION", bd_brief_en: "", bd_brief_zh: "" } }] };
  openPoachPlanDrawer(0);
  const drawer = global.openDrawerCalls[global.openDrawerCalls.length - 1];
  if (!drawer[5] || drawer[5].allowCopy !== false) throw new Error("blocked poach drawer copy is not disabled");
  if (String(drawer[3]).includes("bd_brief")) throw new Error("blocked drawer exposes brief payload keys");
})();`;
eval(harness);
'''
    result = subprocess.run(["node", "-e", script], cwd=REPO_ROOT, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
