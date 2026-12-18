"""
Step 15 / v4.1-workbench acceptance tests.

Covers the ten attachment gates: Meta batch history deltas + retention cap,
21-column Action-Log rollback automation, real T6 CSV ingestion and fallback
priority, cloud GitHub draft-PR bridge, RBAC, upload guards, MCP tools,
frontend contracts, and concurrent DuckDB writes.
"""
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app as app_module
from ad_growth.action_log import (
    ACTION_LOG_21_COLUMNS,
    evaluate_pending_action_logs,
    export_action_logs_csv,
    record_ticket_execution,
)
from ad_growth.budget_constitution import derive_t6_channels_from_meta_ads, parse_t6_pacing_csv
from ad_growth.config import settings
from ad_growth.decision_engine import LiveAdPerformance
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN = {"username": "rootadmin", "password": "<test-only-admin-password>", "role": "admin", "label": "增长负责人"}
OPERATOR = {"username": "buyer01", "password": "<test-only-operator-password>", "role": "operator", "label": "Meta投手"}
GUEST = {"username": "vipguest", "password": "<test-only-guest-password>", "role": "guest", "label": "精选访客", "expires": "2099-12-31"}


def mk_store(db_path: Path) -> AdGrowthStore:
    return AdGrowthStore(str(db_path))


def perf_row(ad_id: str, spend: float, conv: int, revenue: float, lpv: float = 40.0):
    return SimpleNamespace(
        ad_id=ad_id,
        sku_code="M5",
        channel="meta",
        campaign_role="scaling_80",
        days_running=7,
        spend_usd=spend,
        conversions=conv,
        qualified_conversions=conv,
        revenue_usd=revenue,
        lpv_rate_pct=lpv,
    )


def live_ad(ad_id: str = "T6-A") -> LiveAdPerformance:
    return LiveAdPerformance(
        ad_id=ad_id, sku_code="M5", channel="meta", campaign_role="scaling_80",
        days_running=7, spend_usd=700.0, conversions=14, qualified_conversions=13,
        revenue_usd=2800.0, gtm_fee_usd=30.0, hook_3s_rate_pct=30.0,
        thruplay_rate_pct=10.0, link_ctr_pct=1.1, peak_link_ctr_pct=1.2,
        cpm_usd=11.0, frequency=2.0, lpv_rate_pct=80.0, lcp_sec=2.0,
        atc_rate_pct=4.0, ic_to_atc_rate_pct=65.0, pur_to_ic_rate_pct=70.0,
        hours_since_last_change=24,
    )


@pytest.fixture()
def prod_env(monkeypatch):
    from ad_growth.security import rate_limiter
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-key-32chars-minimum-length!")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps([ADMIN, OPERATOR, GUEST]))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    rate_limiter.reset()
    yield
    rate_limiter.reset()


# 1. Meta batch history: exact batch deltas + retention cap at 30.
def test_meta_batch_history_tracks_wow_deltas_and_caps_at_30(tmp_path):
    st = mk_store(tmp_path / "batches.duckdb")
    st.record_meta_batch_snapshot([perf_row("A", 100, 5, 400, 40)], {"filename": "week1.csv"})
    st.record_meta_batch_snapshot([perf_row("A", 100, 4, 440, 60)], {"filename": "week2.csv"})

    trend = st.compute_latest_batch_trend()
    assert trend["has_previous"] is True
    assert trend["delta_exec_roas"] == pytest.approx(0.4)
    assert trend["delta_ceo_halo_mer"] == pytest.approx(0.46)
    assert trend["delta_ceo_full_cac_rmb"] == pytest.approx(36.0)
    assert trend["delta_lpv_rate_pct"] == pytest.approx(20.0)
    assert trend["current_batch_id"].startswith("BATCH-")
    assert trend["prev_batch_id"].startswith("BATCH-")

    for i in range(32):
        st.record_meta_batch_snapshot([perf_row(f"C{i}", 100 + i, 5, 400 + i)], {"filename": f"{i}.csv"})
    assert len(st.list_meta_batches(100)) == 30


