// v4.4 Causal OS: geo-DiD incrementality, audience defense and cross-domain Trigger Hub.
function causalSourceLabel(mode, filename) {
  if (mode === "uploaded_csv") return `实测上传 · ${filename || "CSV"}`;
  if (mode === "mcp_csv_path") return `MCP CSV · ${filename || "CSV"}`;
  return "内置样本基线（非生产实测）";
}
function causalMetric(label, value, foot = "") {
  return `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(label)}</div><div class="kpi-big num" style="font-size:28px;">${escapeHtml(value)}</div><div class="kpi-foot">${escapeHtml(foot)}</div></div>`;
}
function causalPct(v, suffix = "%") {
  return v === null || v === undefined ? "未测" : `${v}${suffix}`;
}
function switchSub01(tab, btn) {
  document.querySelectorAll("#sub-01-seg .seg-item").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  ["overview", "trigger", "causal"].forEach(name => {
    const el = document.getElementById(`sub-01-${name}`);
    if (el) el.style.display = name === tab ? "block" : "none";
  });
  if (tab === "trigger") refreshTriggerHub();
  if (tab === "causal") refreshCausalSummary();
}

async function refreshTriggerHub() {
  const box = document.getElementById("trigger-kpis");
  if (!box) return;
  const r = await readJsonOrToast(await fetch("/api/v4/trigger-hub"), "读取跨域 Trigger Hub");
  if (!r) return;
  if (typeof window.renderV6CockpitStrip === "function" && r.v6_cockpit) window.renderV6CockpitStrip(r.v6_cockpit);
  const counts = r.tier_counts || {};
  const strip = document.getElementById("trigger-flow-strip");
  if (strip) strip.textContent = `原始异常信号 ${r.raw_signal_count || 0} 条 → 同根因折叠后 ${r.deduplicated_count || 0} 条 · 战略冲突 ${r.strategic_conflict_count || 0} 项`;
  box.innerHTML = [
    causalMetric("原始信号", `${r.raw_signal_count || 0} 条`, `扫描 ${r.engine_count || 9} 个子引擎`),
    causalMetric("折叠后事故", `${r.deduplicated_count || 0} 条`, `折叠症状 ${r.folded_symptom_count || 0} 条`),
    causalMetric("战略冲突", `${r.strategic_conflict_count || 0} 项`, "因果/库存/合规自动仲裁"),
    causalMetric("高优拦截", `${(counts.TIER1_COMPLIANCE || 0) + (counts.TIER2_SAFETY_TRACKING_DEFENSE || 0)} 条`, "Tier1/2 永远优先于增长"),
  ].join("");
  const conflicts = r.conflicts || [];
  document.getElementById("trigger-conflicts").innerHTML = conflicts.length ? conflicts.map(c => `
    <div class="conflict-card ${c.conflict_type === "RESTOCK_SCALE_VS_CLEARANCE_LOW_MARGIN" ? "conflict-warn" : ""}">
      <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;"><strong>${escapeHtml(humanizeCode(c.conflict_type))}</strong><span class="pill err">${escapeHtml(humanizeCode(c.winning_rule))}</span></div>
      <div class="conflict-grid">
        <div><span class="kpi-label">增长主张</span><p>${escapeHtml(c.side_a_growth_claim || "未标注")}</p></div>
        <div><span class="kpi-label">约束证据</span><p>${escapeHtml(c.side_b_constraint_claim || "未标注")}</p></div>
      </div>
      <div class="decision-body">${escapeHtml(humanizeText(c.arbitration_decision))}</div>
      <div><button type="button" class="btn-pill outline-blue sm trigger-jump-btn" onclick="jumpFromTriggerHub('', '', '${jsStr(c.conflict_type || "")}')">直达处置 →</button></div>
    </div>`).join("") : `<div class="decision-card ok" style="margin-bottom:12px;"><div class="decision-body">当前未检测到跨域战略冲突。</div></div>`;
  const tierShort = {
    TIER1_COMPLIANCE: "T1 合规",
    TIER2_SAFETY_TRACKING_DEFENSE: "T2 安全/追踪/反欺诈",
    TIER3_INVENTORY_MARGIN: "T3 库存毛利",
    TIER4_GROWTH_CAUSAL_OPT: "T4 增长/因果优化",
  };
  const cls = sev => sev === "P0" ? "err" : (sev === "P1" ? "warn" : "blue");
  document.getElementById("trigger-incidents").innerHTML = (r.incidents || []).map(x => `
    <div class="trigger-incident">
      <div class="trigger-incident-main">
        <div style="display:flex;gap:7px;align-items:center;flex-wrap:wrap;"><span class="pill ${cls(x.severity)}">${escapeHtml(x.severity)}</span><span class="pill blue">${escapeHtml(tierShort[x.tier] || humanizeCode(x.tier))}</span><span class="mono incident-root">${escapeHtml(humanizeText(x.root_cause, true))}</span></div>
        <div class="incident-title">${escapeHtml(x.title)}</div>
        <div class="incident-evidence">${(x.evidence_items || []).slice(0, 2).map(e => escapeHtml(humanizeText(e))).join("<br/>")}</div>
        <div style="margin-top:8px;"><button type="button" class="btn-pill outline-blue sm trigger-jump-btn" onclick="jumpFromTriggerHub('${jsStr((x.source_engines || [])[0] || "")}', '${jsStr(x.root_cause || "")}', '', '${jsStr(x.details?.route ? `${x.details.route.view}:${x.details.route.switch_fn}:${x.details.route.tab}:${x.details.route.panel_id}` : "")}')">${escapeHtml(x.details?.route?.button_label || "直达处置")} →</button></div>
      </div>
      <div class="incident-side"><span class="mono">${x.folded_symptom_count}x</span><span>折叠</span></div>
    </div>`).join("") || `<div class="decision-card ok"><div class="decision-body">暂无跨域异常。</div></div>`;
}

