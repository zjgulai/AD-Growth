from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "warroom.css").read_text(encoding="utf-8")
JS = (ROOT / "static" / "warroom.js").read_text(encoding="utf-8")


def test_v38_gallery_ui_remains_split_and_under_file_budget():
    assert '<link rel="stylesheet" href="/static/warroom.css?v=6.0.0rc1"' in HTML
    assert '<script src="/static/warroom.js?v=6.0.0rc1"></script>' in HTML
    assert "<style>" not in HTML
    assert len(HTML.splitlines()) < 1000
    assert len(CSS.splitlines()) < 1000
    assert len(JS.splitlines()) < 1000


def test_v38_apple_gallery_lapis_design_tokens_and_no_neon_gradients():
    for token in [
        "--canvas: #F6F7F9",
        "--surface: #FFFFFF",
        "--ink: #14161A",
        "--action: #005CE6",
        "--lapis-600: #4C639E",
        "--focus-ring: #4C639E",
        '[data-theme="dark"]',
        "--action: #3B82F6",
    ]:
        assert token in CSS
    assert "linear-gradient" not in CSS
    assert "radial-gradient" not in CSS
    assert "outline: 2px solid var(--focus-ring)" in CSS
    assert "outline-offset: 2px" in CSS


def test_v38_five_workspace_information_architecture_contract():
    for view_id in ["view-brief", "view-tickets", "view-category", "view-planner", "view-config"]:
        assert f'id="{view_id}"' in HTML
    for nav_id in ["nav-brief", "nav-tickets", "nav-category", "nav-planner", "nav-config"]:
        assert f'id="{nav_id}"' in HTML
    assert 'id="theme-light"' in HTML
    assert 'id="theme-dark"' in HTML
    assert 'id="brief-kpi-grid"' in HTML
    assert 'id="brief-decisions-grid"' in HTML
    assert 'id="brief-ratio-strip"' in HTML


def test_v38_preserves_existing_api_surface_inside_external_javascript():
    for api in [
        "/api/slot-scheduler",
        "/api/v3-diagnose",
        "/api/whitespace",
        "/api/mismatches",
        "/api/upload-meta-csv",
        "/api/upload-orders-csv",
        "/api/reset-orders-reconciliation",
        "/api/upload-csv",
        "/api/fingerprint",
        "/api/runtime-config",
        "/api/runtime-config/presets",
        "/api/propose-kb-card",
        "/api/export-weekly-report",
    ]:
        assert api in JS
    blitz_js = (ROOT / "static/category_blitz.js").read_text()
    assert 'new EventSource' in blitz_js and '/api/v5/category-blitz/stream' in blitz_js
    from app import app
    assert '/api/stream-category' in app.openapi()['paths']
    assert 'id="meta-dropzone"' in HTML
    assert 'id="orders-dropzone"' in HTML
    assert 'id="drawer-body"' in HTML


def test_v38_frontend_keeps_xss_helpers_and_blocks_dynamic_handler_injection():
    assert "function escapeHtml" in JS
    assert '&quot;' in JS and "&#39;" in JS
    assert "function jsStr" in JS
    assert "openBrief('${comp}'" not in JS
    assert "openBrief('${r.brand}'" not in JS
    assert "deleteCustomPresetUI('${p.preset_id}','${escapeHtml" not in JS
    assert "jsStr(topCompetitor)" in JS
    assert "jsStr(it.pain_point_cluster)" in JS
    assert "jsStr(r.brand)" in JS
    assert "jsStr(p.preset_id)" in JS
    assert "jsStr(p.name)" in JS


def test_v38_preserves_unmeasured_metric_and_dynamic_threshold_semantics():
    assert "function pctOrUnmeasured" in JS
    assert "function measuredClass" in JS
    assert "未测" in JS
    assert "measuredClass(fn.lpv_pct" in JS
    assert "measuredClass(fn.atc_pct" in JS
    assert "measuredClass(fn.ic_atc_pct" in JS
    assert "Number.isFinite(n)" in JS
    from ad_growth.runtime_config import runtime_config
    assert "evergreen_winner_min_days" in runtime_config.get_params()
    blitz_js = (ROOT / "static/category_blitz.js").read_text()
    assert "is_evergreen" in blitz_js
    assert "&ge;45d" not in HTML
    assert "(>=45d)" not in HTML


def test_v38_webhook_button_is_dry_run_preview_and_mobile_nav_remains_available():
    assert '/api/push-alert?dry_run=true' in JS
    assert 'fetch("/api/push-alert", { method: "POST" })' not in JS
    assert ".nav-links { display: none; }" not in CSS
    assert "@media (max-width: 1024px)" in CSS
    mobile_css = CSS.split("@media (max-width: 1024px)", 1)[1]
    assert "overflow-x: auto" in mobile_css
    assert ".nav-link { flex: 0 0 auto; }" in mobile_css


def test_v38_design_system_document_is_formal_project_markdown():
    doc = (ROOT / "docs" / "DESIGN_SYSTEM_v3_8.md").read_text(encoding="utf-8")
    for line in [
        "title: AD-Growth v3.8 Gallery Design System",
        "doc_type: architecture",
        "module: frontend",
        "topic: gallery-design-system",
        "status: stable",
    ]:
        assert line in doc
    assert "#F5F5F7" in doc and "#0066CC" in doc and "#586B9F" in doc
    assert "禁止彩色渐变" in doc