# 2. 21 columns + CPA/ROAS degradation rollback automation + UTF-8-BOM export.
def test_action_log_21_columns_and_auto_rollback_on_cpa_or_roas_degradation(tmp_path):
    st = mk_store(tmp_path / "actions.duckdb")
    a = record_ticket_execution(st, {
        "ad_id": "A", "sku_code": "M5", "channel": "meta", "priority": "P1",
        "action_detail": "replace LP hero only", "baseline_spend_usd": 100,
        "baseline_cpa_usd": 40, "baseline_roas": 4.5,
    }, "operator-a")
    b = record_ticket_execution(st, {
        "ad_id": "B", "sku_code": "M9", "channel": "meta", "priority": "P2",
        "action_detail": "raise bid once", "baseline_spend_usd": 100,
        "baseline_cpa_usd": 50, "baseline_roas": 4.0,
    }, "operator-b")
    assert a["review_status"] == b["review_status"] == "PENDING_REVIEW"

    reviews = evaluate_pending_action_logs(st, [
        perf_row("A", 156, 3, 499.2),   # CPA 52 (+30%), ROAS 3.2
        perf_row("B", 84, 2, 403.2),    # CPA 42 (-16%), ROAS 4.8
    ])
    statuses = {r["log_id"]: r for r in reviews}
    assert statuses[a["log_id"]]["review_status"] == "ROLLBACK_REQUIRED"
    assert "CPA" in statuses[a["log_id"]]["rollback_reason"]
    assert "砍预算" in statuses[a["log_id"]]["rollback_reason"]
    assert statuses[b["log_id"]]["review_status"] == "PASSED"

    csv_text = export_action_logs_csv(st.list_action_logs())
    assert csv_text.startswith("\ufeff")
    header = csv_text.splitlines()[0].lstrip("\ufeff").split(",")
    assert header == ACTION_LOG_21_COLUMNS
    assert len(header) == 21


# 3. Uploaded T6 CSV wins; uploaded Meta CSV derives fallback; empty state is explicit demo.
def test_t6_real_csv_upload_and_meta_derived_fallback(tmp_path, monkeypatch):
    st = mk_store(tmp_path / "t6.duckdb")
    monkeypatch.setattr(app_module, "store", st)
    client = TestClient(app_module.app)

    empty = client.get("/api/v4/t6-monitor").json()
    assert empty["data_source_mode"] == "demo_baseline"

    st.save_meta_performance_ads([live_ad()], {"filename": "meta.csv"})
    derived = client.get("/api/v4/t6-monitor").json()
    assert derived["data_source_mode"] == "derived_from_meta_csv"
    assert derived["tracks"][0]["anomalies"] == []

    sample = (REPO_ROOT / "data" / "sample_t6_pacing_real.csv").read_bytes()
    resp = client.post("/api/v4/t6-upload-csv", files={"file": ("t6.csv", sample, "text/csv")})
    assert resp.status_code == 200
    assert resp.json()["data_source_mode"] == "uploaded_t6_csv"
    uploaded = client.get("/api/v4/t6-monitor").json()
    assert uploaded["data_source_mode"] == "uploaded_t6_csv"
    assert uploaded["channels_monitored"] == 4
    actions = {t["act_code"] for t in uploaded["tracks"]}
    assert "ACT_IMMEDIATE_PAUSE" in actions
    assert "ACT_2H_TROUBLESHOOT" in actions
    assert "ACT_BID_UP_5_TO_12_PCT" in actions
    assert any("ANO_NIGHT_SPIKE" in a for t in uploaded["tracks"] for a in t["anomalies"])

    reset = client.post("/api/v4/t6-reset")
    assert reset.status_code == 200
    assert client.get("/api/v4/t6-monitor").json()["data_source_mode"] == "derived_from_meta_csv"


