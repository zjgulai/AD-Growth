"""
Executive Weekly Snapshot Exporter (Standalone HTML + Print-Ready A4 PDF).
Bundles:
1. Active Business Scenario Preset & L0 Tracking Health Banner
2. C1-C23 Dual-Caliber KPI Scorecard (CEO RMB Full Caliber vs Platform USD Execution Caliber)
3. Momcozy 6-SKU Margin/Inventory Gate Matrix + TCPL 80/20 Slot Schedule
4. G0-G8 Eight-Gate Five-Part Action Tickets (with color-coded funnel chains)
5. Category-Wide Longevity-Weighted Pain Point Distribution, 5-Brand Benchmarks, Whitespace & LP Leak Audit
6. Active Runtime Parameters, Business Calibers & Formula Appendix (highlighting non-default overrides)
"""
import datetime as dt
import html
from pathlib import Path
from typing import Any
from ad_growth.decision_engine import (
    TrackingHealthL0,
    generate_8gate_five_part_tickets,
    schedule_80_20_testing_slots,
)
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.causal_store import CausalStore
from ad_growth.order_reconciler import build_live_l0_health
from ad_growth.runtime_config import runtime_config
from ad_growth.storage import AdGrowthStore
from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _compute_category_pain_distribution(ads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    weights: dict[str, float] = {}
    counts: dict[str, int] = {}
    for a in ads:
        pain = str(a.get("pain_point_cluster") or "unknown")
        w = float(a.get("signal_weight") or 1.0)
        weights[pain] = weights.get(pain, 0.0) + w
        counts[pain] = counts.get(pain, 0) + 1
    total_w = max(0.01, sum(weights.values()))
    ranked = sorted(weights.items(), key=lambda x: -x[1])
    return [
        {
            "label": k,
            "count": counts[k],
            "weight": round(v, 2),
            "pct": round(100.0 * v / total_w, 1),
        }
        for k, v in ranked
    ]


def _priority_rank(priority: str) -> int:
    if "P0" in priority:
        return 0
    if "P1" in priority:
        return 1
    if "P2" in priority:
        return 2
    if "LOCKED" in priority:
        return 3
    return 4


def build_weekly_executive_snapshot(
    store: AdGrowthStore,
    daily_budget_usd: float = 1500.0,
    focus_sku: str = "M5",
    focus_channel: str = "tiktok_shop",
    simulate_p0_halt: bool = False,
    report_title: str = "Momcozy 母婴跨境广告增长与投放风控周报",
) -> dict[str, Any]:
    """Collects all live Dual-Brain data and renders a standalone print-ready HTML/PDF executive report."""
    now = dt.datetime.now()
    generated_at = now.strftime("%Y-%m-%d %H:%M")
    iso_week = f"{now.isocalendar().year}-W{now.isocalendar().week:02d}"

    cfg_payload = runtime_config.get_full_payload()
    params = cfg_payload["params"]
    active_preset_id = cfg_payload["active_preset_id"]
    active_preset_name = cfg_payload["active_preset_name"]
    active_preset_obj = next((p for p in cfg_payload["presets"] if p["preset_id"] == active_preset_id), None)
    preset_desc = (
        active_preset_obj["description"]
        if active_preset_obj
        else "基于 AD-Agent 规则体系进行的自定义微调参数组合。"
    )
    preset_badge = active_preset_obj["badge"] if active_preset_obj else "⚙️ 自定义参数"

    # Left-Brain: Live Meta CSV (if uploaded) or Default Snapshot -> G0-G8 Tickets + 80/20 Slot Schedule
    persisted_ads, audit_meta = store.load_meta_performance_ads()
    l0_health, live_g2_rec = build_live_l0_health(store=store, simulate_p0_halt=simulate_p0_halt)
    diagnosis = generate_8gate_five_part_tickets(
        ads=persisted_ads,
        l0_health=l0_health,
        daily_budget_usd=daily_budget_usd,
        data_source_meta=audit_meta,
    )
    active_testing_cnt = (
        sum(1 for a in persisted_ads if a.campaign_role == "testing_20")
        if persisted_ads is not None
        else 2
    )
    whitespace = store.discover_whitespace()
    slot_plan = schedule_80_20_testing_slots(
        total_daily_budget_usd=daily_budget_usd,
        sku_code=focus_sku,
        channel=focus_channel,
        active_testing_ads=active_testing_cnt,
        whitespace_opportunities=whitespace,
    )

    # Evaluate all 6 SKUs across focus_channel for the Executive SKU Gate Matrix
    sku_gates = [
        evaluate_sku_economics_gate(s["sku_code"], focus_channel)
        for s in cfg_payload["skus"]
    ]

    # Right-Brain: Category Telemetry, Pain-Point Distribution, 5-Brand Benchmarks & LP Mismatches
    telemetry = store.get_telemetry()
    all_ads = store.list_ads(brand="all", winners_only=False)
    pain_dist = _compute_category_pain_distribution(all_ads)
    mismatches = store.get_mismatches(brand="all")

    core_brands = ["Momcozy", "Eufy", "Elvie", "Medela", "Spectra"]
    brand_rows = []
    for b in core_brands:
        fp = store.get_brand_fingerprint(b, weighted=True)
        top_pain = (fp["distributions"].get("pain_point_cluster") or [{"label": "-", "pct": 0}])[0]
        top_hook = (fp["distributions"].get("hook_archetype") or [{"label": "-", "pct": 0}])[0]
        top_ins = (fp["distributions"].get("trust_insurance_lever") or [{"label": "-", "pct": 0}])[0]
        brand_rows.append(
            {
                "brand": b,
                "ad_count": fp["ad_count"],
                "lp_match_rate": fp["lp_match_rate"],
                "top_pain": f"{top_pain['label']} ({top_pain['pct']}%)",
                "top_hook": f"{top_hook['label']} ({top_hook['pct']}%)",
                "top_trust": f"{top_ins['label']} ({top_ins['pct']}%)",
            }
        )

    sorted_tickets = sorted(diagnosis["tickets"], key=lambda t: _priority_rank(t["priority"]))
    p0_tickets = [t for t in sorted_tickets if "P0" in t["priority"]]
    acc = diagnosis["account_summary"]
    l0 = diagnosis["l0_gate"]
    ds = diagnosis["data_source"]
    econ = slot_plan["economics_gate"]
    bs = slot_plan["budget_split"]
    sm = slot_plan["slot_math"]

    ds_label = (
        f"Meta Ads Manager 实测导出表 ({ds.get('source_filename', 'CSV')} · 币种 {ds.get('detected_currency', 'USD')} · 净入库 {ds.get('unique_ads_loaded', acc['ads_evaluated'])} 条)"
        if ds and ds.get("mode") == "uploaded_meta_csv"
        else f"Momcozy 基准账户快照 ({acc['ads_evaluated']} 条广告)"
    )

    # Render HTML fragments
    sku_matrix_rows_html = "".join(
        f"""<tr>
          <td><strong>{_esc(g['sku']['sku_code'])}</strong><div class="sub">{_esc(g['sku']['display_name'])}</div></td>
          <td class="num">${g['sku']['aov_usd']:.2f}</td>
          <td class="num">{g['sku']['base_gross_margin_pct']}% / <strong style="color:{'#be123c' if g['sku']['tiktok_net_margin_pct'] < params['tiktok_min_margin_pct'] else '#047857'}">{g['sku']['tiktok_net_margin_pct']}%</strong></td>
          <td class="num" style="color:{'#be123c' if g['inventory_locked'] else '#047857'};font-weight:700;">{g['sku']['inventory_rate_pct']}%</td>
          <td class="num">${g['caliber_exec_usd']['tcpl_anchor_usd']:.2f}</td>
          <td class="num">¥{g['caliber_ceo_rmb']['expected_180d_ltv_rmb']:.0f} ({g['caliber_ceo_rmb']['ltv_to_cac_ratio']}x)</td>
          <td>{'<span class="pill pill-green">✅ 双闸放行</span>' if g['gate_passed'] else '<span class="pill pill-red">🚨 ' + ('库存锁 ' if g['inventory_locked'] else '') + ('毛利锁' if g['margin_locked'] else '') + '</span>'}</td>
        </tr>"""
        for g in sku_gates
    )

    slot_queue_html = (
        "".join(
            f"""<div class="slot-item">
              <div class="slot-head">
                <strong>测试槽位 #{q['slot_index']}：{_esc(q['pain_point_cluster'])} × {_esc(q['maternal_persona'])}</strong>
                <span class="pill pill-blue">Opp {q['opportunity_score']}</span>
              </div>
              <div class="sub">迎战产线：<strong>{_esc(q['assigned_sku'])}</strong> ｜ 优惠护栏：{_esc(q['offer_guardrail'])}</div>
              <div class="mono-line">Day 7 止损：{_esc(q['day7_kill_rule'])} ｜ Day 14 毕业：{_esc(q['day14_graduation_rule'])}</div>
            </div>"""
            for q in slot_plan["recommended_slot_queue"]
        )
        or f'<div class="callout callout-red">🔒 当前无可用上新槽位（库存低于 {params["min_inventory_safe_pct"]}% 触发防断货锁，或当前活跃测试广告 {sm["active_testing_ads"]} 条已达槽位上限 {sm["max_testing_slots"]} 条，严禁超发稀释学习期预算）。</div>'
    )

    tickets_html_rows = []
    for t in sorted_tickets:
        fp = t["five_part_contract"]
        fn = t.get("funnel_snapshot") or {}
        p_cls = (
            "pill-red" if "P0" in t["priority"]
            else ("pill-amber" if "LOCKED" in t["priority"] else ("pill-green" if ("GRADUATE" in t["priority"] or "HEALTHY" in t["priority"]) else "pill-blue"))
        )
        locks = (
            "".join(f'<div class="lock-note">🔒 {_esc(g)}</div>' for g in t.get("gates_locked", []))
            or '<div class="ok-note">✅ 8 道安全闸全通</div>'
        )
        funnel_pills = ""
        if "spend_usd" in fn:
            def pill_metric(label: str, key: str, threshold: float, direction: str, suffix: str = "%") -> str:
                value = float(fn.get(key) or 0.0)
                if value <= 0.0:
                    return f'<span class="fp">{label}:未测</span>'
                bad = value < threshold if direction == "min" else value > threshold
                return f'<span class="fp {"fp-bad" if bad else "fp-ok"}">{label}:{value}{suffix}</span>'

            freq_value = float(fn.get("freq") or 0.0)
            freq_cls = "" if freq_value <= 0 else ("fp-bad" if freq_value > float(params["g5_fatigue_frequency_max"]) else "fp-ok")
            freq_label = "Freq:未测" if freq_value <= 0 else f"Freq:{freq_value}"
            roas_value = float(fn.get("roas") or 0.0)
            roas_cls = "" if roas_value <= 0 else ("fp-bad" if roas_value < float(params["ceo_roas_yellow_min"]) else "fp-ok")
            roas_label = "ROAS:未测" if roas_value <= 0 else f"ROAS:{roas_value}x"
            funnel_pills = f"""<div class="funnel-pills">
              {pill_metric('3s', 'hook_3s_pct', params['g5_hook_3s_min_pct'], 'min')}
              {pill_metric('CTR', 'link_ctr_pct', params['g5_link_ctr_min_pct'], 'min')}
              <span class="fp {freq_cls}">{freq_label}</span>
              {pill_metric('LPV', 'lpv_pct', params['g6_lpv_rate_min_pct'], 'min')}
              {pill_metric('ATC', 'atc_pct', params['g6_atc_rate_min_pct'], 'min')}
              {pill_metric('IC/ATC', 'ic_atc_pct', params['g6_ic_to_atc_min_pct'], 'min')}
              <span class="fp {roas_cls}">{roas_label}</span>
            </div>"""
        tickets_html_rows.append(
            f"""<tr class="avoid-break">
              <td>
                <strong>{_esc(t['ad_id'])}</strong>
                <div class="sub">{_esc((t.get('headline') or '')[:42])}</div>
                <div class="mono-tag">{_esc(t['sku_code'])} · {_esc(t['channel'])} · {_esc(t['campaign_role'])}</div>
              </td>
              <td>
                <span class="pill {p_cls}">{_esc(t['priority'])}</span>
                <div class="mono-tag" style="margin-top:4px;">{_esc(t['automation_level'])}</div>
                {locks}
              </td>
              <td>
                <strong>{_esc(fp['1_anomaly'])}</strong>
                {funnel_pills}
                <div class="sub" style="margin-top:4px;">{_esc(fp['2_evidence'])}</div>
              </td>
              <td class="sub">{_esc(fp['3_root_cause'])}</td>
              <td>
                <strong style="color:#0f172a;">{_esc(fp['4_smallest_action'])}</strong>
                <div class="review-note">复核与回滚：{_esc(fp['5_impact_and_review'])}</div>
              </td>
            </tr>"""
        )

    pain_bars_html = "".join(
        f"""<div class="bar-row">
          <div class="bar-top">
            <span><strong>{_esc(p['label'])}</strong> <span class="sub">({p['count']} 条素材 · 权重 {p['weight']})</span></span>
            <strong class="num">{p['pct']}%</strong>
          </div>
          <div class="bar-track"><div class="bar-fill" style="width:{min(100.0, p['pct'])}%"></div></div>
        </div>"""
        for p in pain_dist[:7]
    )

    brand_bench_html = "".join(
        f"""<tr>
          <td><strong>{_esc(b['brand'])}</strong></td>
          <td class="num">{b['ad_count']}</td>
          <td class="num" style="color:{'#047857' if b['lp_match_rate'] >= 80 else '#be123c'};font-weight:700;">{b['lp_match_rate']}%</td>
          <td class="mono-cell">{_esc(b['top_pain'])}</td>
          <td class="mono-cell">{_esc(b['top_hook'])}</td>
          <td class="mono-cell">{_esc(b['top_trust'])}</td>
        </tr>"""
        for b in brand_rows
    )

    whitespace_html = "".join(
        f"""<div class="ws-card avoid-break">
          <div class="slot-head">
            <strong>{_esc(w['pain_point_cluster'])} × {_esc(w['maternal_persona'])}</strong>
            <span class="pill pill-brand">机会分 {w['opportunity_score']} · Momcozy 占比 {w['momcozy_share_pct']}%</span>
          </div>
          <div class="sub">{_esc(w['strategic_angle'])}</div>
        </div>"""
        for w in whitespace[:4]
    )

    mismatches_html = "".join(
        f"""<tr class="avoid-break">
          <td><strong>{_esc(m['brand'])}</strong><div class="mono-tag">{_esc(m['ad_id'])} · {m['days_active']}d</div></td>
          <td><strong>{_esc(m['headline'])}</strong></td>
          <td class="sub">{_esc(m['lp_hero_text'][:120])}</td>
          <td>{'<span class="pill pill-red">' + _esc(m['message_match']) + '</span>' if m['message_match'] != 'MATCHES' else ''} {'<span class="pill pill-red">HIGH_FDA_RISK</span>' if m['claim_risk'] == 'high_fda_medical_risk' else ''}</td>
          <td><strong>{_esc(m['action_recommendation'])}</strong></td>
        </tr>"""
        for m in mismatches[:8]
    )

    try:
        trigger_hub = synthesize_cross_domain_trigger_hub(store)
    except Exception as exc:
        trigger_hub = {"status": "error", "error": f"{type(exc).__name__}: {exc}", "incidents": []}
    try:
        rollback_rows = store.list_action_logs("ROLLBACK_REQUIRED", 100)
    except Exception:
        rollback_rows = []
    try:
        causal_payload, causal_meta = CausalStore(store).load_causal_geo_analysis()
    except Exception:
        causal_payload, causal_meta = None, None
    geo = (causal_payload or {}).get("geo_did") or {}
    conflict_count = int(trigger_hub.get("strategic_conflict_count") or 0)
    incident_rows = trigger_hub.get("incidents") or []
    conflict_preview = "".join(
        f"<div class='slot-item'><div class='slot-head'><strong>{_esc(str(item.get('title') or 'STRATEGIC_CONFLICT'))}</strong><span class='pill pill-red'>{_esc(str(item.get('severity') or item.get('tier') or 'P1'))}</span></div><div class='sub'>{_esc(str(item.get('evidence') or item.get('description') or item.get('root_cause') or ''))}</div></div>"
        for item in incident_rows[:3]
    ) or "<div class='sub'>当前无未仲裁跨域战略冲突。</div>"
    rollback_preview = "".join(
        f"<tr><td class='mono-cell'>{_esc(row.get('log_id'))}</td><td>{_esc(row.get('ad_id'))}</td><td>{_esc(row.get('action_type'))}</td><td class='sub'>{_esc(row.get('rollback_reason') or row.get('action_detail') or '')}</td></tr>"
        for row in rollback_rows[:5]
    ) or "<tr><td colspan='4' class='sub'>当前无 ROLLBACK_REQUIRED 工单。</td></tr>"
    inflation = geo.get("attribution_inflation_pct")
    try:
        inflation_value = float(inflation) if inflation is not None else None
    except (TypeError, ValueError):
        inflation_value = None
    inflation_label = "未上传 geo-DiD 实验" if inflation_value is None else f"{inflation_value}%"
    causal_tone = "pill-blue" if inflation_value is None else ("pill-red" if inflation_value > 100 else "pill-green")
    arbitration_html = f"""
      <!-- SECTION 4: STRATEGIC CONFLICTS, ROLLBACK LEDGER & CAUSAL SNAPSHOT -->
      <div class="sec avoid-break" id="sec-arbitration">
        <div class="sec-hd">
          <h2>四、跨域战略冲突仲裁 · 21列待回滚账本 · 因果增量快照</h2>
          <span>Trigger Hub × Action-Log × geo-DiD ｜ 禁止平台归因泡沫直接驱动放量</span>
        </div>
        <div class="dual-grid">
          <div class="cal-panel">
            <div class="cal-title"><span>⚔️ 跨域战略冲突</span><span class="pill {'pill-red' if conflict_count else 'pill-green'}">{conflict_count} 条</span></div>
            {conflict_preview}
          </div>
          <div class="cal-panel">
            <div class="cal-title"><span>🧪 geo-DiD 真实增量</span><span class="pill {causal_tone}">泡沫率 {_esc(inflation_label)}</span></div>
            <div class="kpi-3">
              <div class="kpi-box"><div class="kpi-k">iROAS</div><div class="kpi-v num">{geo.get('iroas', 'N/A')}</div><div class="kpi-s">真实增量回报</div></div>
              <div class="kpi-box"><div class="kpi-k">平台 ROAS</div><div class="kpi-v num">{geo.get('weighted_platform_roas', 'N/A')}</div><div class="kpi-s">平台归因口径</div></div>
              <div class="kpi-box"><div class="kpi-k">实验文件</div><div class="kpi-v num" style="font-size:12px;overflow-wrap:anywhere;">{_esc((causal_meta or {}).get('source_filename') or '未上传')}</div><div class="kpi-s">{_esc((causal_meta or {}).get('uploaded_at') or '')}</div></div>
            </div>
          </div>
        </div>
        <div style="margin-top:12px;">
          <div style="font-weight:800;font-size:13px;margin-bottom:6px;">↩️ 待回滚账本（最近 5 条 / 共 {len(rollback_rows)} 条）</div>
          <table><thead><tr><th>Log ID</th><th>广告</th><th>动作</th><th>回滚原因 / 动作摘要</th></tr></thead><tbody>{rollback_preview}</tbody></table>
        </div>
      </div>
"""

    # Appendix: Active Parameters & Calibers (Modified items highlighted at top + full ordered registry)
    modified_keys = [item["key"] for item in cfg_payload["schema"] if item["is_modified"]]
    param_rows_html = "".join(
        f"""<tr class="{'row-highlight' if item['is_modified'] else ''}">
          <td>
            <strong>{_esc(item['label'])}</strong>
            <div class="mono-tag">{_esc(item['key'])} · {_esc(item['source'])}</div>
          </td>
          <td class="num">
            <strong>{item['value']} {_esc(item['unit'])}</strong>
            {'<div class="pill pill-amber" style="margin-top:3px;">偏离出厂 ' + str(item['default']) + '</div>' if item['is_modified'] else '<div class="sub">出厂默认</div>'}
          </td>
          <td class="sub">{_esc(item['caliber'])}</td>
          <td><code class="formula-code">{_esc(item['formula'])}</code></td>
        </tr>"""
        for item in cfg_payload["schema"]
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(report_title)} ({iso_week})</title>
  <style>
    :root {{
      --ink: #0f172a;
      --ink-dim: #475569;
      --ink-muted: #64748b;
      --paper: #ffffff;
      --surface: #f8fafc;
      --border: #e2e8f0;
      --navy: #0b1220;
      --brand: #e11d48;
      --brand-soft: #fff1f2;
      --blue: #0284c7;
      --blue-soft: #f0f9ff;
      --green: #047857;
      --green-soft: #ecfdf5;
      --amber: #b45309;
      --amber-soft: #fffbeb;
      --mono: "JetBrains Mono", "SFMono-Regular", ui-monospace, Consolas, monospace;
      --sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
    body {{
      background: #e2e8f0; color: var(--ink); font-family: var(--sans); line-height: 1.55; font-size: 13px;
      padding: 68px 20px 40px;
    }}
    .num {{ font-family: var(--mono); font-variant-numeric: tabular-nums; }}

    /* Floating Action Toolbar (Hidden in PDF Print) */
    .toolbar {{
      position: fixed; top: 0; left: 0; right: 0; z-index: 50;
      background: rgba(11, 18, 32, 0.94); backdrop-filter: blur(12px); color: #f8fafc;
      padding: 10px 24px; display: flex; justify-content: space-between; align-items: center; gap: 12px;
      border-bottom: 1px solid rgba(148,163,184,0.2);
    }}
    .toolbar-links {{ display: flex; gap: 14px; font-size: 12px; flex-wrap: wrap; }}
    .toolbar-links a {{ color: #cbd5e1; text-decoration: none; font-weight: 600; }}
    .toolbar-links a:hover {{ color: #38bdf8; }}
    .print-btn {{
      cursor: pointer; border: none; border-radius: 8px; padding: 8px 16px; font-size: 12.5px; font-weight: 700;
      background: linear-gradient(135deg, #f43f5e, #e11d48); color: #fff;
      box-shadow: 0 4px 14px rgba(225, 29, 72, 0.35);
    }}
    .print-btn:hover {{ opacity: 0.92; }}

    /* Main A4 Editorial Sheet */
    .sheet {{
      max-width: 1080px; margin: 0 auto; background: var(--paper); border-radius: 14px;
      box-shadow: 0 20px 55px rgba(15, 23, 42, 0.14); overflow: hidden;
    }}

    /* Cover Header */
    .cover {{
      background: linear-gradient(135deg, #0b1220 0%, #1e1b4b 58%, #4c0519 100%);
      color: #fff; padding: 28px 34px 24px;
    }}
    .cover-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }}
    .cover-badge {{
      display: inline-block; padding: 3px 10px; border-radius: 99px; font-size: 11px; font-weight: 700;
      background: rgba(244, 63, 94, 0.22); border: 1px solid rgba(251, 113, 133, 0.45); color: #fecdd3;
      margin-bottom: 8px; font-family: var(--mono);
    }}
    .cover h1 {{ font-size: 24px; font-weight: 800; letter-spacing: -0.3px; margin-bottom: 6px; }}
    .cover-meta {{
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 16px;
      padding-top: 14px; border-top: 1px solid rgba(255,255,255,0.14);
    }}
    .cm-box {{ background: rgba(255,255,255,0.07); border-radius: 8px; padding: 9px 12px; }}
    .cm-k {{ font-size: 10px; text-transform: uppercase; letter-spacing: 0.5px; color: #94a3b8; font-family: var(--mono); }}
    .cm-v {{ font-size: 13px; font-weight: 700; margin-top: 2px; color: #f8fafc; }}

    .content {{ padding: 26px 34px 36px; }}
    .sec {{ margin-bottom: 28px; }}
    .sec-hd {{
      display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 8px;
      border-bottom: 2px solid var(--navy); padding-bottom: 6px; margin-bottom: 14px;
    }}
    .sec-hd h2 {{ font-size: 16px; font-weight: 800; color: var(--navy); }}
    .sec-hd span {{ font-family: var(--mono); font-size: 11px; color: var(--ink-muted); }}

    /* Dual Caliber Cards */
    .dual-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 14px; }}
    .cal-panel {{ border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; background: var(--surface); }}
    .cal-panel.ceo {{ border-top: 4px solid var(--brand); }}
    .cal-panel.exec {{ border-top: 4px solid var(--blue); }}
    .cal-title {{ font-size: 12px; font-weight: 800; color: var(--navy); margin-bottom: 10px; display: flex; justify-content: space-between; }}
    .kpi-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }}
    .kpi-box {{ background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 9px 10px; }}
    .kpi-k {{ font-size: 10.5px; color: var(--ink-muted); }}
    .kpi-v {{ font-size: 19px; font-weight: 800; margin: 2px 0; }}
    .kpi-s {{ font-size: 10.5px; color: var(--ink-dim); }}

    /* Callouts & Pills */
    .callout {{ padding: 11px 14px; border-radius: 9px; font-size: 12.5px; margin-bottom: 12px; border: 1px solid var(--border); }}
    .callout-red {{ background: var(--brand-soft); border-color: #fecdd3; border-left: 4px solid var(--brand); color: #881337; }}
    .callout-green {{ background: var(--green-soft); border-color: #a7f3d0; border-left: 4px solid var(--green); color: #064e3b; }}
    .callout-blue {{ background: var(--blue-soft); border-color: #bae6fd; border-left: 4px solid var(--blue); color: #0c4a6e; }}

    .pill {{ display: inline-block; padding: 2px 8px; border-radius: 99px; font-family: var(--mono); font-size: 10.5px; font-weight: 700; }}
    .pill-red {{ background: #ffe4e6; color: #be123c; border: 1px solid #fecdd3; }}
    .pill-green {{ background: #d1fae5; color: #047857; border: 1px solid #a7f3d0; }}
    .pill-amber {{ background: #fef3c7; color: #b45309; border: 1px solid #fde68a; }}
    .pill-blue {{ background: #e0f2fe; color: #0369a1; border: 1px solid #bae6fd; }}
    .pill-brand {{ background: #fce7f3; color: #be185d; border: 1px solid #fbcfe8; }}

    /* Slot & Whitespace Cards */
    .slot-4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 12px; }}
    .slot-item, .ws-card {{
      border: 1px solid var(--border); border-left: 3px solid var(--brand); border-radius: 8px;
      padding: 10px 12px; background: #fff; margin-bottom: 8px;
    }}
    .slot-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 3px; font-size: 12.5px; }}
    .mono-line {{ font-family: var(--mono); font-size: 10.5px; color: var(--ink-muted); margin-top: 4px; }}
    .mono-tag {{ font-family: var(--mono); font-size: 10.5px; color: var(--ink-muted); }}
    .sub {{ font-size: 11.5px; color: var(--ink-dim); }}
    .lock-note {{ font-size: 10.5px; color: var(--amber); margin-top: 3px; font-weight: 600; }}
    .ok-note {{ font-size: 10.5px; color: var(--green); margin-top: 3px; font-weight: 600; }}
    .review-note {{ font-size: 10.5px; color: var(--blue); margin-top: 4px; }}

    /* Funnel Pills */
    .funnel-pills {{ display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; font-family: var(--mono); font-size: 10px; }}
    .fp {{ padding: 1px 5px; border-radius: 4px; border: 1px solid var(--border); background: var(--surface); }}
    .fp-bad {{ background: #ffe4e6; border-color: #fda4af; color: #be123c; font-weight: 700; }}
    .fp-ok {{ background: #ecfdf5; border-color: #a7f3d0; color: #047857; }}

    /* Category Bars */
    .bar-row {{ margin-bottom: 9px; }}
    .bar-top {{ display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 3px; }}
    .bar-track {{ height: 8px; border-radius: 99px; background: #e2e8f0; overflow: hidden; }}
    .bar-fill {{ height: 100%; border-radius: 99px; background: linear-gradient(90deg, #e11d48, #f59e0b); }}

    /* Tables */
    table {{ width: 100%; border-collapse: collapse; font-size: 11.8px; margin-top: 6px; }}
    th {{
      text-align: left; padding: 8px 9px; background: #f1f5f9; color: #334155; font-family: var(--mono);
      font-size: 10.5px; border-bottom: 1.5px solid #cbd5e1;
    }}
    td {{ padding: 9px; border-bottom: 1px solid var(--border); vertical-align: top; }}
    .mono-cell {{ font-family: var(--mono); font-size: 11px; }}
    .row-highlight td {{ background: #fffbeb; }}
    .formula-code {{
      display: block; font-family: var(--mono); font-size: 10.5px; color: #0369a1;
      background: #f0f9ff; border: 1px solid #bae6fd; border-radius: 5px; padding: 4px 7px; word-break: break-word;
    }}

    .avoid-break {{ break-inside: avoid; page-break-inside: avoid; }}
    .page-break {{ page-break-before: always; break-before: page; }}
    .footer {{
      border-top: 1px solid var(--border); padding: 14px 34px; background: var(--surface);
      display: flex; justify-content: space-between; font-size: 11px; color: var(--ink-muted); font-family: var(--mono);
    }}

    @page {{ size: A4; margin: 12mm 10mm; }}
    @media print {{
      body {{ background: #fff; padding: 0; font-size: 11.5px; }}
      .no-print {{ display: none !important; }}
      .sheet {{ box-shadow: none; border-radius: 0; max-width: 100%; }}
      .cover {{ padding: 18px 22px; }}
      .content {{ padding: 16px 20px; }}
      .cover-meta {{ grid-template-columns: repeat(4, 1fr); }}
      .dual-grid {{ grid-template-columns: 1fr 1fr; }}
      a {{ color: inherit; text-decoration: none; }}
    }}
  </style>
</head>
<body>
  <div class="toolbar no-print">
    <div style="font-weight:800;font-size:13px;">📄 Momcozy AD-Growth v6.0.0 高管战报快照 ({iso_week})</div>
    <div class="toolbar-links">
      <a href="#sec-kpi">1. 双口径KPI</a>
      <a href="#sec-sku">2. 货盘与80/20排期</a>
      <a href="#sec-tickets">3. G0-G8五段式工单</a>
      <a href="#sec-arbitration">4. 战略冲突与因果快照</a>
      <a href="#sec-category">5. 全品类痛点与空白</a>
      <a href="#sec-appendix">6. 生效口径与公式附录</a>
    </div>
    <button class="print-btn" onclick="window.print()">🖨️ 打印 / 另存为高管 PDF</button>
  </div>

  <div class="sheet">
    <!-- COVER -->
    <div class="cover">
      <div class="cover-top">
        <div>
          <span class="cover-badge">MOMCOZY AD-GROWTH v6.0.0 · EXECUTIVE WEEKLY SNAPSHOT · {iso_week}</span>
          <h1>{_esc(report_title)}</h1>
          <div style="font-size:12.5px;color:#cbd5e1;max-width:740px;">{_esc(preset_desc)}</div>
        </div>
        <div style="text-align:right;font-family:var(--mono);font-size:11.5px;color:#cbd5e1;">
          <div>生成时间：{_esc(generated_at)}</div>
          <div>P0 紧急告警：<strong>{len(p0_tickets)} 条</strong></div>
          <div>对标矩阵：Momcozy vs Eufy · Elvie · Medela · Spectra</div>
        </div>
      </div>

      <div class="cover-meta">
        <div class="cm-box">
          <div class="cm-k">当前生效经营预设</div>
          <div class="cm-v">{_esc(preset_badge)} {_esc(active_preset_name)}</div>
        </div>
        <div class="cm-box">
          <div class="cm-k">L0 追踪与归因健康闸 (G0-G2)</div>
          <div class="cm-v" style="color:{'#fda4af' if l0['p0_halt'] else '#6ee7b7'}">{_esc(l0['status'])} (EQ {l0['metrics']['purchase_eq']})</div>
        </div>
        <div class="cm-box">
          <div class="cm-k">账户诊断数据源</div>
          <div class="cm-v">{_esc(ds_label)}</div>
        </div>
        <div class="cm-box">
          <div class="cm-k">右脑全品类情报覆盖</div>
          <div class="cm-v">{telemetry.get('unique_analyzed_ads', len(all_ads))} 条素材 · {telemetry.get('typed_judgements', len(all_ads)*16)} 次判定</div>
        </div>
      </div>
    </div>

    <div class="content">
      <!-- SECTION 1: DUAL-CALIBER KPI SCORECARD -->
      <div class="sec avoid-break" id="sec-kpi">
        <div class="sec-hd">
          <h2>一、C1–C23 双口径经营总览（ROAS 先加总后相除铁律）</h2>
          <span>焦点产线：{_esc(focus_sku)} ｜ 焦点渠道：{_esc(focus_channel)} ｜ 账户总日预算：${daily_budget_usd:.0f}</span>
        </div>

        <div class="dual-grid">
          <div class="cal-panel ceo">
            <div class="cal-title">
              <span>🏛️ CEO 驾驶舱全口径 (RMB · 含 GTM 费 · Amazon 外溢)</span>
              <span class="pill {'pill-green' if acc['ceo_halo_mer'] >= params['ceo_roas_green_min'] else 'pill-red'}">{_esc(acc['ceo_roas_band'])}</span>
            </div>
            <div class="kpi-3">
              <div class="kpi-box">
                <div class="kpi-k">全域 Halo MER</div>
                <div class="kpi-v num" style="color:var(--green);">{acc['ceo_halo_mer']}x</div>
                <div class="kpi-s">绿灯基准 &ge; {params['ceo_roas_green_min']}x</div>
              </div>
              <div class="kpi-box">
                <div class="kpi-k">全口径新客 CAC</div>
                <div class="kpi-v num" style="color:{'var(--green)' if acc['ceo_full_cac_rmb'] <= params['ceo_cac_ceiling_rmb'] else 'var(--amber)'};">¥{acc['ceo_full_cac_rmb']}</div>
                <div class="kpi-s">天花板 &le; ¥{params['ceo_cac_ceiling_rmb']:.0f}</div>
              </div>
              <div class="kpi-box">
                <div class="kpi-k">LTV / CAC 倍数</div>
                <div class="kpi-v num" style="color:var(--blue);">{econ['caliber_ceo_rmb']['ltv_to_cac_ratio']}x</div>
                <div class="kpi-s">基准 &ge; {params['ceo_ltv_cac_min_ratio']}x (FX {params['usd_to_rmb_fx']})</div>
              </div>
            </div>
          </div>

          <div class="cal-panel exec">
            <div class="cal-title">
              <span>🎯 投手执行口径 (USD · 纯媒体费 · TCPL 锚点)</span>
              <span class="pill pill-blue">总单量 {acc['total_conversions']} 单</span>
            </div>
            <div class="kpi-3">
              <div class="kpi-box">
                <div class="kpi-k">汇总直接 ROAS</div>
                <div class="kpi-v num" style="color:var(--blue);">{acc['exec_aggregate_roas']}x</div>
                <div class="kpi-s">花 ${acc['total_spend_usd']} / 销 ${acc['total_revenue_usd']}</div>
              </div>
              <div class="kpi-box">
                <div class="kpi-k">{_esc(focus_sku)} 锚点 TCPL</div>
                <div class="kpi-v num" style="color:var(--green);">${econ['caliber_exec_usd']['tcpl_anchor_usd']:.2f}</div>
                <div class="kpi-s">保本 CPA ${econ['caliber_exec_usd']['breakeven_cpa_usd']:.2f}</div>
              </div>
              <div class="kpi-box">
                <div class="kpi-k">当前渠道净毛利</div>
                <div class="kpi-v num" style="color:{'var(--brand)' if econ['margin_locked'] else 'var(--green)'};">{econ['caliber_exec_usd']['effective_margin_pct']}%</div>
                <div class="kpi-s">目标 ROAS &ge; {econ['caliber_exec_usd']['target_roas']}x</div>
              </div>
            </div>
          </div>
        </div>

        <div class="callout {'callout-green' if econ['gate_passed'] else 'callout-red'}">
          <strong>{'✅ 货盘双闸放行' if econ['gate_passed'] else '🚨 货盘风控硬拦截'}（{_esc(econ['sku']['sku_code'])} · {_esc(econ['channel_label'])}）：</strong>
          {_esc(' | '.join(econ['block_reasons']) + ' 👉 ' if econ['block_reasons'] else '')}{_esc(econ['prescribed_pivot'])}
        </div>
      </div>

      <!-- SECTION 2: 6-SKU GATE MATRIX & 80/20 SLOT SCHEDULE -->
      <div class="sec avoid-break" id="sec-sku">
        <div class="sec-hd">
          <h2>二、Momcozy 6 大母婴 SKU 货盘风控矩阵 &amp; 本周 TCPL 赛马槽位排期</h2>
          <span>安全库存红线 &ge; {params['min_inventory_safe_pct']}% ｜ TikTok 净毛利红线 &ge; {params['tiktok_min_margin_pct']}%</span>
        </div>

        <div class="slot-4">
          <div class="kpi-box"><div class="kpi-k">Scaling / Testing 预算切分</div><div class="kpi-v num" style="font-size:15px;">${bs['scaling_80_daily_usd']} / ${bs['testing_20_daily_usd']}</div><div class="kpi-s">比例 {bs['scaling_ratio_pct']}% / {bs['testing_ratio_pct']}%</div></div>
          <div class="kpi-box"><div class="kpi-k">Testing 最大槽位 / 空余</div><div class="kpi-v num" style="font-size:15px;">{sm['max_testing_slots']} 槽 / 余 {sm['open_slots_available']}</div><div class="kpi-s">窗口 {sm['window_days']} 天 · 活跃 {sm['active_testing_ads']} 条</div></div>
          <div class="kpi-box"><div class="kpi-k">Day 7 Fair Share 淘汰线</div><div class="kpi-v num" style="font-size:15px;">${sm['day7_fair_share_min_spend_usd']}</div><div class="kpi-s">低于此消耗直接腾槽</div></div>
          <div class="kpi-box"><div class="kpi-k">5 天 +{bs['safe_5d_scale_step_pct']}% 安全放量上限</div><div class="kpi-v num" style="font-size:15px;color:var(--green);">${bs['safe_5d_scaling_plus20_usd']}</div><div class="kpi-s">严禁 &ge; +30% (${bs['forbidden_reset_plus30_usd']})</div></div>
        </div>

        <table>
          <thead>
            <tr>
              <th>SKU 与产线名称</th>
              <th>客单 AOV</th>
              <th>独立站 / TikTok 净毛利</th>
              <th>当前库存率</th>
              <th>{_esc(focus_channel)} TCPL</th>
              <th>180天 LTV (倍数)</th>
              <th>风控闸门状态</th>
            </tr>
          </thead>
          <tbody>{sku_matrix_rows_html}</tbody>
        </table>

        <div style="margin-top:12px;">{slot_queue_html}</div>
      </div>

      <!-- SECTION 3: G0-G8 EIGHT-GATE FIVE-PART ACTION TICKETS -->
      <div class="sec" id="sec-tickets">
        <div class="sec-hd">
          <h2>三、G0–G8 八道安全闸与五段式标准作战工单 ({len(sorted_tickets)} 条)</h2>
          <span>严守 one-variable 单变量铁律 · 4h/24h/72h 回滚门禁 (CPA +20% 或 ROAS -20%)</span>
        </div>
        <table>
          <thead>
            <tr>
              <th style="width:16%;">广告 / 产线 / 池子</th>
              <th style="width:16%;">安全闸与权限等级</th>
              <th style="width:27%;">① 异常症状 &amp; ② G5-G6 漏斗证据</th>
              <th style="width:18%;">③ G0-G8 漏斗根因</th>
              <th style="width:23%;">④ 单变量动作 &amp; ⑤ 回滚线</th>
            </tr>
          </thead>
          <tbody>{''.join(tickets_html_rows)}</tbody>
        </table>
      </div>

      {arbitration_html}

      <!-- SECTION 5: WHOLE-CATEGORY PAIN POINTS, 5-BRAND BENCHMARK & LP LEAKS -->
      <div class="sec page-break" id="sec-category">
        <div class="sec-hd">
          <h2>五、全品类母婴痛点分布（常青赢家加权）· 五大品牌对标 &amp; 落地页红榜</h2>
          <span>Signal_Weight = ln(days_active + 1) × sqrt(variant_count) ｜ 常青赢家门槛 &ge; {params['evergreen_winner_min_days']} 天</span>
        </div>

        <div class="dual-grid">
          <div class="cal-panel avoid-break">
            <div class="cal-title"><span>📊 全品类痛点簇权重占比</span><span class="mono-tag">Top 7 Clusters</span></div>
            {pain_bars_html}
          </div>
          <div class="cal-panel avoid-break">
            <div class="cal-title"><span>🎯 空白心智反击机会 Top 4</span><span class="mono-tag">CompWeight × (1 - MomcozyShare)</span></div>
            {whitespace_html}
          </div>
        </div>

        <div class="avoid-break" style="margin-top:14px;">
          <div style="font-weight:800;font-size:13px;margin-bottom:6px;">🧬 五大母婴核心品牌策略指纹对标</div>
          <table>
            <thead>
              <tr>
                <th>品牌</th>
                <th>样本量</th>
                <th>落地页首屏闭环率</th>
                <th>第一主攻痛点簇</th>
                <th>第一前3秒钩子</th>
                <th>核心医疗/医保杠杆</th>
              </tr>
            </thead>
            <tbody>{brand_bench_html}</tbody>
          </table>
        </div>

        <div class="avoid-break" style="margin-top:16px;">
          <div style="font-weight:800;font-size:13px;margin-bottom:6px;">🚨 落地页首屏断层与 FDA 医疗宣称红榜</div>
          <table>
            <thead>
              <tr>
                <th>品牌 / 编号</th>
                <th>广告标题承诺</th>
                <th>落地页首屏实际提取</th>
                <th>强类型判定</th>
                <th>止损与攻防指令</th>
              </tr>
            </thead>
            <tbody>{mismatches_html}</tbody>
          </table>
        </div>
      </div>

      <!-- SECTION 6: ACTIVE PARAMETERS, CALIBERS & FORMULAS APPENDIX -->
      {__import__('ad_growth.v6_cockpit_bridge', fromlist=['render_v6_executive_report_section_html']).render_v6_executive_report_section_html(store)}
      <div class="sec page-break" id="sec-appendix">
        <div class="sec-hd">
          <h2>六、附录：当前生效参数、业务口径与计算公式备忘表</h2>
          <span>当前预设：{_esc(active_preset_name)} ｜ 偏离出厂默认参数：{len(modified_keys)} 项（已黄底高亮）</span>
        </div>
        <div class="callout callout-blue">
          <strong>口径对齐说明：</strong>本战报中所有判断阈值与资金测算均直接引用自下方生效配置表（单一数据源 DuckDB）。如需在黑五/Prime Day 或 TikTok 整改期间调整红线，请在 Web「全局参数与口径配置中心」或 Cursor/Claude MCP 中调用 <code>apply_config_preset</code> / <code>update_runtime_config</code>。
        </div>
        <table>
          <thead>
            <tr>
              <th style="width:24%;">参数名称 / Key / 出处</th>
              <th style="width:14%;">当前生效值</th>
              <th style="width:34%;">业务口径说明</th>
              <th style="width:28%;">核心计算公式</th>
            </tr>
          </thead>
          <tbody>{param_rows_html}</tbody>
        </table>
      </div>
    </div>

    <div class="footer">
      <span>Generated by Momcozy AD-Growth v6.0.0 (Right-Brain Intel × Left-Brain AD-Agent Rules)</span>
      <span>Preset: {_esc(active_preset_id)} · {generated_at} · Confidential Internal Growth Report</span>
    </div>
  </div>
</body>
</html>
"""

    return {
        "iso_week": iso_week,
        "generated_at": generated_at,
        "suggested_filename": f"Momcozy_Weekly_WarRoom_{now.strftime('%Y%m%d_%H%M%S')}.html",
        "active_preset_id": active_preset_id,
        "active_preset_name": active_preset_name,
        "modified_param_count": len(modified_keys),
        "p0_tickets_count": len(p0_tickets),
        "total_tickets_count": len(sorted_tickets),
        "account_summary": acc,
        "html": html_doc,
    }


def export_weekly_snapshot_to_file(
    store: AdGrowthStore,
    output_path: str = "",
    daily_budget_usd: float = 1500.0,
    focus_sku: str = "M5",
    focus_channel: str = "tiktok_shop",
    simulate_p0_halt: bool = False,
    report_title: str = "Momcozy 母婴跨境广告增长与投放风控周报",
) -> dict[str, Any]:
    bundle = build_weekly_executive_snapshot(
        store=store,
        daily_budget_usd=daily_budget_usd,
        focus_sku=focus_sku,
        focus_channel=focus_channel,
        simulate_p0_halt=simulate_p0_halt,
        report_title=report_title,
    )
    if output_path:
        dest = Path(output_path).expanduser().resolve()
    else:
        dest = (Path("data") / "reports" / bundle["suggested_filename"]).resolve()
    if dest.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("Executive snapshot output_path must end with .html or .htm")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(bundle["html"], encoding="utf-8")

    return {
        "status": "exported",
        "file_path": str(dest),
        "file_size_kb": round(dest.stat().st_size / 1024.0, 1),
        "iso_week": bundle["iso_week"],
        "generated_at": bundle["generated_at"],
        "active_preset_id": bundle["active_preset_id"],
        "active_preset_name": bundle["active_preset_name"],
        "modified_param_count": bundle["modified_param_count"],
        "p0_tickets_count": bundle["p0_tickets_count"],
        "total_tickets_count": bundle["total_tickets_count"],
        "account_summary": bundle["account_summary"],
        "pdf_tip": "在 Chrome 中打开该 HTML 文件，点击右上角「🖨️ 打印 / 另存为高管 PDF」即可无损导出 A4 汇报 PDF。",
    }
