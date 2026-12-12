"""
AD-Growth v4.0 Core Engine 2 (Meta Naming Convention + Pre-Launch UTM Gate + TCPL Automated Rules Compiler):
- Generates & validates strict S105 3-layer '_' delimited naming: '-' inside a field, core tags first,
  <=60 chars. Campaign pool tags [TEST]/[SCALE]/[RETARGET] stay separate from Ad status tags
  [TESTING]/[WINNER]/[HOLD] (S105 §7: the two vocabularies must not be merged).
- Locks Meta Dynamic UTM string BEFORE publishing (Meta snapshots dynamic UTMs at publish time;
  edits won't fix old data). Includes ad_id={{ad.id}} & placement={{placement}} per S106.
- Compiles live calibrated TCPL (NA USD or EU EUR) into 6 production-ready Meta Automated Rules
  (Testing 3 + Scaling 3) with selectable threshold_profile: 's104_playbook' (aggressive auto
  actions) or 's25_aligned' (notify-only, consistent with the in-app decision engine). Surfaces the
  KB-registered C25/C26 threshold conflict instead of silently picking one system.
"""
import datetime as dt
import re
from typing import Any
from urllib.parse import urlparse
from ad_growth.budget_constitution import MARKET_PROFILES, calibrate_tcpl_three_step

CAMPAIGN_RE = re.compile(
    r"^\[(TEST|SCALE|RETARGET)\]_\[TCPL(\d+)\]_[A-Z]{2}-[A-Z]{2}_[A-Za-z0-9-]+_(Purchase|Lead|ATC)_(ABO|CBO|ASC)_\d{8}$"
)
ADSET_RE = re.compile(r"^\[(BROAD|INT|LAL|RT)\]_[A-Za-z0-9-]+_(Auto|FeedOnly)_(7d1d|1dClick)_B\d{2}$")
AD_RE = re.compile(
    r"^AD\d{3}(v\d+)?_\[(TESTING|WINNER|HOLD)\]_(VID|IMG|CAR|DPA)_[A-Za-z0-9-]+_\d+x\d+_[A-Za-z0-9-]+$"
)
MATERIAL_ID_RE = re.compile(r"^AD\d{3}(v\d+)?$", re.IGNORECASE)
MAX_NAME_LENGTH = 60
FORBIDDEN_CHARS_RE = re.compile(r"[\s&/|#()\[\]{}<>" + '"' + r"']")
POOL_TAGS = {"TEST", "SCALE", "RETARGET"}
AD_STATUS_TAGS = {"TESTING", "WINNER", "HOLD"}
OBJECTIVES = {"PURCHASE", "LEAD", "ATC"}
BUDGET_TYPES = {"ABO", "CBO", "ASC"}
AUDIENCE_TYPES = {"BROAD", "INT", "LAL", "RT"}
PLACEMENTS = {"AUTO", "FEEDONLY"}
ATTR_WINDOWS = {"7D1D", "1DCLICK"}
CREATIVE_FORMATS = {"VID", "IMG", "CAR", "DPA"}
VALID_TAGS = {"[TEST]", "[SCALE]", "[RETARGET]", "[TESTING]", "[WINNER]", "[HOLD]"}
DEFAULT_AD_STATUS_BY_POOL = {"TEST": "TESTING", "RETARGET": "TESTING", "SCALE": "WINNER"}


def _slug_token(raw: str, fallback: str, *, upper: bool = True) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9-]+", "-", (raw or "").strip()).strip("-")
    if not cleaned:
        cleaned = fallback
    return cleaned.upper() if upper else cleaned


def _enum_token(raw: str, allowed: set[str], field: str) -> str:
    token = (raw or "").strip().upper().replace("_", "")
    if token not in allowed:
        raise ValueError(f"{field} must be one of {sorted(allowed)}, got '{raw}'")
    return token


