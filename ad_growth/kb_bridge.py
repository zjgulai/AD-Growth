"""
AD-Agent Cross-Repo Governance & Auto kb_audit.py Verification Bridge (v3.5).
Strictly adheres to AD-Agent/src/kb_audit.py & src/kb_ops/ingest.py safety contracts:
1. Mandatory 9 Frontmatter fields: title, doc_type, module, topic, status, created, updated, owner, source.
2. Valid status enum: {draft, review, stable, deprecated}; staging proposals strictly emit status='draft'.
3. Mandatory H2 sections: '## 核心问题', '## 系统解答', '## 高频问答索引'.
4. Hard staging guardrail: ONLY writes inside AD-Agent/staging/... (explicitly blocks cards/ or traversal).
5. Automatically runs local AD-Agent/src/kb_audit.py via AD-Agent's own .venv Python and records full audit evidence.
"""
import base64
import datetime
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any
import httpx
from ad_growth.config import settings
from ad_growth.runtime_config import runtime_config
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent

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
MAX_STAGING_BYTES = 50 * 1024 * 1024  # AD-Agent ingest.py 50MB cap


def _yaml_double_quoted(value: Any) -> str:
    """Returns a YAML-compatible double-quoted scalar for user-influenced frontmatter values."""
    return json.dumps(str(value), ensure_ascii=False)


