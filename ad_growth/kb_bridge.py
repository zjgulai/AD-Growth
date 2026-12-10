"""
AD-Agent Left-Brain Module 3: Knowledge Governance & Ontology Staging Bridge.
Strictly adheres to AD-Agent/src/kb_audit.py & src/kb_ops/ingest.py contracts:
- Mandatory 9 Frontmatter fields: title, doc_type, module, topic, status, created, updated, owner, source
- Valid status enum: {draft, review, stable, deprecated} (always emits 'draft' to staging/)
- Mandatory H2 sections: '## 核心问题', '## 系统解答', '## 高频问答索引'
- Exports Ontology Graph nodes conforming to graph/schema/classes.json
"""
import datetime
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from ad_growth.storage import AdGrowthStore

REQUIRED_FRONTMATTER_KEYS = (
    "title",
    "doc_type",
    "module",
    "topic",
    "status",
    "created",
    "updated",
    "owner",
    "source",
)
REQUIRED_H2_SECTIONS = ("## 核心问题", "## 系统解答", "## 高频问答索引")


def validate_ad_agent_card(markdown_text: str) -> dict[str, Any]:
    """Local mirror of AD-Agent/src/kb_audit.py gate checks."""
    errors: list[str] = []
    if not markdown_text.startswith("---\n"):
        errors.append("Missing YAML frontmatter opening '---'")
    parts = markdown_text.split("---", 2)
    if len(parts) < 3:
        errors.append("Unclosed YAML frontmatter")
        fm_text = ""
    else:
        fm_text = parts[1]

    for key in REQUIRED_FRONTMATTER_KEYS:
        if not re.search(rf"^{key}:\s*\S+", fm_text, re.M):
            errors.append(f"Missing required frontmatter field: {key}")

    m_status = re.search(r"^status:\s*(\S+)", fm_text, re.M)
    if m_status and m_status.group(1) not in {"draft", "review", "stable", "deprecated"}:
        errors.append(f"Invalid status value: {m_status.group(1)}")

    for sec in REQUIRED_H2_SECTIONS:
        if sec not in markdown_text:
            errors.append(f"Missing required H2 section: {sec}")

    return {"passed": len(errors) == 0, "errors": errors}