async function refreshCausalSummary() {
  if (!document.getElementById("causal-kpis")) return;
  const r = await readJsonOrToast(await fetch("/api/v4/causal/summary"), "读取因果增量实验");
  if (!r) return;
  const geo = r.geo_did || {};
  const hill = r.hill_allocation || {};
  document.getElementById("causal-source-pill").textContent = causalSourceLabel(r.data_source_mode, r.source_filename);
  document.getElementById("causal-kpis").innerHTML = [
    causalMetric("真实增量 iROAS", causalPct(geo.iroas, "x"), `有效配对 ${geo.valid_pair_count || 0} 组`),
    causalMetric("平台自报 ROAS", causalPct(geo.weighted_platform_roas, "x"), `归因泡沫 ${causalPct(geo.attribution_inflation_pct)}`),
    causalMetric("置信度", geo.confidence_label || "未测", geo.honest_low_sample ? humanizeCode("INSUFFICIENT_GEO_PAIRS") : "单侧增量显著性"),
    causalMetric("Hill 预期增益", hill.expected_net_revenue_gain != null ? `$${Number(hill.expected_net_revenue_gain).toLocaleString()}` : "未测", "仅常规预算 · 12%机动金不动"),
  ].join("");
  const verdictCls = geo.scale_verdict === "APPROVED_CONTROLLED_SCALE" ? "ok" : (geo.scale_verdict === "FREEZE_ATTRIBUTION_BUBBLE" ? "err" : "warn");
  const reasons = (geo.scale_verdict_reasons || []).join(" · ") || "证据通过";
  document.getElementById("causal-scale-box").innerHTML = `<div class="decision-card ${verdictCls}" style="margin-bottom:16px;">
    <div class="decision-tag">${escapeHtml(humanizeCode(geo.scale_verdict || "HOLD_INSUFFICIENT_EVIDENCE"))}</div>
    <div class="decision-title">${geo.scale_verdict === "APPROVED_CONTROLLED_SCALE" ? "允许人工受控放量" : "禁止自动放量"}</div>
    <div class="decision-body">${escapeHtml(reasons)}。排除污染 ${((geo.excluded_contaminated_pairs || []).length)} 组，非平行趋势 ${((geo.excluded_non_parallel_pairs || []).length)} 组；自动写入已禁用。</div>
  </div>`;
  document.getElementById("causal-pair-tbody").innerHTML = (geo.pair_details || []).map(x => `<tr>
    <td><strong>${escapeHtml(x.pair_id)}</strong><br/><span class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(x.treat_geo)} vs ${escapeHtml(x.control_geo)} · 趋势差 ${x.parallel_trend_gap_pp}pp</span></td>
    <td>${escapeHtml(x.channel)}</td>
    <td class="mono">$${Number(x.incremental_rev || 0).toLocaleString()} / $${Number(x.incremental_ad_spend || 0).toLocaleString()}</td>
    <td class="mono">${x.pair_iroas == null ? "剔除" : `${x.pair_iroas}x`}</td>
    <td>${x.exclusion_reason ? `<span class="pill err">${escapeHtml(humanizeCode(x.exclusion_reason))}</span>` : '<span class="pill ok">VALID</span>'}</td>
  </tr>`).join("");
  document.getElementById("hill-tbody").innerHTML = (hill.channels || []).map(x => `<tr>
    <td><strong>${escapeHtml(x.channel)}</strong></td>
    <td class="mono">$${x.budget_before} → $${x.budget_after}<br/><span style="color:var(--ink-muted);">${x.budget_change_pct}%</span></td>
    <td class="mono">${x.marginal_roas_before} → ${x.marginal_roas_after}</td>
    <td><span class="pill ${Math.abs(x.budget_change_pct) <= 20 ? "ok" : "err"}">±20%</span></td>
  </tr>`).join("");
}
async function uploadGeoCsv() {
  const f = document.getElementById("geo-file").files[0];
  if (!f) { showToast("请先选择 geo-DiD CSV"); return; }
  const fd = new FormData(); fd.append("file", f);
  const data = await readJsonOrToast(await fetch("/api/v4/causal/upload-geo-csv", { method: "POST", body: fd }), "上传 geo-DiD CSV");
  if (!data) return;
  showToast(`已接入 ${data.geo_did?.valid_pair_count || 0} 组有效 geo pair`);
  refreshCausalSummary(); refreshTriggerHub();
}
async function resetCausal() {
  if (!(await readJsonOrToast(await fetch("/api/v4/causal/reset", { method: "POST" }), "恢复 geo-DiD 样本"))) return;
  showToast("已恢复因果样本基线");
  refreshCausalSummary(); refreshTriggerHub();
}