def _sanitize_staging_subdir(subdir: str) -> Path:
    """Enforces AD-Agent human-review boundary: target MUST stay inside staging/ and NEVER touch cards/."""
    clean = (subdir or "staging/ad-growth").strip().replace("\\", "/").strip("/")
    parts = [p for p in clean.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        raise ValueError(f"Unsafe staging subdir (path traversal blocked): '{subdir}'")
    lower_parts = [p.lower() for p in parts]
    if "cards" in lower_parts:
        raise ValueError(
            f"Safety Guardrail Blocked: Cannot write directly to main 'cards/' directory ('{subdir}'). "
            "Per AD-Agent ingest.py rules, automated proposals must land inside 'staging/' for human review."
        )
    if lower_parts[0] != "staging":
        raise ValueError(
            f"Safety Guardrail Blocked: AD_AGENT_STAGING_SUBDIR must start with 'staging/' (got '{subdir}')."
        )
    return Path(*parts)


def _detect_ad_agent_python(repo_path: Path, explicit_bin: str = "") -> str:
    """Prefers explicit env var -> AD-Agent's own .venv/venv Python -> current sys.executable."""
    candidates: list[Path] = []
    if explicit_bin:
        candidates.append(Path(explicit_bin).expanduser())
    for venv_name in (".venv", "venv"):
        candidates.append(repo_path / venv_name / "bin" / "python")
        candidates.append(repo_path / venv_name / "Scripts" / "python.exe")
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return str(cand.resolve())
    return sys.executable


def resolve_ad_agent_bridge(
    target_repo_path: str = "",
    staging_subdir: str = "",
    fallback_staging_dir: str = "",
) -> dict[str, Any]:
    """Resolves local AD-Agent repository, staging directory, kb_audit.py script & Python binary."""
    raw_repo = (target_repo_path or os.getenv("AD_AGENT_REPO_PATH") or settings.ad_agent_repo_path or "").strip()
    raw_subdir = (staging_subdir or os.getenv("AD_AGENT_STAGING_SUBDIR") or settings.ad_agent_staging_subdir or "staging/ad-growth").strip()
    fallback_dir = Path(fallback_staging_dir or settings.ad_agent_fallback_staging_dir or "data/ad_agent_staging")

    # Validate staging subdir immediately (fail-closed against cards/ misconfiguration)
    safe_rel_staging = _sanitize_staging_subdir(raw_subdir)

    resolved_repo: Path | None = None
    resolution_source = "not_found"

    if raw_repo:
        cand = Path(raw_repo).expanduser()
        if not cand.is_absolute():
            cand = (REPO_ROOT / cand).resolve()
        else:
            cand = cand.resolve()
        if cand.exists() and cand.is_dir():
            resolved_repo = cand
            resolution_source = "explicit_arg" if target_repo_path else "env_AD_AGENT_REPO_PATH"
    elif settings.ad_agent_auto_discover:
        for sibling_name in ("AD-Agent", "ad-agent"):
            sib = (REPO_ROOT.parent / sibling_name).resolve()
            if sib.exists() and sib.is_dir() and (sib / "src" / "kb_audit.py").exists():
                resolved_repo = sib
                resolution_source = "auto_discovered_sibling"
                break

    if resolved_repo is not None:
        kb_audit_script = resolved_repo / "src" / "kb_audit.py"
        staging_target = (resolved_repo / safe_rel_staging).resolve()
        # Final containment assertion
        if resolved_repo not in staging_target.parents:
            raise ValueError(f"Staging target escaped AD-Agent repo root: {staging_target}")
        explicit_py = (os.getenv("AD_AGENT_PYTHON_BIN") or settings.ad_agent_python_bin or "").strip()
        py_bin = _detect_ad_agent_python(resolved_repo, explicit_py)
        return {
            "connected": True,
            "mode": "cross_repo_local_ad_agent",
            "resolution_source": resolution_source,
            "ad_agent_repo_path": str(resolved_repo),
            "staging_dir": str(staging_target),
            "kb_audit_script": str(kb_audit_script) if kb_audit_script.exists() else None,
            "kb_audit_available": kb_audit_script.exists(),
            "python_bin": py_bin,
        }

    fb_abs = fallback_dir.resolve() if fallback_dir.is_absolute() else (REPO_ROOT / fallback_dir).resolve()
    return {
        "connected": False,
        "mode": "local_fallback_staging",
        "resolution_source": resolution_source,
        "ad_agent_repo_path": raw_repo or None,
        "staging_dir": str(fb_abs),
        "kb_audit_script": None,
        "kb_audit_available": False,
        "python_bin": sys.executable,
    }


def validate_ad_agent_card(markdown_text: str) -> dict[str, Any]:
    """Local fail-closed mirror of AD-Agent/src/kb_audit.py card frontmatter & section contract."""
    errors: list[str] = []
    byte_len = len(markdown_text.encode("utf-8"))
    if byte_len > MAX_STAGING_BYTES:
        errors.append(f"Payload exceeds AD-Agent 50MB staging limit ({byte_len} bytes)")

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
    if m_status:
        st_val = m_status.group(1).strip("'\"")
        if st_val not in {"draft", "review", "stable", "deprecated"}:
            errors.append(f"Invalid status value: {st_val}")
        elif st_val != "draft":
            errors.append(f"Staging proposals must have status='draft' (got '{st_val}')")

    for sec in REQUIRED_H2_SECTIONS:
        if sec not in markdown_text:
            errors.append(f"Missing required H2 section: {sec}")

    return {"passed": len(errors) == 0, "errors": errors, "size_bytes": byte_len}


def run_external_kb_audit(
    bridge_info: dict[str, Any],
    staged_md_path: Path | None = None,
    extra_args: str = "",
    timeout_sec: int | None = None,
) -> dict[str, Any]:
    """Executes local AD-Agent/src/kb_audit.py inside AD-Agent repo cwd and captures full audit verdict."""
    if not bridge_info.get("connected") or not bridge_info.get("kb_audit_available"):
        return {
            "executed": False,
            "passed": None,
            "reason": "Local AD-Agent repo or src/kb_audit.py not found; local fail-closed 9-field gate used instead.",
        }

    repo_path = Path(bridge_info["ad_agent_repo_path"])
    audit_script = Path(bridge_info["kb_audit_script"])
    py_bin = bridge_info["python_bin"]
    timeout = max(1, int(timeout_sec or settings.ad_agent_audit_timeout_sec))

    cmd = [py_bin, str(audit_script)]
    arg_str = (extra_args or os.getenv("AD_AGENT_AUDIT_ARGS") or settings.ad_agent_audit_args or "").strip()
    if arg_str:
        try:
            cmd.extend(shlex.split(arg_str))
        except ValueError as exc:
            return {
                "executed": False,
                "passed": False,
                "returncode": -1,
                "command": " ".join(cmd),
                "error": f"Invalid AD_AGENT_AUDIT_ARGS: {exc}",
            }
    elif staged_md_path is not None:
        # Only pass --file / --path if kb_audit.py source explicitly declares that CLI option
        try:
            script_src = audit_script.read_text(encoding="utf-8", errors="ignore")
            if "--file" in script_src:
                cmd.extend(["--file", str(staged_md_path)])
            elif "--card" in script_src:
                cmd.extend(["--card", str(staged_md_path)])
        except OSError:
            pass

    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo_path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "executed": True,
            "passed": proc.returncode == 0,
            "returncode": proc.returncode,
            "command": " ".join(cmd),
            "cwd": str(repo_path),
            "python_bin": py_bin,
            "duration_ms": duration_ms,
            "stdout": (proc.stdout or "").strip()[-2000:],
            "stderr": (proc.stderr or "").strip()[-1000:],
        }
    except subprocess.TimeoutExpired:
        return {
            "executed": True,
            "passed": False,
            "returncode": -1,
            "command": " ".join(cmd),
            "error": f"kb_audit.py timed out after {timeout}s",
        }
    except Exception as exc:
        return {
            "executed": False,
            "passed": False,
            "returncode": -1,
            "command": " ".join(cmd),
            "error": f"Failed to execute kb_audit.py: {exc}",
        }