def propose_knowledge_card_to_staging(
    store: AdGrowthStore,
    competitor: str = "Eufy",
    staging_dir: str = "data/ad_agent_staging",
) -> dict[str, Any]:
    today = datetime.date.today().isoformat()
    whitespace = store.discover_whitespace()
    mismatches = store.get_mismatches(brand="Momcozy")
    brief = store.generate_counter_brief(competitor=competitor)

    pain = brief.get("pain_point_cluster", "cold_shield_heating")
    counter_sku = brief.get("momcozy_hero_sku", "Momcozy M9 Mobile Flow / S12 Pro")
    slug = re.sub(r"[^a-z0-9]+", "-", f"maternal-counter-{competitor}-{pain}".lower()).strip("-")

    leak_bullets = "\n".join(
        f"- **本品止损实证 ({m['ad_id']})**：检出 `{m['message_match']}` —— {m['action_recommendation']}"
        for m in mismatches[:3]
    ) or "- 当前本品在投落地页首屏闭环率 100%。"

    ws_bullets = "\n".join(
        f"- **{w['pain_point_cluster']} × {w['maternal_persona']}**（常青机会分 `{w['opportunity_score']}`，Momcozy 当前占比 `{w['momcozy_share_pct']}%`）：建议主推 `{w['recommended_momcozy_sku']}`。"
        for w in whitespace[:3]
    )

    card_md = f"""---
title: "母婴穿戴竞品攻防：{competitor} 常青痛点拆解与 {counter_sku} 反制SOP"
doc_type: card
module: competitor-analysis
topic: {slug}
status: draft
created: {today}
updated: {today}
owner: ad-growth-engine-v3
source: "AD-Growth v3.0 Longevity Pipeline + Meta Ad Library Snapshot ({today})"
---

## 核心问题

当核心竞品 **{competitor}** 围绕 `{pain}` 痛点跑出存活不少于 45 天的常青爆款时，Momcozy 投放与编导团队如何在遵守 **CEO 驾驶舱毛利红线（TikTok 净毛利不少于 20% / 全域 MER 不少于 4.0）** 与 **Meta 80/20 赛马规则** 的前提下实施高转化截胡，并堵住本品落地页医保路径漏损？

## 系统解答

### 1. 竞品常青骨架与反制钩子（L3 Creative 层）
- **对标竞品常青样本**：`{brief.get('competitor_reference_headline', '')}`（已存活 `{brief.get('proven_days_active', 60)}` 天）。
- **Momcozy 迎战主力产线**：`{counter_sku}`。
- **前 3 秒视觉钩子处方**：{brief.get('visual_hook_first_3s', '')}
- **核心口播与合规护栏**：{brief.get('spoken_script_core', '')}（**FDA 红线**：{brief.get('fda_compliance_guardrail', '')}）。

### 2. 落地页首屏与医保漏斗闭环（L4 Landing Page 层）
- **首屏一致性铁律**：{brief.get('landing_page_match_checklist', '')}
{leak_bullets}

### 3. 品类空白心智排期优先级（按 TCPL 20% Testing 槽位分配）
{ws_bullets}

## 高频问答索引

- **Q1：为什么不能直接给在跑老爆款替换这条新反击视频？**
  依据 `ad:IronRule/one-variable` 与 Meta 量化引擎规范，直接修改在跑广告素材会重置历史互动权重与学习期；必须在 20% Testing 池新建平行广告，跑满 14 天且满足不少于 5 个合格转化、CPA 不高于 TCPL 后再复制进 80% Scaling 池。
- **Q2：竞品打大额折扣时，TikTok 渠道能否直接跟进降价？**
  严禁盲目破价。依据 `CONFLICTS.md` 与 OGSM 整改红线，TikTok 渠道必须守住 **ROAS 不少于 8.0 且净毛利率不少于 20%**；低于该毛利线时一律改推「Aeroflow/FSA 医保 0 元核验」或「高毛利储奶袋赠品包」。
"""

    audit = validate_ad_agent_card(card_md)
    content_hash = hashlib.sha256(card_md.encode("utf-8")).hexdigest()[:16]

    out_root = Path(staging_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    md_path = out_root / f"{slug}-{content_hash}.md"
    graph_path = out_root / f"{slug}-{content_hash}.graph.json"

    already_existed = md_path.exists()
    if audit["passed"] and not already_existed:
        md_path.write_text(card_md, encoding="utf-8")

    ontology_payload = {
        "schema_version": "0.1.1",
        "staging_state": "distilled_pending_human_review",
        "nodes": [
            {"@type": "ad:Competitor", "id": f"comp:{competitor.lower()}", "label": competitor},
            {"@type": "ad:Product", "id": f"prod:{counter_sku}", "label": counter_sku},
            {"@type": "ad:Symptom", "id": f"sym:{pain}", "predicate": "pain_point_cluster", "value": pain},
            {"@type": "ad:Action", "id": f"act:counter-{slug}", "risk_level": "L2", "cooldown": "72h"},
            {"@type": "ad:KnowledgeAsset", "id": f"card:{slug}", "status": "draft", "path": str(md_path)},
        ],
    }
    if audit["passed"] and not already_existed:
        graph_path.write_text(json.dumps(ontology_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "status": "idempotent_hit" if already_existed else "staged_for_human_review",
        "kb_audit_passed": audit["passed"],
        "kb_audit_errors": audit["errors"],
        "staging_markdown_path": str(md_path),
        "staging_ontology_path": str(graph_path),
        "card_markdown_preview": card_md,
        "ontology_preview": ontology_payload,
    }