def _check_layer(name: str, pattern: re.Pattern, field_count: int, layer: str) -> dict[str, Any]:
    issues: list[str] = []
    parsed: dict[str, Any] = {}
    if not name:
        return {"layer": layer, "name": name, "passed": False, "issues": ["名称为空"], "parsed": parsed}
    if len(name) > MAX_NAME_LENGTH:
        issues.append(f"长度 {len(name)} > {MAX_NAME_LENGTH} 字符，核心标签可能被后台截断")
    forbidden = FORBIDDEN_CHARS_RE.search(name)
    # brackets are legal only as rule tags; flag stray ones inside fields is covered by regex below
    if forbidden and "[" not in forbidden.group(0) and "]" not in forbidden.group(0):
        issues.append(f"含非法字符 '{forbidden.group(0)}'（字段间仅允许 _，字段内仅允许 -）")
    m = pattern.match(name)
    if not m:
        parts = name.split("_")
        if len(parts) != field_count:
            issues.append(f"字段数 {len(parts)} != 规范 {field_count}（按 _ 切分）")
        if not name.startswith("["):
            issues.append("缺少前置方括号标签")
        issues.append("不符合 S105 三层命名正则（字段枚举/顺序/格式有误）")
    else:
        parsed = {f"group_{i}": g for i, g in enumerate(m.groups(), start=1)}
    return {"layer": layer, "name": name, "passed": not issues, "issues": issues, "parsed": parsed}


def audit_meta_object_names(
    campaign_name: str,
    adset_name: str,
    ad_name: str,
    expected_tcpl_anchor: int | None = None,
    expected_pool: str | None = None,
) -> dict[str, Any]:
    """
    Validate EXISTING Meta object names against the S105 spec (the real pre-flight gate for
    accounts that already have live campaigns). Returns per-layer verdicts + cross-layer checks.
    """
    layers = [
        _check_layer(campaign_name, CAMPAIGN_RE, 7, "Campaign"),
        _check_layer(adset_name, ADSET_RE, 5, "AdSet"),
        _check_layer(ad_name, AD_RE, 6, "Ad"),
    ]
    cross_checks: list[dict[str, Any]] = []

    camp_m = CAMPAIGN_RE.match(campaign_name or "")
    ad_m = AD_RE.match(ad_name or "")
    if camp_m and ad_m:
        pool_tag, tcpl_num = camp_m.group(1), int(camp_m.group(2))
        ad_status = ad_m.group(2)
        if expected_pool and pool_tag != expected_pool.upper():
            cross_checks.append({
                "check": "pool_match", "passed": False,
                "issue": f"Campaign 池标签 [{pool_tag}] 与预期 [{expected_pool.upper()}] 不一致",
            })
        else:
            cross_checks.append({"check": "pool_match", "passed": True, "issue": ""})
        if expected_tcpl_anchor is not None and tcpl_num != int(expected_tcpl_anchor):
            cross_checks.append({
                "check": "tcpl_anchor_match", "passed": False,
                "issue": f"TCPL 锚点 [TCPL{tcpl_num}] 与当前校准值 [TCPL{int(expected_tcpl_anchor)}] 不一致（TCPL 变更后必须同步改名或版本化规则金额）",
            })
        else:
            cross_checks.append({"check": "tcpl_anchor_match", "passed": True, "issue": ""})
        # S105 §5: SCALE pool graduation copies must flip status to [WINNER]; TEST pool ads stay [TESTING]
        if pool_tag == "SCALE" and ad_status == "TESTING":
            cross_checks.append({
                "check": "status_pool_consistency", "passed": False,
                "issue": "SCALE 池广告仍是 [TESTING]——晋级复制应改为 [WINNER]（保留 AD### 编号）",
            })
        if ad_status == "HOLD":
            cross_checks.append({
                "check": "hold_review", "passed": True,
                "issue": "⚠️ [HOLD] 豁免生效中：自动关停规则不会触碰该素材；S105 要求设复核截止日（建议 14 天），到期未转化须恢复 [TESTING] 或人工关停",
            })
        elif pool_tag == "RETARGET":
            cross_checks.append({
                "check": "retarget_pool", "passed": True,
                "issue": "[RETARGET] 不在 TEST/SCALE 两池假设内：需单独预算与更低 TCPL 规则，不要套用 [SCALE] 规则",
            })
    else:
        cross_checks.append({
            "check": "cross_layer", "passed": False,
            "issue": "Campaign 或 Ad 名不符合规范，无法执行跨层一致性检查",
        })

    all_passed = all(l["passed"] for l in layers) and all(c["passed"] for c in cross_checks if c["check"] != "hold_review")
    return {
        "all_passed": all_passed,
        "go_no_go": "GO" if all_passed else "NO-GO（按 S106 §6 口诀：四项任一不通过 → 不发布）",
        "layers": layers,
        "cross_checks": cross_checks,
        "spec_reference": "S105 meta-naming-convention-automated-rules / S106 launch checklist",
    }