def check_ad_agent_bridge_status(target_repo_path: str = "", staging_subdir: str = "") -> dict[str, Any]:
    """Returns live connectivity status between AD-Growth and local AD-Agent repository."""
    try:
        info = resolve_ad_agent_bridge(target_repo_path=target_repo_path, staging_subdir=staging_subdir)
    except ValueError as exc:
        return {"connected": False, "error": str(exc)}

    staging_dir = Path(info["staging_dir"])
    staged_cards = sorted(p.name for p in staging_dir.glob("*.md")) if staging_dir.exists() else []
    return {
        **info,
        "staging_exists": staging_dir.exists(),
        "staged_cards_count": len(staged_cards),
        "recent_staged_cards": staged_cards[-10:],
        "auto_kb_audit_enabled": settings.ad_agent_run_kb_audit,
        "github_pr_configured": bool(settings.ad_agent_github_token and settings.ad_agent_github_repo),
        "github_repo": settings.ad_agent_github_repo,
        "setup_hint": (
            "已成功直连本地 AD-Agent 仓库，投递将自动写入 staging/ 并触发 src/kb_audit.py 验收。"
            if info["connected"]
            else "未检测到本地 AD-Agent 仓库。请在 AD-Growth/.env 设置 AD_AGENT_REPO_PATH=/你的路径/AD-Agent。"
        ),
    }


def _counter_sku_code(counter_line: str) -> str:
    text = str(counter_line or "").upper().replace("-", " ")
    patterns = [
        ("AIR 1", "AIR_1"), ("AIR_1", "AIR_1"),
        ("S12", "S12_PRO"), ("M9", "M9"), ("M5", "M5"),
        ("V2", "V2"), ("JELLY", "JELLY_BRA"),
    ]
    hits = [(text.find(pattern), sku) for pattern, sku in patterns if text.find(pattern) >= 0]
    return min(hits)[1] if hits else "M5"


def propose_knowledge_card_to_staging(
    store: AdGrowthStore,
    competitor: str = "Eufy",
    pain_point: str | None = None,
    staging_dir: str = "",
    target_repo_path: str = "",
    staging_subdir: str = "",
    run_audit: bool | None = None,
    dry_run: bool = False,
    custom_notes: str = "",
) -> dict[str, Any]:
    competitor = (competitor or "Eufy").strip()
    if not competitor or len(competitor) > 120:
        raise ValueError("competitor must be 1-120 characters")
    if pain_point is not None and len(pain_point) > 120:
        raise ValueError("pain_point must be <= 120 characters")

    today = datetime.date.today().isoformat()
    cfg_full = runtime_config.get_full_payload()
    params = cfg_full["params"]
    active_preset_name = cfg_full["active_preset_name"]

    whitespace = store.discover_whitespace()
    mismatches = store.get_mismatches(brand="Momcozy")
    brief = store.generate_counter_brief(competitor=competitor, pain_point=pain_point)

    pain = brief.get("pain_point_cluster", pain_point or "cold_shield_heating")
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
title: {_yaml_double_quoted(f"母婴穿戴竞品攻防：{competitor} 常青痛点拆解与 {counter_sku} 反制SOP")}
doc_type: card
module: competitor-analysis
topic: {slug}
status: draft
created: {today}
updated: {today}
owner: ad-growth-engine-v4.2
source: {_yaml_double_quoted(f"AD-Growth v4.2 Content Pipeline | Preset: {active_preset_name} ({today})")}
---