async function refreshDefenseSummary() {
  if (!document.getElementById("defense-kpis")) return;
  const r = await readJsonOrToast(await fetch("/api/v4/defense/summary"), "读取 T4/反欺诈雷达");
  if (!r) return;
  const audience = r.audience || {};
  const fraud = r.fraud || {};
  document.getElementById("defense-source-pill").textContent = causalSourceLabel(r.data_source_mode, r.source_filename);
  document.getElementById("defense-kpis").innerHTML = [
    causalMetric("排除包全局阻断", `${audience.p0_global_exclusion_block_count || 0} 个`, audience.global_exclusion_block ? "P0 已锁死" : "未发现过期排除包"),
    causalMetric("正向包冻结", `${audience.positive_pack_frozen_count || 0} 个`, "≥4天未刷新禁止扩量"),
    causalMetric("点击欺诈 P0", `${fraud.p0_click_fraud_count || 0} 个`, "三特征任意命中≥2项"),
    causalMetric("未授权跟卖", `${fraud.listing_hijack_count || 0} 个`, ">0 即 P0 法务/品牌保护"),
  ].join("");
  const freshCls = s => s === "FRESH_0D" ? "ok" : (s === "STALE_WARN_1_3D" ? "warn" : "err");
  document.getElementById("audience-tbody").innerHTML = (audience.packs || []).map(x => `<tr>
    <td><strong>${escapeHtml(x.pack_name)}</strong><br/><span class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(x.pack_id)} · ${x.days_since_update}天未刷</span></td>
    <td><span class="pill ${x.is_exclusion_pack ? "blue" : ""}">${escapeHtml(humanizeCode(x.pack_type))}</span><br/><span class="mono" style="font-size:12px;">P${x.exclusion_priority}</span></td>
    <td class="mono">${Number(x.effective_size || 0).toLocaleString()}</td>
    <td class="mono">${x.rfm_operational_score} / $${Number(x.ltv_strategic_value || 0).toLocaleString()}</td>
    <td><span class="pill ${freshCls(x.freshness_status)}">${escapeHtml(humanizeCode(x.freshness_status))}</span><br/><span style="font-size:12px;color:var(--ink-muted);">${escapeHtml(humanizeText(x.action_required))}</span></td>
  </tr>`).join("");
  document.getElementById("fraud-tbody").innerHTML = (fraud.campaigns || []).map(x => `<tr>
    <td><strong>${escapeHtml(x.campaign_id)}</strong><br/><span class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(x.channel)} · ${escapeHtml(x.sku_code)}</span></td>
    <td class="mono">CVR z ${x.cvr_zscore} · Clicks z ${x.clicks_zscore}<br/>12点前 ${x.spend_before_12h_pct}% · 9-11点 ${x.clicks_09_11_pct}%</td>
    <td>${(x.signals || []).map(sig => `<span class="pill warn">${escapeHtml(humanizeCode(sig))}</span>`).join(" ") || '<span class="pill ok">无</span>'}</td>
    <td><span class="pill ${x.verdict === "P0_CLICK_FRAUD_SUSPECTED" ? "err" : (x.verdict === "CLEAN_TRAFFIC" ? "ok" : "warn")}">${escapeHtml(humanizeCode(x.verdict))}</span></td>
    <td>${x.listing_hijack_alert ? `<span class="pill err">${x.unauthorized_3p_sellers} 个 · P0</span>` : '<span class="pill ok">无</span>'}</td>
  </tr>`).join("");
}
async function uploadAudienceCsv() {
  const f = document.getElementById("audience-file").files[0];
  if (!f) { showToast("请先选择 T4 人群包 CSV"); return; }
  const fd = new FormData(); fd.append("file", f);
  const data = await readJsonOrToast(await fetch("/api/v4/defense/upload-audience-csv", { method: "POST", body: fd }), "上传 T4 人群包");
  if (!data) return;
  showToast(`已接入 ${data.audience?.pack_count || 0} 个人群包`);
  refreshDefenseSummary(); refreshTriggerHub();
}
async function uploadFraudCsv() {
  const f = document.getElementById("fraud-file").files[0];
  if (!f) { showToast("请先选择点击欺诈 CSV"); return; }
  const fd = new FormData(); fd.append("file", f);
  const data = await readJsonOrToast(await fetch("/api/v4/defense/upload-fraud-csv", { method: "POST", body: fd }), "上传点击欺诈 CSV");
  if (!data) return;
  showToast(`已接入 ${data.fraud?.campaign_count || 0} 条欺诈雷达记录`);
  refreshDefenseSummary(); refreshTriggerHub();
}
async function resetDefense() {
  if (!(await readJsonOrToast(await fetch("/api/v4/defense/reset", { method: "POST" }), "恢复 T4/反欺诈样本"))) return;
  showToast("已恢复 T4/反欺诈样本基线");
  refreshDefenseSummary(); refreshTriggerHub();
}