# 4. Cloud GitHub draft PR bridge with mocked HTTP + hard cards/ guardrail.
def test_cloud_github_draft_pr_bridge_with_mocked_http_and_cards_guardrail(tmp_path, monkeypatch):
    import ad_growth.kb_bridge as kb

    calls: list[tuple[str, str, dict]] = []

    class FakeResponse:
        def __init__(self, payload, status_code=200):
            self._payload = payload
            self.status_code = status_code
        def json(self):
            return self._payload
        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"GitHub HTTP {self.status_code}")

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.headers = kwargs.get("headers", {})
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get(self, url):
            calls.append(("GET", url, {}))
            return FakeResponse({"object": {"sha": "base-sha"}})
        def post(self, url, json=None):
            calls.append(("POST", url, json or {}))
            if url.endswith("/git/refs"):
                return FakeResponse({"ref": "refs/heads/x"}, 201)
            if url.endswith("/pulls"):
                return FakeResponse({"number": 42, "html_url": "https://github.com/x/y/pull/42", "draft": True}, 201)
            return FakeResponse({}, 201)
        def put(self, url, json=None):
            calls.append(("PUT", url, json or {}))
            return FakeResponse({"content": {"path": url.rsplit("/", 1)[-1]}}, 201)

    monkeypatch.setattr(settings, "ad_agent_github_token", "fine-grained-token")
    monkeypatch.setattr(settings, "ad_agent_github_repo", "zjgulai/AD-Agent")
    monkeypatch.setattr(settings, "ad_agent_github_base_branch", "main")
    monkeypatch.setattr(settings, "ad_agent_repo_path", "")
    monkeypatch.setattr(settings, "ad_agent_auto_discover", False)
    monkeypatch.setattr(kb.httpx, "Client", FakeClient)

    st = mk_store(tmp_path / "cloud.duckdb")
    result = kb.propose_knowledge_card_to_staging(st, competitor="Eufy", run_audit=False)
    assert result["bridge_mode"] == "cloud_github_draft_pr"
    assert result["draft"] is True
    assert result["pr_number"] == 42
    assert result["staging_subdir"] == "staging/ad-growth"

    assert any(method == "GET" and url.endswith("/git/ref/heads/main") for method, url, _ in calls)
    assert any(method == "POST" and url.endswith("/git/refs") for method, url, _ in calls)
    puts = [u for m, u, _ in calls if m == "PUT"]
    assert len(puts) == 3
    assert all("/contents/staging/ad-growth/" in u for u in puts)
    pull_payloads = [payload for m, u, payload in calls if m == "POST" and u.endswith("/pulls")]
    assert pull_payloads and pull_payloads[0]["draft"] is True

    class FakeExistingClient(FakeClient):
        def get(self, url):
            calls.append(("GET", url, {}))
            if "/contents/" in url:
                return FakeResponse({"sha": "existing-file-sha"})
            if "/pulls?" in url:
                return FakeResponse([{"number": 42, "html_url": "https://github.com/x/y/pull/42", "draft": True}])
            return FakeResponse({"object": {"sha": "base-sha"}})
        def post(self, url, json=None):
            calls.append(("POST", url, json or {}))
            if url.endswith("/git/refs") or url.endswith("/pulls"):
                return FakeResponse({"message": "already exists"}, 422)
            return FakeResponse({}, 201)

    monkeypatch.setattr(kb.httpx, "Client", FakeExistingClient)
    repeated = kb.propose_knowledge_card_to_staging(st, competitor="Eufy", run_audit=False)
    assert repeated["status"] == "idempotent_hit"
    assert repeated["pr_number"] == 42

    class FailingClient:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get(self, url): raise RuntimeError("github unavailable")

    monkeypatch.setattr(kb.httpx, "Client", FailingClient)
    with pytest.raises(RuntimeError, match="github unavailable"):
        kb.propose_knowledge_card_to_staging(st, competitor="Eufy", run_audit=False)

    monkeypatch.setattr(settings, "ad_agent_github_token", "")
    monkeypatch.setattr(settings, "ad_agent_github_repo", "")
    fallback = kb.propose_knowledge_card_to_staging(st, competitor="Eufy", run_audit=False)
    assert fallback["bridge_mode"] == "local_fallback_staging"

    with pytest.raises(ValueError, match="cards/"):
        kb.propose_card_via_github_pr(st, staging_subdir="cards/ad-growth")