## 核心问题

当核心竞品 **{competitor}** 围绕 `{pain}` 痛点跑出存活不少于 `{int(params['evergreen_winner_min_days'])}` 天的常青爆款时，Momcozy 投放与编导团队如何在当前生效预设 **「{active_preset_name}」**（Shopify ROAS 基准 `{params['shopify_target_roas']}x` / TikTok 净毛利红线 `{params['tiktok_min_margin_pct']}%` / 安全库存锁 `{params['min_inventory_safe_pct']}%`）与 Meta 赛马规则下实施高转化截胡，并堵住本品落地页医保路径漏损？

## 系统解答

### 1. 竞品常青骨架与反制钩子（L3 Creative 层）
- **对标竞品常青样本**：`{brief.get('competitor_reference_headline', '')}`（已存活 `{brief.get('proven_days_active', 60)}` 天）。
- **Momcozy 迎战主力产线**：`{counter_sku}`。
- **前 3 秒视觉钩子处方**：{brief.get('visual_hook_first_3s', '')}
- **核心口播与合规护栏**：{brief.get('spoken_script_core', '')}（**FDA 红线**：{brief.get('fda_compliance_guardrail', '')}）。

### 2. 落地页首屏与医保漏斗闭环（L4 Landing Page 层）
- **首屏一致性铁律**：{brief.get('landing_page_match_checklist', '')}
{leak_bullets}

### 3. 品类空白心智排期优先级（按 TCPL 槽位分配）
- 当前预算切分：Scaling `{round(float(params['scaling_budget_ratio'])*100,1)}%` / Testing `{round((1-float(params['scaling_budget_ratio']))*100,1)}%`，窗口 `{int(params['tcpl_slot_window_days'])}` 天，每 5 天安全加预算上限 `+{params['safe_5d_scale_step_pct']}%`。
{ws_bullets}

## 高频问答索引

- **Q1：为什么不能直接给在跑老爆款替换这条新反击视频？**
  依据 `ad:IronRule/one-variable` 与 Meta 量化引擎规范，直接修改在跑广告素材会重置历史互动权重与学习期；必须在 Testing 池新建平行广告，跑满 `{int(params['graduation_min_days'])}` 天且满足不少于 `{int(params['graduation_min_qual_conv'])}` 个合格转化、CPA 不高于 TCPL 后再复制进 Scaling 池。
- **Q2：竞品打大额折扣时，TikTok 渠道能否直接跟进降价？**
  严禁盲目破价。依据 `CONFLICTS.md` 与当前预设红线，TikTok 渠道必须守住 **ROAS 不少于 `{params['tiktok_target_roas']}x` 且净毛利率不少于 `{params['tiktok_min_margin_pct']}%`**；低于该毛利线时一律改推「Aeroflow/FSA 医保 0 元核验」或「高毛利储奶袋赠品包」。