function applyCausalGuestGuards() {
  if (currentUserRole !== "guest") return;
  ["causal-write-controls", "defense-write-controls"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = "none";
  });
}
setTimeout(() => {
  applyCausalGuestGuards();
  refreshCausalSummary();
  refreshDefenseSummary();
  refreshTriggerHub();
}, 850);

function triggerJumpTarget(engine, rootCause, conflictType, routeSpec = "") {
  if (routeSpec && routeSpec.includes(":")) {
    const [view, switchFn, tab, panelId] = routeSpec.split(":");
    if (view && switchFn && tab) return { view, switchFn, tab, panelId: panelId || `sub-03-${tab}` };
  }
  const eng = String(engine || ""), rc = String(rootCause || ""), ct = String(conflictType || "");
  if (ct) {
    if (/INVENTORY|MARGIN/i.test(ct)) return { view: "planner", switchFn: "switchSub04", tab: "skuhealth", panelId: "sub-04-skuhealth" };
    return { view: "brief", switchFn: "switchSub01", tab: "causal", panelId: "sub-01-causal" };
  }
  if (/竞对真新片|velocity/i.test(rc) || /velocity/i.test(eng)) return { view: "category", switchFn: "switchSub03", tab: "velocity", panelId: "sub-03-velocity" };
  if (/搜索词池|词池|strategy/i.test(rc)) return { view: "category", switchFn: "switchSub03", tab: "pool", panelId: "sub-03-pool" };
  if (/compliance/i.test(eng) || rc.startsWith("RC_COMPLIANCE")) return { view: "category", switchFn: "switchSub03", tab: "compliance", panelId: "sub-03-compliance" };
  if (/t6/i.test(eng)) return { view: "tickets", switchFn: "switchSub02", tab: "t6", panelId: "sub-02-t6" };
  if (/amazon/i.test(eng)) return { view: "tickets", switchFn: "switchSub02", tab: "amazonppc", panelId: "sub-02-amazonppc" };
  if (/brand/i.test(eng) || /品牌词/i.test(rc)) return { view: "tickets", switchFn: "switchSub02", tab: "brandguard", panelId: "sub-02-brandguard" };
  if (/defense/i.test(eng)) return { view: "tickets", switchFn: "switchSub02", tab: "defense", panelId: "sub-02-defense" };
  if (/creator/i.test(eng)) return { view: "planner", switchFn: "switchSub04", tab: "creators", panelId: "sub-04-creators" };
  if (/sku_health/i.test(eng)) return { view: "planner", switchFn: "switchSub04", tab: "skuhealth", panelId: "sub-04-skuhealth" };
  if (/causal/i.test(eng)) return { view: "brief", switchFn: "switchSub01", tab: "causal", panelId: "sub-01-causal" };
  if (/l0|meta_8gate/i.test(eng) || rc.startsWith("RC_L0") || rc.startsWith("RC_META")) return { view: "tickets", switchFn: "switchSub02", tab: "g0g8", panelId: "sub-02-g0g8" };
  return { view: "brief", switchFn: "switchSub01", tab: "trigger", panelId: "sub-01-trigger" };
}
function jumpFromTriggerHub(engine, rootCause, conflictType, routeSpec = "") {
  const target = triggerJumpTarget(engine, rootCause, conflictType, routeSpec);
  const segIds = { brief: "sub-01-seg", tickets: "sub-02-seg", category: "sub-03-seg", planner: "sub-04-seg", config: "sub-05-seg" };
  if (typeof switchView === "function") switchView(target.view);
  const btn = [...document.querySelectorAll(`#${segIds[target.view]} > button.seg-item`)].find(b => (b.getAttribute("onclick") || "").includes(`'${target.tab}'`));
  if (typeof window[target.switchFn] === "function") window[target.switchFn](target.tab, btn);
  setTimeout(() => document.getElementById(target.panelId)?.scrollIntoView({ behavior: "smooth", block: "start" }), 30);
}
