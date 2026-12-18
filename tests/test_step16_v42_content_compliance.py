"""
Step 16 / v4.2-content acceptance tests.

Covers the four independent P0 compliance veto gates, the deterministic NA/EU
TrustBrief content factory, persona-distinct Amazon persuasion chains, KB staging
veto enforcement, mixed-role audit persistence RBAC, 35-tool MCP expansion, and
the split-frontend / five-step navigation contract.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth.compliance_gate import (
    BLOCKED_VETO,
    HUMAN_FINAL_REVIEW_REQUIRED,
    PASS_PRELIMINARY_SCREEN,
    REVISE_REQUIRED,
    audit_creative_compliance,
)
from ad_growth.content_factory import (
    MATERNAL_PERSONA_SLICES,
    SKU_TRUST_FACTS,
    count_english_words,
    generate_trust_content_pack,
)
from ad_growth.kb_bridge import propose_knowledge_card_to_staging
from ad_growth.security import rate_limiter
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN = {"username": "rootadmin", "password": "<test-only-admin-password>", "role": "admin", "label": "增长负责人"}
OPERATOR = {"username": "buyer01", "password": "<test-only-operator-password>", "role": "operator", "label": "Meta投手"}
GUEST = {"username": "vipguest", "password": "<test-only-guest-password>", "role": "guest", "label": "精选访客", "expires": "2099-12-31"}


@pytest.fixture()
def prod_env(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-key-32chars-minimum-length!")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps([ADMIN, OPERATOR, GUEST]))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def mk_store(db_path: Path) -> AdGrowthStore:
    return AdGrowthStore(str(db_path))


# 1. G4 medical lexicon and FDA-approved claims are hard vetoes in both markets.
def test_g4_medical_mastitis_and_fda_approved_trigger_hard_veto():
    for phrase in ("cures mastitis", "预防乳腺炎", "FDA approved", "heilt mastitis", "guérit la mammite"):
        for market in ("NA", "EU"):
            result = audit_creative_compliance(f"This pump {phrase}.", market=market, sku_code="M5")
            assert result["verdict"] == BLOCKED_VETO
            assert result["can_publish_auto"] is False
            assert result["blocking_gates"]

    safe_na = audit_creative_compliance(
        "FDA-registered wearable pump context with food-grade BPA-free silicone and transparent setup guidance.",
        market="NA",
        sku_code="M5",
    )
    assert safe_na["verdict"] == PASS_PRELIMINARY_SCREEN


# 2. EU cannot receive US insurance mechanisms or unsupported green claims.
def test_g1_eu_market_vetoes_us_insurance_aeroflow_and_greenwashing():
    for phrase in ("Aeroflow", "$0 insurance", "FSA", "100% eco-friendly"):
        result = audit_creative_compliance(f"EU launch copy mentions {phrase}.", market="EU", sku_code="M5")
        assert result["verdict"] == BLOCKED_VETO, phrase

    certified = audit_creative_compliance(
        "EU copy says eco-friendly materials with OEKO-TEX certified textile evidence and VAT-inclusive pricing.",
        market="EU",
        sku_code="JELLY_BRA",
    )
    assert certified["verdict"] != BLOCKED_VETO

    jelly_mismatch = audit_creative_compliance(
        "Get this $0 insurance covered pump through FSA.",
        market="NA",
        sku_code="JELLY_BRA",
    )
    assert jelly_mismatch["verdict"] == BLOCKED_VETO

    assert audit_creative_compliance("250g per unit", market="NA", sku_code="M5")["verdict"] == BLOCKED_VETO
    assert audit_creative_compliance("230g per unit", market="NA", sku_code="M5")["verdict"] == PASS_PRELIMINARY_SCREEN


# 3. Infant/newborn presence can never auto-pass, even when all text is otherwise compliant.
def test_infant_on_camera_forces_human_final_review_never_auto_pass():
    compliant_copy = "#ad FDA-registered context with food-grade BPA-free silicone, transparent warranty and calm setup guidance."
    explicit_flag = audit_creative_compliance(
        compliant_copy,
        market="NA",
        sku_code="M5",
        is_creator_ugc=True,
        infant_on_camera=True,
    )
    assert explicit_flag["verdict"] == HUMAN_FINAL_REVIEW_REQUIRED
    assert explicit_flag["verdict"] != PASS_PRELIMINARY_SCREEN

    visual_trigger = audit_creative_compliance(
        compliant_copy,
        market="NA",
        sku_code="M5",
        is_creator_ugc=True,
        visual_notes="second scene shows newborn baby latching beside the pump",
    )
    assert visual_trigger["verdict"] == HUMAN_FINAL_REVIEW_REQUIRED
    assert visual_trigger["gates"]["G4_LEXICON_AND_INFANT_VETO"]["infant_escalation_triggered"] is True

    explicitly_no_infant = audit_creative_compliance(
        compliant_copy,
        market="NA",
        sku_code="M5",
        is_creator_ugc=True,
        visual_notes="妈妈独处完成产品组装与收纳，无婴儿出镜，无裸露胸部特写。",
    )
    assert explicitly_no_infant["verdict"] == PASS_PRELIMINARY_SCREEN


# 4. Mom-shaming is a hard veto; missing UGC disclosure is revise-first and can be fixed.
def test_g2_mom_shaming_veto_and_g3_ugc_disclosure_revise():
    shame = audit_creative_compliance("Only a bad mom would skip this pump.", market="NA", sku_code="M5")
    assert shame["verdict"] == BLOCKED_VETO
    assert shame["gates"]["G2_BRAND_TONE_4D"]["status"] == "BLOCKED"

    clean_na = "FDA-registered context with food-grade BPA-free silicone and transparent setup guidance."
    missing_na = audit_creative_compliance(clean_na, market="NA", sku_code="M5", is_creator_ugc=True)
    assert missing_na["verdict"] == REVISE_REQUIRED
    fixed_na = audit_creative_compliance(clean_na + " #ad", market="NA", sku_code="M5", is_creator_ugc=True)
    assert fixed_na["verdict"] == PASS_PRELIMINARY_SCREEN

    clean_eu = "CE/MDR positioning with LFGB/BPA-free material language and VAT-inclusive pricing."
    missing_eu = audit_creative_compliance(clean_eu, market="EU", sku_code="M5", is_creator_ugc=True)
    assert missing_eu["verdict"] == REVISE_REQUIRED
    assert missing_eu["gates"]["G3_FTC_GDPR_DISCLOSURE"]["gdpr_Creator_License_Required"] is True
    fixed_eu = audit_creative_compliance("Anzeige. " + clean_eu, market="EU", sku_code="M5", is_creator_ugc=True)
    assert fixed_eu["verdict"] == PASS_PRELIMINARY_SCREEN

    long_hook = audit_creative_compliance(
        "This is a very long tiktok hook line with too many words for the first three seconds",
        market="NA",
        sku_code="M5",
        asset_type="tiktok_3s_hook",
    )
    assert long_hook["verdict"] == REVISE_REQUIRED
    assert long_hook["gates"]["G2_BRAND_TONE_4D"]["dimensions"]["hook_word_limit_12"] == "REVISE"


# 5. Every generated TikTok hook across 6 SKU x NA/EU x 3 personas satisfies the hard format contract.
def test_tiktok_3s_hooks_enforce_12_words_and_max_2_benefits():
    checked = 0
    for sku in SKU_TRUST_FACTS:
        for market in ("NA", "EU"):
            for persona in MATERNAL_PERSONA_SLICES:
                pack = generate_trust_content_pack(sku, market, persona)
                for hook in pack["tiktok_3s_hooks"]:
                    assert count_english_words(hook["text"]) <= 12
                    assert len(hook["benefit_tags"]) <= 2
                    checked += 1
    assert checked == 6 * 2 * 3 * 3


# 6. Three maternal slices produce distinct persuasion chains and bullets, all passing preliminary screening.
def test_three_maternal_persona_slices_produce_distinct_persuasion_chains():
    packs = {
        persona: generate_trust_content_pack("M5", "NA", persona)
        for persona in MATERNAL_PERSONA_SLICES
    }
    chains = {p: json.dumps(x["amazon_listing_persuasion"]["persuasion_chain_6_8s"], ensure_ascii=False, sort_keys=True) for p, x in packs.items()}
    bullets = {p: json.dumps(x["amazon_listing_persuasion"]["bullets_5_slot"], ensure_ascii=False, sort_keys=True) for p, x in packs.items()}
    assert len(set(chains.values())) == 3
    assert len(set(bullets.values())) == 3
    for pack in packs.values():
        assert len(pack["amazon_listing_persuasion"]["bullets_5_slot"]) == 5
        assert pack["compliance_verdict"]["verdict"] == PASS_PRELIMINARY_SCREEN


# 7. A compliance-vetoed proposal cannot enter staging/ or dispatch a cloud PR.
def test_kb_bridge_blocks_staging_when_content_hits_compliance_veto(tmp_path, monkeypatch):
    st = mk_store(tmp_path / "kb-veto.duckdb")

    def violating_brief(competitor="Eufy", pain_point=None):
        return {
            "pain_point_cluster": pain_point or "cold_shield_heating",
            "momcozy_hero_sku": "M5",
            "competitor_reference_headline": "Evergreen reference",
            "proven_days_active": 45,
            "visual_hook_first_3s": "calm product demo",
            "spoken_script_core": "This pump cures mastitis.",
            "landing_page_match_checklist": "use clear setup guidance",
            "fda_compliance_guardrail": "no medical claims",
        }

    monkeypatch.setattr(st, "generate_counter_brief", violating_brief)
    staging = tmp_path / "staging"
    result = propose_knowledge_card_to_staging(st, competitor="Eufy", staging_dir=str(staging), run_audit=False)
    assert result["status"] == "blocked_by_compliance_veto"
    assert result["compliance_audit"]["verdict"] == BLOCKED_VETO
    assert not staging.exists() or not list(staging.iterdir())


# 8. Guest can preview audit but cannot persist; operator can persist into DuckDB.
def test_rbac_allows_guest_preview_but_blocks_guest_saving_audit_logs(prod_env, tmp_path, monkeypatch):
    st = mk_store(tmp_path / "compliance-rbac.duckdb")
    monkeypatch.setattr(app_module, "store", st)
    payload = {
        "text": "#ad FDA-registered context with food-grade BPA-free silicone and transparent setup guidance.",
        "market": "NA",
        "sku_code": "M5",
        "is_creator_ugc": True,
    }
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]}).status_code == 200
        preview = client.post("/api/v4/compliance/audit", json={**payload, "save_log": False})
        assert preview.status_code == 200
        assert preview.json()["verdict"] == PASS_PRELIMINARY_SCREEN
        forbidden = client.post("/api/v4/compliance/audit", json={**payload, "save_log": True})
        assert forbidden.status_code == 403
        content_preview = client.post("/api/v4/content/generate", json={"sku_code": "M5", "market": "NA", "save_audit": False})
        assert content_preview.status_code == 200
        assert client.post("/api/v4/content/generate", json={"sku_code": "M5", "market": "NA", "save_audit": True}).status_code == 403
    assert st.list_compliance_audit_logs() == []

    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": OPERATOR["username"], "password": OPERATOR["password"]}).status_code == 200
        saved = client.post("/api/v4/compliance/audit", json={**payload, "save_log": True})
        assert saved.status_code == 200
        assert saved.json()["audit_saved"] is True
        assert saved.json()["audit_log_id"].startswith("AUD-")
    rows = st.list_compliance_audit_logs()
    assert len(rows) == 1
    assert rows[0]["verdict"] == PASS_PRELIMINARY_SCREEN
    assert rows[0]["operator"] == OPERATOR["username"]


# 9. MCP registry is exactly 35 tools and the three v4.2 tools are functional.
def test_mcp_current_tools_registered_and_v42_tools_functional(tmp_path, monkeypatch):
    st = mk_store(tmp_path / "mcp-v42.duckdb")
    monkeypatch.setattr(mcp_server, "store", st)
    assert len(mcp_server.mcp._tool_manager._tools) == 68

    pack = json.loads(mcp_server.generate_na_eu_trust_content_pack("M5", "NA", "first_time_expecting"))
    assert pack["compliance_verdict"]["verdict"] == PASS_PRELIMINARY_SCREEN
    assert len(pack["tiktok_3s_hooks"]) == 3
    assert len(pack["paid_ad_copy_4d"]) == 4
    assert set(pack["amazon_listing_persuasion"]["persuasion_chain_6_8s"]) == {"step1_0_2s_scene", "step2_2_4s_pain_voc", "step3_4_6s_proof_trust", "step4_6_8s_close_cta"}

    verdict = json.loads(mcp_server.audit_creative_four_stage_veto_gate("cures mastitis", market="EU", sku_code="M5"))
    assert verdict["verdict"] == BLOCKED_VETO

    listing = json.loads(mcp_server.generate_amazon_listing_persuasion_chain("M5", "NA", "gift_buyer"))
    assert len(listing["bullets_5_slot"]) == 5
    assert len(listing["title_3_segment"].split("|")) == 3
    assert len(listing["interruption_4_questions"]) == 4
    assert len(listing["visual_art_direction"]["a_plus_modules"]) == 4
    assert listing["compliance_verdict"]["verdict"] == PASS_PRELIMINARY_SCREEN


# 10. Five-step nav, split JS architecture, zero-gradient CSS and v4.2 hooks remain intact.
def test_v42_preserves_5_step_nav_split_js_and_zero_gradient_contract():
    html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    css = (REPO_ROOT / "static" / "warroom.css").read_text(encoding="utf-8")
    content_js = (REPO_ROOT / "static" / "content_compliance.js").read_text(encoding="utf-8")
    cmdk = (REPO_ROOT / "static" / "cmdk.js").read_text(encoding="utf-8")

    assert html.count('<button class="nav-link') == 5
    assert html.count("<script") == 15
    assert html.index('src="/static/content_compliance.js?v=6.0.0rc1"') < html.index('src="/static/cmdk.js?v=6.0.0rc1"')
    assert 'id="sub-03-seg"' in html
    assert 'id="sub-03-content"' in html and 'id="sub-03-compliance"' in html
    assert "linear-gradient" not in css and "radial-gradient" not in css
    assert "switchSub03" in content_js
    assert "runComplianceAuditUI" in content_js and "generateTrustContentPackUI" in content_js
    assert "打开 NA/EU 双轨内容工厂" in cmdk
    assert "打开四道 P0 合规否决闸审计器" in cmdk
    assert "生成 Amazon Listing 6-8s 说服链" in cmdk