"""

    local_audit = validate_ad_agent_card(card_md)
    content_hash = hashlib.sha256(card_md.encode("utf-8")).hexdigest()[:16]

    from ad_growth.compliance_gate import audit_creative_compliance, BLOCKED_VETO

    compliance_verdict = audit_creative_compliance(
        card_md + ("\n" + str(custom_notes) if custom_notes else ""),
        market="NA",
        sku_code=_counter_sku_code(counter_sku),
        asset_type="knowledge_card_markdown",
    )
    if compliance_verdict["verdict"] == BLOCKED_VETO:
        return {
            "status": "blocked_by_compliance_veto",
            "bridge_mode": "not_dispatched",
            "ad_agent_connected": False,
            "kb_audit_passed": False,
            "kb_audit_errors": local_audit["errors"],
            "external_kb_audit": {"executed": False, "reason": "Blocked by v4.2 four-gate compliance veto before staging/PR dispatch"},
            "compliance_verdict": compliance_verdict,
            "compliance_audit": compliance_verdict,
            "card_markdown_preview": card_md,
        }

    # Resolve destination: explicit staging_dir (used by isolated unit tests) OR cross-repo bridge
    if staging_dir:
        explicit_parts = [p.lower() for p in Path(staging_dir).parts]
        if "cards" in explicit_parts:
            raise ValueError("Safety Guardrail Blocked: explicit staging_dir cannot point at main 'cards/' directory.")
        bridge_info = {
            "connected": False,
            "mode": "explicit_staging_dir",
            "resolution_source": "explicit_staging_dir",
            "ad_agent_repo_path": None,
            "staging_dir": str(Path(staging_dir).resolve()),
            "kb_audit_script": None,
            "kb_audit_available": False,
            "python_bin": sys.executable,
        }
    else:
        bridge_info = resolve_ad_agent_bridge(
            target_repo_path=target_repo_path,
            staging_subdir=staging_subdir,
        )

    out_root = Path(bridge_info["staging_dir"])
    md_path = out_root / f"{slug}-{content_hash}.md"
    graph_path = out_root / f"{slug}-{content_hash}.graph.json"
    manifest_path = out_root / f"{slug}-{content_hash}.manifest.json"

    ontology_payload = {
        "schema_version": "0.1.1",
        "staging_state": "distilled",
        "review_required": True,
        "compliance_gate": compliance_verdict,
        "nodes": [
            {"@type": "ad:Competitor", "id": f"comp:{competitor.lower()}", "label": competitor},
            {"@type": "ad:Product", "id": f"prod:{counter_sku}", "label": counter_sku},
            {"@type": "ad:Symptom", "id": f"sym:{pain}", "predicate": "pain_point_cluster", "value": pain},
            {"@type": "ad:Action", "id": f"act:counter-{slug}", "risk_level": "L2", "cooldown": f"{int(params['cooldown_min_hours'])}h"},
            {"@type": "ad:KnowledgeAsset", "id": f"card:{slug}", "status": "draft", "path": str(md_path)},
        ],
    }



    if (
        not staging_dir
        and not dry_run
        and not bridge_info.get("connected")
        and settings.ad_agent_github_token
        and settings.ad_agent_github_repo
    ):
        return propose_card_via_github_pr(
            store,
            competitor=competitor,
            pain_point=pain_point,
            staging_subdir=staging_subdir or settings.ad_agent_staging_subdir,
            card_md=card_md,
            ontology_payload=ontology_payload,
            slug=slug,
            content_hash=content_hash,
            local_audit=local_audit,
            compliance_sku_code=_counter_sku_code(counter_sku),
        )

    if dry_run:
        return {
            "status": "dry_run_preview",
            "bridge_mode": bridge_info["mode"],
            "ad_agent_connected": bridge_info["connected"],
            "target_staging_dir": str(out_root),
            "planned_markdown_path": str(md_path),
            "kb_audit_passed": local_audit["passed"],
            "kb_audit_errors": local_audit["errors"],
            "external_kb_audit": {"executed": False, "reason": "dry_run=True"},
            "card_markdown_preview": card_md,
            "ontology_preview": ontology_payload,
            "compliance_verdict": compliance_verdict,
            "compliance_audit": compliance_verdict,
        }

    if not local_audit["passed"]:
        return {
            "status": "blocked_by_local_precheck",
            "bridge_mode": bridge_info["mode"],
            "ad_agent_connected": bridge_info["connected"],
            "kb_audit_passed": False,
            "kb_audit_errors": local_audit["errors"],
            "external_kb_audit": {"executed": False, "reason": "Blocked fail-closed before disk write"},
            "card_markdown_preview": card_md,
            "compliance_verdict": compliance_verdict,
            "compliance_audit": compliance_verdict,
        }

    out_root.mkdir(parents=True, exist_ok=True)
    already_existed = md_path.exists()
    if not already_existed:
        md_path.write_text(card_md, encoding="utf-8")
        graph_path.write_text(json.dumps(ontology_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    should_run_audit = settings.ad_agent_run_kb_audit if run_audit is None else run_audit
    external_audit = (
        run_external_kb_audit(bridge_info=bridge_info, staged_md_path=md_path)
        if should_run_audit
        else {"executed": False, "passed": None, "reason": "Skipped by run_audit=False"}
    )

    manifest_payload = {
        "schema": "ad-agent-staging-manifest/v1",
        "stage": "distilled",
        "human_review_required": True,
        "source_repo": "AD-Growth",
        "source_version": "4.2.0-content",
        "active_preset": active_preset_name,
        "content_sha256": content_hash,
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "card_file": md_path.name,
        "ontology_file": graph_path.name,
        "local_precheck": local_audit,
        "v42_compliance_verdict": compliance_verdict,
        "compliance_audit": compliance_verdict,
        "external_kb_audit": external_audit,
    }
    manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    overall_passed = local_audit["passed"] and (external_audit.get("passed") is not False)
    return {
        "status": "idempotent_hit" if already_existed else "staged_for_human_review",
        "bridge_mode": bridge_info["mode"],
        "ad_agent_connected": bridge_info["connected"],
        "ad_agent_repo_path": bridge_info["ad_agent_repo_path"],
        "kb_audit_passed": overall_passed,
        "local_precheck": local_audit,
        "kb_audit_errors": local_audit["errors"],
        "external_kb_audit": external_audit,
        "staging_markdown_path": str(md_path),
        "staging_ontology_path": str(graph_path),
        "staging_manifest_path": str(manifest_path),
        "card_markdown_preview": card_md,
        "ontology_preview": ontology_payload,
        "compliance_verdict": compliance_verdict,
        "compliance_audit": compliance_verdict,
    }



def propose_card_via_github_pr(
    store,
    competitor: str = "Eufy",
    pain_point: str | None = None,
    staging_subdir: str = "staging/ad-growth",
    *,
    card_md: str | None = None,
    ontology_payload: dict[str, Any] | None = None,
    slug: str | None = None,
    content_hash: str | None = None,
    local_audit: dict[str, Any] | None = None,
    compliance_sku_code: str | None = None,
) -> dict[str, Any]:
    """Creates a draft GitHub PR with validated staging artifacts; the cards/ boundary remains fail-closed."""
    rel = _sanitize_staging_subdir(staging_subdir)
    if card_md is None or ontology_payload is None or slug is None or content_hash is None:
        preview = propose_knowledge_card_to_staging(
            store=store,
            competitor=competitor,
            pain_point=pain_point,
            staging_dir=str(Path(settings.ad_agent_fallback_staging_dir) / "_cloud_preview"),
            run_audit=False,
            dry_run=True,
        )
        if not preview.get("kb_audit_passed"):
            return {"status": "blocked_by_local_precheck", "errors": preview.get("kb_audit_errors", [])}
        card_md = preview["card_markdown_preview"]
        ontology_payload = preview["ontology_preview"]
        md_name = Path(preview["planned_markdown_path"]).name
        slug = md_name[:-3]
        content_hash = md_name.rsplit("-", 1)[-1].replace(".md", "")
        hash_suffix = f"-{content_hash}"
        if slug.endswith(hash_suffix):
            slug = slug[:-len(hash_suffix)]
        local_audit = {"passed": preview["kb_audit_passed"], "errors": preview.get("kb_audit_errors", [])}
        compliance_sku_code = compliance_sku_code or preview.get("compliance_verdict", {}).get("sku_code")

    token = settings.ad_agent_github_token
    repo = settings.ad_agent_github_repo
    base = settings.ad_agent_github_base_branch or "main"
    if not token or not repo:
        raise ValueError("AD_AGENT_GITHUB_TOKEN and AD_AGENT_GITHUB_REPO are required for cloud_github_draft_pr")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("AD_AGENT_GITHUB_REPO must use owner/repo format")

    audit = local_audit or validate_ad_agent_card(card_md)
    if not audit.get("passed"):
        return {"status": "blocked_by_local_precheck", "errors": audit.get("errors", [])}

    from ad_growth.compliance_gate import audit_creative_compliance, BLOCKED_VETO

    compliance_verdict = audit_creative_compliance(
        card_md,
        market="NA",
        sku_code=(compliance_sku_code or "M5"),
        asset_type="knowledge_card_markdown",
    )
    if compliance_verdict["verdict"] == BLOCKED_VETO:
        return {
            "status": "blocked_by_compliance_veto",
            "bridge_mode": "not_dispatched",
            "compliance_verdict": compliance_verdict,
            "compliance_audit": compliance_verdict,
            "kb_audit_passed": False,
            "human_review_required": True,
        }

    branch = f"staging/ad-growth-{re.sub(r'[^a-z0-9-]+', '-', slug.lower())[:44]}-{content_hash[:8]}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    api = f"https://api.github.com/repos/{repo}"
    md_name = f"{slug}-{content_hash}.md" if not slug.endswith(content_hash) else f"{slug}.md"
    stem = md_name[:-3]
    manifest = {
        "schema": "ad-agent-staging-manifest/v1",
        "stage": "distilled",
        "human_review_required": True,
        "source_repo": "AD-Growth",
        "source_version": "4.2.0-content",
        "content_sha256": content_hash,
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "card_file": md_name,
        "ontology_file": f"{stem}.graph.json",
        "local_precheck": audit,
        "v42_compliance_verdict": compliance_verdict,
        "compliance_audit": compliance_verdict,
    }
    files = {
        md_name: card_md,
        f"{stem}.graph.json": json.dumps(ontology_payload, ensure_ascii=False, indent=2),
        f"{stem}.manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2),
    }

    with httpx.Client(timeout=20.0, headers=headers) as client:
        ref_resp = client.get(f"{api}/git/ref/heads/{urllib.parse.quote(base, safe='')}")
        ref_resp.raise_for_status()
        base_sha = ref_resp.json()["object"]["sha"]
        branch_resp = client.post(f"{api}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": base_sha})
        branch_exists = branch_resp.status_code == 422
        if not branch_exists:
            branch_resp.raise_for_status()
        for name, text in files.items():
            encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
            content_path = f"{rel.as_posix()}/{name}"
            payload = {"message": f"stage {name}", "branch": branch, "content": encoded}
            if branch_exists:
                existing = client.get(f"{api}/contents/{content_path}?ref={urllib.parse.quote(branch, safe='')}")
                if existing.status_code == 200 and isinstance(existing.json(), dict) and existing.json().get("sha"):
                    payload["sha"] = existing.json()["sha"]
            put_resp = client.put(f"{api}/contents/{content_path}", json=payload)
            put_resp.raise_for_status()
        pr_resp = client.post(
            f"{api}/pulls",
            json={
                "title": f"Staging: {competitor} counter-card",
                "head": branch,
                "base": base,
                "draft": True,
                "body": "Generated by AD-Growth v4.2 content workbench. Human review is required before merge.",
            },
        )
        idempotent_hit = False
        if pr_resp.status_code == 422:
            owner = repo.split("/", 1)[0]
            head_query = urllib.parse.quote(f"{owner}:{branch}", safe="")
            existing_prs = client.get(f"{api}/pulls?head={head_query}&state=open")
            existing_prs.raise_for_status()
            prs = existing_prs.json()
            if not prs:
                raise ValueError("GitHub branch exists but no open draft PR was found for idempotent cloud delivery")
            pr = prs[0]
            idempotent_hit = True
        else:
            pr_resp.raise_for_status()
            pr = pr_resp.json()

    return {
        "status": "idempotent_hit" if idempotent_hit else "cloud_github_draft_pr_created",
        "bridge_mode": "cloud_github_draft_pr",
        "ad_agent_connected": False,
        "github_repo": repo,
        "base_branch": base,
        "branch": branch,
        "staging_subdir": rel.as_posix(),
        "files_written": sorted(files),
        "pr_number": pr.get("number"),
        "pr_url": pr.get("html_url"),
        "draft": pr.get("draft", True),
        "kb_audit_passed": audit.get("passed", False),
        "compliance_verdict": compliance_verdict,
        "compliance_audit": compliance_verdict,
        "human_review_required": True,
    }