def build_and_validate_meta_preflight(
    *,
    market: str = "NA",
    country_code: str = "US",
    pool: str = "TEST",                    # TEST | SCALE | RETARGET (campaign/adset pool tag)
    ad_status: str | None = None,          # TESTING | WINNER | HOLD (ad status tag; default by pool)
    objective: str = "Purchase",           # Purchase | Lead | ATC
    sku_code: str = "M5",
    budget_type: str = "CBO",              # ABO | CBO | ASC
    tcpl_anchor_usd: float | None = None,  # -> [TCPLxx]; None = derive from calibrated real TCPL
    audience_type: str = "BROAD",          # BROAD | INT | LAL | RT
    audience_desc: str | None = None,      # falls back to `audience` alias then default
    placement: str = "Auto",               # Auto | FeedOnly
    attribution_window: str = "7d1d",      # 7d1d | 1dClick
    batch: str = "B01",
    material_id: str = "AD001",            # AD###(vN)? — cross-pool creative tracking key
    creative_format: str = "VID",          # VID | IMG | CAR | DPA
    hook: str | None = None,               # falls back to `pain_angle` alias then default
    size: str = "4x5",
    designer: str | None = None,           # falls back to `creator_code` alias then default
    # legacy aliases kept for backward compatibility
    audience: str | None = None,
    pain_angle: str | None = None,
    creator_code: str | None = None,
    landing_page_url: str = "https://momcozy.com/products/mobile-flow-m9",
) -> dict[str, Any]:
    market_key = str(market or "").upper()
    if market_key not in MARKET_PROFILES:
        raise ValueError("market must be NA or EU")
    parsed_lp = urlparse(landing_page_url)
    if parsed_lp.scheme not in {"http", "https"} or not parsed_lp.netloc:
        raise ValueError("landing_page_url must be a valid http/https URL")

    mkt_code = "EU" if market_key == "EU" else "NA"
    cc = _slug_token(country_code, "DE" if mkt_code == "EU" else "US", upper=True)
    pool_up = _enum_token(pool, POOL_TAGS, "pool")
    pool_tag = f"[{pool_up}]"
    status_up = _enum_token(ad_status, AD_STATUS_TAGS, "ad_status") if ad_status else DEFAULT_AD_STATUS_BY_POOL[pool_up]
    status_tag = f"[{status_up}]"
    obj_token = _enum_token(objective if str(objective).upper() != "CONV" else "Purchase", OBJECTIVES, "objective").title()
    budget_token = _enum_token(budget_type, BUDGET_TYPES, "budget_type")
    aud_tag = f"[{_enum_token(audience_type, AUDIENCE_TYPES, 'audience_type')}]"
    placement_token = "FeedOnly" if _enum_token(placement, PLACEMENTS, "placement") == "FEEDONLY" else "Auto"
    attr_token = "1dClick" if _enum_token(attribution_window, ATTR_WINDOWS, "attribution_window") == "1DCLICK" else "7d1d"
    fmt_token = _enum_token(creative_format, CREATIVE_FORMATS, "creative_format")
    batch_token = _slug_token(batch, "B01", upper=True)
    sku_t = _slug_token(sku_code, "M5", upper=True)
    mat_raw = (material_id or "").strip()
    mat_m = MATERIAL_ID_RE.match(mat_raw)
    if not mat_m:
        raise ValueError(f"material_id must match AD###(vN)? e.g. AD042 / AD042v2, got '{material_id}'")
    # S105 version suffix is lowercase 'v' (AD042v2); normalize case on the AD prefix only
    material_t = re.sub(
        r"(?i)^ad(\d{3})(?:v(\d+))?$",
        lambda m: f"AD{m.group(1)}" + (f"v{m.group(2)}" if m.group(2) else ""),
        mat_raw,
    )
    hook_t = _slug_token(hook or pain_angle or "PainPoint-NightFeed", "PainPoint-NightFeed", upper=False)
    designer_t = _slug_token(designer or creator_code or "Alex", "Alex", upper=False)
    aud_desc = _slug_token(audience_desc or audience or "US-F24-40-Open", "US-F24-40-Open", upper=False)
    if not re.match(r"^\d+x\d+$", (size or "").strip()):
        raise ValueError(f"size must look like 4x5 / 9x16 / 1x1, got '{size}'")
    size_t = size.strip()

    # TCPL anchor: explicit override wins; otherwise derive from calibrated real TCPL (rounded)
    if tcpl_anchor_usd is not None:
        tcpl_anchor_int = int(round(float(tcpl_anchor_usd)))
    else:
        tcpl_anchor_int = int(round(calibrate_tcpl_three_step(sku_code=sku_t, market=mkt_code)["steps"]["step1_real_tcpl"]))
    tcpl_tag = f"[TCPL{tcpl_anchor_int}]"

    yyyymmdd = dt.date.today().strftime("%Y%m%d")
    region = f"{mkt_code}-{cc}"

    # S105 three-layer spec: '_' between fields, '-' inside a field, core tags first, <=60 chars
    campaign_name = f"{pool_tag}_{tcpl_tag}_{region}_{sku_t}_{obj_token}_{budget_token}_{yyyymmdd}"
    adset_name = f"{aud_tag}_{aud_desc}_{placement_token}_{attr_token}_{batch_token}"
    ad_name = f"{material_t}_{status_tag}_{fmt_token}_{hook_t}_{size_t}_{designer_t}"

    audit = audit_meta_object_names(
        campaign_name=campaign_name,
        adset_name=adset_name,
        ad_name=ad_name,
        expected_tcpl_anchor=tcpl_anchor_int,
        expected_pool=pool_up,
    )

    dynamic_utm_params = (
        f"utm_source=meta"
        f"&utm_medium=paid_social"
        f"&utm_campaign={{{{campaign.name}}}}"
        f"&utm_term={{{{adset.name}}}}"
        f"&utm_content={{{{ad.name}}}}"
        f"&ad_id={{{{ad.id}}}}"
        f"&placement={{{{placement}}}}"
        f"&mc_mkt={mkt_code.lower()}_{cc.lower()}"
        f"&mc_sku={sku_t.lower()}"
    )
    sep = "&" if "?" in landing_page_url else "?"
    full_preview_url = f"{landing_page_url}{sep}{dynamic_utm_params}"

    return {
        "market": MARKET_PROFILES[mkt_code],
        "rule_tag": pool_tag,
        "ad_status_tag": status_tag,
        "tcpl_anchor": tcpl_tag,
        "all_checks_passed": audit["all_passed"],
        "go_no_go": audit["go_no_go"],
        "names": {
            "campaign_name": campaign_name,
            "adset_name": adset_name,
            "ad_name": ad_name,
        },
        "name_lengths": {k: len(v) for k, v in {
            "campaign_name": campaign_name,
            "adset_name": adset_name,
            "ad_name": ad_name,
        }.items()},
        "validation_checks": audit["layers"],
        "cross_checks": audit["cross_checks"],
        "meta_dynamic_utm_params": dynamic_utm_params,
        "full_landing_url_preview": full_preview_url,
        "utm_param_map": {
            "utm_source": "meta (固定)",
            "utm_medium": "paid_social (固定)",
            "utm_campaign": "{{campaign.name}} 发布时快照",
            "utm_term": "{{adset.name}} 发布时快照",
            "utm_content": "{{ad.name}} 发布时快照（含 AD### 素材编号主键）",
            "ad_id": "{{ad.id}} Meta 数字 ID，改名不变的防篡改主键",
            "placement": "{{placement}} 版位真实转化监控",
            "mc_mkt": f"{mkt_code.lower()}_{cc.lower()} (自定义市场维度)",
            "mc_sku": f"{sku_t.lower()} (自定义 SKU 维度)",
        },
        "generation_mode": "generated_compliant_names_not_existing_account_audit",
        "spec_reference": "S105 naming convention + S106 launch checklist",
        "critical_launch_warning": (
            "⚠️ 发布前硬门禁：Meta 动态 UTM（{{campaign.name}}/{{ad.name}}）在广告首次发布瞬间打快照锁定，"
            "上线后再改名不会更新已生成的归因参数！必须先确认三层命名全绿且贴入 Tracking → URL Parameters 后再点击 Publish。"
            "若为大促品牌/PR 保护素材，请将 Ad 状态改为 [HOLD]（S105：自动关停规则已内置 does-not-contain [HOLD] 排除）。"
        ),
    }