# 5. RBAC: guest blocked on v4.1 writes, operator allowed.
def test_rbac_blocks_guest_on_new_v41_write_endpoints_and_allows_operator(prod_env, tmp_path, monkeypatch):
    st = mk_store(tmp_path / "rbac.duckdb")
    monkeypatch.setattr(app_module, "store", st)
    payload = {
        "ad_id": "RBAC-A", "sku_code": "M5", "channel": "meta", "priority": "P1",
        "action_detail": "single variable", "baseline_spend_usd": 10,
        "baseline_cpa_usd": 20, "baseline_roas": 3,
    }
    seeded = record_ticket_execution(st, {
        "ad_id": "RBAC-ROLL", "sku_code": "M5", "channel": "meta", "action_detail": "seeded rollback",
        "baseline_spend_usd": 10, "baseline_cpa_usd": 20, "baseline_roas": 3,
    }, "seed")
    st.update_action_log_review(seeded["log_id"], "ROLLBACK_REQUIRED", "2026-12-12T00:00:00", reason="seeded")
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]}).status_code == 200
        assert client.post("/api/v4/action-logs", json=payload).status_code == 403
        tiny = b"channel_id,market,phase,expected_daily_spend,actual_daily_spend,rolling_7d_roi,target_roi\nx,NA,warmup,100,100,4,4\n"
        assert client.post("/api/v4/t6-upload-csv", files={"file": ("t6.csv", tiny, "text/csv")}).status_code == 403

    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": OPERATOR["username"], "password": OPERATOR["password"]}).status_code == 200
        created = client.post("/api/v4/action-logs", json=payload)
        assert created.status_code == 200
        assert client.post("/api/v4/action-logs", json={**payload, "baseline_cpa_usd": -1}).status_code == 400
        pending_id = created.json()["log_id"]
        assert client.post(f"/api/v4/action-logs/{pending_id}/resolve-rollback").status_code == 409
        filtered = client.get("/api/v4/action-logs?status=PENDING_REVIEW").json()
        assert filtered["rollback_required_count"] == 1
        assert client.post(f"/api/v4/action-logs/{seeded['log_id']}/resolve-rollback").status_code == 200
        assert client.post("/api/v4/t6-upload-csv", files={"file": ("t6.csv", tiny, "text/csv")}).status_code == 200


# 6. T6 upload extension and 10MB hard cap.
def test_t6_upload_enforces_csv_extension_and_10mb_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "store", mk_store(tmp_path / "caps.duckdb"))
    client = TestClient(app_module.app)
    bad_ext = client.post("/api/v4/t6-upload-csv", files={"file": ("t6.xlsx", b"a,b\n1,2\n", "text/csv")})
    assert bad_ext.status_code == 400
    meta_bad_ext = client.post("/api/upload-meta-csv", files={"file": ("meta.xlsx", b"a,b\n1,2\n", "text/csv")})
    assert meta_bad_ext.status_code == 400
    too_big = client.post("/api/v4/t6-upload-csv", files={"file": ("t6.csv", b"x" * (10 * 1024 * 1024 + 1), "text/csv")})
    assert too_big.status_code == 413


# 7. MCP v4.1 tools end-to-end with isolated store.
def test_mcp_v41_new_tools_end_to_end(tmp_path, monkeypatch):
    import mcp_server
    st = mk_store(tmp_path / "mcp.duckdb")
    monkeypatch.setattr(mcp_server, "store", st)

    st.record_meta_batch_snapshot([perf_row("M", 100, 5, 400)], {"filename": "m1.csv"})
    trends = json.loads(mcp_server.get_meta_batch_trends(limit=10))
    assert trends["batches"] and trends["trend"]["has_previous"] is False

    row = json.loads(mcp_server.record_executed_ticket_action(
        "MCP-A", "M5", "meta", "P1", "single-variable LP fix", 40, 4.0
    ))
    assert row["review_status"] == "PENDING_REVIEW"
    assert row["log_id"]

    listed = json.loads(mcp_server.list_action_logs_and_rollbacks(status="all", evaluate_now=False))
    assert listed["rollback_required_count"] == 0
    assert any(x["log_id"] == row["log_id"] for x in listed["logs"])
    assert len(mcp_server.mcp._tool_manager._tools) == 68