def compile_tcpl_meta_automated_rules(
    *,
    sku_code: str = "M5",
    market: str = "NA",
    tcpl_override: float | None = None,
    under_attribution_rate_pct: float = 20.0,
    refund_rate_pct: float = 6.5,
    threshold_profile: str = "s104_playbook",  # s104_playbook | s25_aligned
) -> dict[str, Any]:
    """
    Compiles 6 Meta Automated Rules (Testing 3 + Scaling 3) anchored on calibrated TCPL,
    with [HOLD] ad-name exemption on every auto-action rule (S105 §6.1) and pool isolation
    via Campaign Name tags (S105 §7). threshold_profile selects the KB-registered C25/C26
    threshold system: 's104_playbook' = aggressive auto actions; 's25_aligned' = notify-only
    consistent with the in-app quant decision engine.
    """
    profile = str(threshold_profile or "").strip().lower()
    if profile not in {"s104_playbook", "s25_aligned"}:
        raise ValueError("threshold_profile must be 's104_playbook' or 's25_aligned'")

    mkt = MARKET_PROFILES.get(market.upper(), MARKET_PROFILES["NA"])
    sym = mkt["symbol"]
    cal = calibrate_tcpl_three_step(
        sku_code=sku_code,
        market=mkt["market"],
        refund_rate_pct=refund_rate_pct,
        under_attribution_rate_pct=under_attribution_rate_pct,
    )
    anchor_tcpl = round(float(tcpl_override), 2) if tcpl_override and tcpl_override > 0 else cal["steps"]["step2_platform_display_cpa_ceiling"]
    real_tcpl = cal["steps"]["step1_real_tcpl"]

    # S105 §7 filter semantics: pool isolation lives on CAMPAIGN name; [HOLD] exemption on AD name.
    test_filter = "Campaign Name contains '[TEST]' AND Ad Name does not contain '[HOLD]'"
    test_filter_strict = "Campaign Name contains '[TEST]' AND Ad Name contains '[TESTING]' AND Ad Name does not contain '[HOLD]'"
    scale_filter = "Campaign Name contains '[SCALE]'"
    scale_filter_hold = "Campaign Name contains '[SCALE]' AND Ad Name does not contain '[HOLD]'"

    if profile == "s104_playbook":
        rules = [
            # Testing Pool (20%, [TEST]) — Ad level
            {
                "rule_id": "TEST_01_ZERO_CONV_KILL",
                "pool": "Testing (20%)",
                "entity_level": "Ad",
                "name_filter": test_filter,
                "schedule": "Every 30 min (建议午后运行，规避归因延迟误杀)",
                "conditions": f"Lifetime Spend > {sym}{round(anchor_tcpl * 2.0, 2)} (2.0× TCPL) AND Purchases = 0 AND Adds to Cart < 3",
                "action": "PAUSE_AD (自动关停零转化素材；ATC>=3 的潜力素材受保护)",
                "risk_level": "L3_SAFE_AUTO",
            },
            {
                "rule_id": "TEST_02_HIGH_CPA_CULL",
                "pool": "Testing (20%)",
                "entity_level": "Ad",
                "name_filter": test_filter,
                "schedule": "Daily 00:30 (账户时区)",
                "conditions": (
                    f"14d Spend > {sym}{round(anchor_tcpl * 3.0, 2)} (3.0× TCPL) "
                    f"AND 14d CPA > {sym}{round(anchor_tcpl * 1.4, 2)} (1.4× TCPL) "
                    f"AND 3d CPA > {sym}{round(anchor_tcpl * 1.3, 2)} (1.3× TCPL)"
                ),
                "action": "PAUSE_AD (淘汰高成本测新素材)",
                "risk_level": "L3_SAFE_AUTO",
            },
            {
                "rule_id": "TEST_03_WINNER_NOTIFY",
                "pool": "Testing (20%)",
                "entity_level": "Ad",
                "name_filter": test_filter_strict,
                "schedule": "Daily 09:00",
                "conditions": f"7d Purchases >= 3 AND 7d CPA <= {sym}{anchor_tcpl} (1.0× TCPL)",
                "action": "SEND_NOTIFICATION_ONLY (仅发毕业潜力通知，严禁自动在原帖改预算)",
                "risk_level": "L1_NOTIFY_ONLY",
            },
            # Scaling Pool (80%, [SCALE]) — budget layer
            {
                "rule_id": "SCALE_01_LOSS_TRIM_20",
                "pool": "Scaling (80%)",
                "entity_level": "Campaign/AdSet (预算所在层)",
                "name_filter": scale_filter,
                "schedule": "Daily 01:00 (严格每日仅触发一次 · Once a day)",
                "conditions": (
                    f"3d Spend > {sym}{round(anchor_tcpl * 6.0, 2)} (6.0× TCPL) "
                    f"AND 3d CPA > {sym}{round(anchor_tcpl * 1.15, 2)} (1.15× TCPL) "
                    f"AND Yesterday CPA > {sym}{round(anchor_tcpl * 1.20, 2)} (1.20× TCPL)"
                ),
                "action": "DECREASE_DAILY_BUDGET_20_PCT (柔性止血 -20%；勿在 Campaign 与 AdSet 双层同跑，防双降 36%)",
                "risk_level": "L2_GUARDED_AUTO",
            },
            {
                "rule_id": "SCALE_02_DAILY_BREAKER",
                "pool": "Scaling (80%)",
                "entity_level": "Ad Set / Ad",
                "name_filter": scale_filter_hold,
                "schedule": "Every 30 min (建议下午/晚间运行，规避归因延迟)",
                "conditions": f"Today Spend > {sym}{round(anchor_tcpl * 2.5, 2)} (2.5× TCPL) AND Today Purchases = 0",
                "action": "PAUSE + ALERT (单日零单熔断；恢复前须核查像素/落地页/支付并人工复核)",
                "risk_level": "L2_CIRCUIT_BREAKER",
            },
            {
                "rule_id": "SCALE_03_STEP_UP_20",
                "pool": "Scaling (80%)",
                "entity_level": "Campaign/AdSet (预算所在层)",
                "name_filter": scale_filter,
                "schedule": "Daily 01:30 (Once a day · S104 每日 +20% 口径，复利风险见冲突警示)",
                "conditions": (
                    f"3d Purchases >= 5 "
                    f"AND 3d CPA <= {sym}{round(anchor_tcpl * 0.85, 2)} (0.85× TCPL) "
                    f"AND Yesterday CPA <= {sym}{round(anchor_tcpl * 0.90, 2)} (0.90× TCPL)"
                ),
                "action": "INCREASE_DAILY_BUDGET_20_PCT (预算上限实现：条件写 Daily Budget < 上限÷1.2，防 +20% 越顶)",
                "risk_level": "L2_GUARDED_AUTO",
            },
        ]
        conflict_warning = (
            "⚠️ C25/C26 阈值冲突：本规则集为 S104 激进口径（2×/2.5× 止损、1.4×/1.3× 淘汰、每日 +20% 放量），"
            "与量化决策引擎 S25 口径（≥3×TCPL 才评判、>1.5×TCPL 才换、每 5 天 +20%）冲突。"
            "KB 明确「同账户只启用一套阈值体系」——若账户已跑 S25 诊断引擎，改用 threshold_profile='s25_aligned'。"
        )
        profile_note = "S104 playbook：自动关停/调预算动作已启用（L2/L3），Testing 池规则 3 仅通知。"
    else:  # s25_aligned — notify-only, consistent with in-app decision engine thresholds
        rules = [
            {
                "rule_id": "TEST_01_ZERO_CONV_REVIEW",
                "pool": "Testing (20%)",
                "entity_level": "Ad",
                "name_filter": test_filter,
                "schedule": "Daily 01:00",
                "conditions": f"Lifetime Spend > {sym}{round(anchor_tcpl * 3.0, 2)} (3.0× TCPL · S25 评判线) AND Purchases = 0 AND Adds to Cart < 3",
                "action": "SEND_NOTIFICATION_ONLY (S25：≥3×TCPL 才评判，2× 有 13% 误杀率——仅通知人工复核，不自动关停)",
                "risk_level": "L1_NOTIFY_ONLY",
            },
            {
                "rule_id": "TEST_02_HIGH_CPA_REVIEW",
                "pool": "Testing (20%)",
                "entity_level": "Ad",
                "name_filter": test_filter,
                "schedule": "Daily 00:30",
                "conditions": f"14d Spend > {sym}{round(anchor_tcpl * 3.0, 2)} (3.0× TCPL) AND 14d CPA > {sym}{round(anchor_tcpl * 1.5, 2)} (1.5× TCPL)",
                "action": "SEND_NOTIFICATION_ONLY (S25：>1.5×TCPL 才换概念——通知投手评审，不自动关停)",
                "risk_level": "L1_NOTIFY_ONLY",
            },
            {
                "rule_id": "TEST_03_WINNER_NOTIFY",
                "pool": "Testing (20%)",
                "entity_level": "Ad",
                "name_filter": test_filter_strict,
                "schedule": "Daily 09:00",
                "conditions": f"7d Purchases >= 3 AND 7d CPA <= {sym}{anchor_tcpl} (1.0× TCPL)",
                "action": "SEND_NOTIFICATION_ONLY (毕业候选信号，复制到 Scaling 由人工确认)",
                "risk_level": "L1_NOTIFY_ONLY",
            },
            {
                "rule_id": "SCALE_01_LOSS_TRIM_REVIEW",
                "pool": "Scaling (80%)",
                "entity_level": "Campaign/AdSet (预算所在层)",
                "name_filter": scale_filter,
                "schedule": "Daily 01:00",
                "conditions": f"3d CPA > {sym}{round(anchor_tcpl * 1.5, 2)} (1.5× TCPL) AND 3d Spend > {sym}{round(anchor_tcpl * 3.0, 2)}",
                "action": "SEND_NOTIFICATION_ONLY (S25 回滚口径：>1.5×TCPL 人工砍 20–30%，稳 2 周后 +10%/周)",
                "risk_level": "L1_NOTIFY_ONLY",
            },
            {
                "rule_id": "SCALE_02_DAILY_BREAKER_REVIEW",
                "pool": "Scaling (80%)",
                "entity_level": "Ad Set / Ad",
                "name_filter": scale_filter_hold,
                "schedule": "Every 30 min",
                "conditions": f"Today Spend > {sym}{round(anchor_tcpl * 3.0, 2)} (3.0× TCPL · 提门槛规避归因延迟) AND Today Purchases = 0",
                "action": "SEND_NOTIFICATION_ONLY + ALERT (异常熔断复核：查像素/落地页/支付后人工决定)",
                "risk_level": "L1_NOTIFY_ONLY",
            },
            {
                "rule_id": "SCALE_03_SCALE_UP_REVIEW",
                "pool": "Scaling (80%)",
                "entity_level": "Campaign/AdSet (预算所在层)",
                "name_filter": scale_filter,
                "schedule": "Daily 01:30",
                "conditions": (
                    f"3d Purchases >= 5 "
                    f"AND 3d CPA <= {sym}{round(anchor_tcpl * 0.85, 2)} (0.85× TCPL) "
                    f"AND Yesterday CPA <= {sym}{round(anchor_tcpl * 0.90, 2)} (0.90× TCPL)"
                ),
                "action": "SEND_NOTIFICATION_ONLY (S25 放量口径：达标后人工按每 5 天 +20% 执行，单次 ≥+30% 会重置学习，严禁规则每日自动 +20%)",
                "risk_level": "L1_NOTIFY_ONLY",
            },
        ]
        conflict_warning = (
            "ℹ️ s25_aligned 口径：6 条规则全部降级为 L1 通知（不自动关停/调预算），阈值与量化决策引擎一致"
            "（≥3×TCPL 才评判、>1.5×TCPL 才动、放量每 5 天 +20%）。自动化规则只做预警，动作保留人工——与 C25/C26「同账户只启用一套」原则兼容。"
        )
        profile_note = "S25 aligned：全通知模式，预算与关停动作 100% 人工，阈值与决策引擎同源。"

    return {
        "market": mkt,
        "sku_code": sku_code.upper(),
        "threshold_profile": profile,
        "profile_note": profile_note,
        "conflict_warning": conflict_warning,
        "retarget_note": (
            "[RETARGET] 再营销池不在 TEST/SCALE 两池假设内：TCPL 通常更低，需单独预算与规则；"
            "本编译器的 [SCALE] 过滤器不会命中 [RETARGET] Campaign（前缀标签不同），请勿混入。"
        ),
        "real_tcpl": real_tcpl,
        "platform_display_tcpl_anchor": anchor_tcpl,
        "under_attribution_rate_pct": under_attribution_rate_pct,
        "rules_count": len(rules),
        "rules": rules,
        "preflight_checklist": [
            "TCPL 已由财务确认且与三步校准输出一致；金额表已按当前 TCPL 重算",
            "Campaign/AdSet/Ad 命名通过 audit_meta_object_names（[TEST]/[SCALE] 池标签在 Campaign 名，Ad 名带 [TESTING]/[WINNER]/[HOLD]）",
            "规则作用层级 = 预算所在层级（CBO/ASC→Campaign，ABO→AdSet），无双层同跑",
            "每条规则含 Spent 门槛 + 时间范围 + Once a day（预算类）",
            "已选定唯一阈值体系（s104_playbook 或 s25_aligned），账户配置文档写明生效日期与复核人",
            "大促/手工改账户前暂停规则，结束后恢复并核对执行日志",
        ],
    }