# 8. Frontend contract: five nav links, split assets, zero neon, Cmd+K and Action-Log hooks.
def test_v41_preserves_5_step_nav_split_assets_and_zero_neon_contract():
    html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    warroom = (REPO_ROOT / "static" / "warroom.js").read_text(encoding="utf-8")
    v4 = (REPO_ROOT / "static" / "v4.js").read_text(encoding="utf-8")
    cmdk = (REPO_ROOT / "static" / "cmdk.js").read_text(encoding="utf-8")
    css = (REPO_ROOT / "static" / "warroom.css").read_text(encoding="utf-8")

    assert html.count('<button class="nav-link') == 5
    assert html.count("<script") == 15  # external split assets only; no inline application script
    assert 'src="/static/warroom.js?v=6.0.0rc1"' in html and 'src="/static/v4.js?v=6.0.0rc1"></script>' in html and 'src="/static/content_compliance.js?v=6.0.0rc1"></script>' in html and 'src="/static/cmdk.js?v=6.0.0rc1"></script>' in html
    assert "linear-gradient" not in css and "radial-gradient" not in css
    assert "cmdk-overlay" in html and "cmdk-trigger" in html
    assert "sub-02-actionlog" in html and "rollback-alert-pill" in html
    assert "标记已执行（写入21列留痕）" in warroom
    assert "trendChip" in warroom and "delta_exec_roas" in warroom
    assert "filterActionLogs" in v4 and "openActionLogTab" in v4
    assert "runtimeConfigData.schema" in cmdk and "runtimeConfigData.skus" in cmdk and "runtimeConfigData.presets" in cmdk
    assert 'currentUserRole !== "guest"' in cmdk
    assert "ArrowDown" in cmdk and "ArrowUp" in cmdk and "Enter" in cmdk and "Escape" in cmdk


# 9. DB_WRITE_LOCK protects concurrent action-log + batch writes.
def test_duckdb_write_lock_under_concurrent_action_log_writes(tmp_path):
    st = mk_store(tmp_path / "concurrent.duckdb")
    errors: list[BaseException] = []

    def worker(i: int):
        try:
            record_ticket_execution(st, {
                "ad_id": f"C-{i}", "sku_code": "M5", "channel": "meta",
                "action_detail": f"action-{i}", "baseline_spend_usd": 10 + i,
                "baseline_cpa_usd": 20, "baseline_roas": 3,
            }, f"worker-{i}")
            st.record_meta_batch_snapshot([perf_row(f"C-{i}", 10 + i, 1, 30 + i)], {"filename": f"c{i}.csv"})
        except BaseException as exc:  # collect instead of hiding thread failures
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads: t.start()
    for t in threads: t.join()

    assert errors == []
    assert len(st.list_action_logs("all", 100)) >= 8
    assert len(st.list_meta_batches(100)) >= 8


# Parser-level regression proving GB18030/Chinese headers stay accepted.
def test_t6_parser_accepts_chinese_headers_and_gb18030():
    text = "渠道单元,市场,阶段,计划日预算,实际消耗,14点前占比,夜间占比,7日ROI,目标ROI\n单元A,NA,爆发,100,220,65,30,2.1,4.0\n"
    rows = parse_t6_pacing_csv(text.encode("gb18030"), "cn.csv")
    assert rows[0]["channel_id"] == "单元A"
    assert rows[0]["actual_daily_spend"] == 220.0
    with pytest.raises(ValueError, match="numeric parse failed"):
        parse_t6_pacing_csv("channel_id,expected_daily_spend\nbad,nan\n", "bad.csv")
