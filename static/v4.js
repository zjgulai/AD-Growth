  function trendChip(delta, unit = "", goodWhenDown = false, prefix = "", label = "") {
    if (!latestBatchTrend || !latestBatchTrend.has_previous || !Number.isFinite(Number(delta))) return "";
    const n = Number(delta);
    if (n === 0) return `<span class="trend-chip flat">${label ? `${escapeHtml(label)} ` : ""}± ${prefix}0${unit} vs 上批次</span>`;
    const good = goodWhenDown ? n < 0 : n > 0;
    const arrow = n > 0 ? "↑" : "↓";
    const sign = n > 0 ? "+" : "-";
    return `<span class="trend-chip ${good ? "up" : "down"}">${label ? `${escapeHtml(label)} ` : ""}${arrow} ${sign}${prefix}${Math.abs(n)}${unit} vs 上批次</span>`;
  }


// ==================== v4.0 PHASE 1: NA/EU DUAL-TRACK ENGINES ====================
let globalMarket = "NA";
let compiledRulesCache = null;

function setGlobalMarket(mkt) {
  globalMarket = mkt;
  ["#v4-mkt-02-seg", "#v4-mkt-04-seg"].forEach(sel => {
    document.querySelectorAll(`${sel} .seg-item`).forEach(btn => {
      btn.classList.toggle("active", btn.textContent.startsWith(mkt));
    });
  });
  const ccEl = document.getElementById("pf-cc");
  if (ccEl) ccEl.value = mkt === "EU" ? "DE" : "US";
  refreshT6Monitor();
  refreshPreflight();
  refreshMetaRules();
  refreshBudgetConstitution();
  refreshTCPLCalibrator();
}

function switchSub02(tab, btn) {
  document.querySelectorAll("#sub-02-seg .seg-item").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  document.getElementById("sub-02-g0g8").style.display = tab === "g0g8" ? "block" : "none";
  document.getElementById("sub-02-t6").style.display = tab === "t6" ? "block" : "none";
  document.getElementById("sub-02-preflight").style.display = tab === "preflight" ? "block" : "none";
  document.getElementById("sub-02-actionlog").style.display = tab === "actionlog" ? "block" : "none";
  document.getElementById("sub-02-amazonppc").style.display = tab === "amazonppc" ? "block" : "none";
  document.getElementById("sub-02-defense").style.display = tab === "defense" ? "block" : "none";
  document.getElementById("sub-02-brandguard").style.display = tab === "brandguard" ? "block" : "none";
  if (tab === "actionlog") refreshActionLogs();
  if (tab === "amazonppc" && typeof refreshAmazonPpc === "function") refreshAmazonPpc();
  if (tab === "defense" && typeof refreshDefenseSummary === "function") refreshDefenseSummary();
  if (tab === "brandguard" && typeof refreshBrandGuard === "function") refreshBrandGuard();
  if (tab === "brandguard" && typeof window.refreshBrandCasesV6 === "function") window.refreshBrandCasesV6();
  if (tab === "t6") refreshT6Monitor();
  if (tab === "preflight") { refreshPreflight(); refreshMetaRules(); }
}

function switchSub04(tab, btn) {
  document.querySelectorAll("#sub-04-seg .seg-item").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  document.getElementById("sub-04-slots").style.display = tab === "slots" ? "block" : "none";
  document.getElementById("sub-04-budget").style.display = tab === "budget" ? "block" : "none";
  document.getElementById("sub-04-tcpl").style.display = tab === "tcpl" ? "block" : "none";
  document.getElementById("sub-04-skuhealth").style.display = tab === "skuhealth" ? "block" : "none";
  document.getElementById("sub-04-creators").style.display = tab === "creators" ? "block" : "none";
  document.getElementById("sub-04-competitor-aff").style.display = tab === "competitorAff" ? "block" : "none";
  if (tab === "budget") refreshBudgetConstitution();
  if (tab === "tcpl") refreshTCPLCalibrator();
  if (tab === "skuhealth" && typeof refreshSkuHealth === "function") refreshSkuHealth();
  if (tab === "creators" && typeof refreshCreators === "function") refreshCreators();
  if (tab === "competitorAff" && typeof refreshCompetitorAff === "function") refreshCompetitorAff();
}

async function refreshT6Monitor() {
  const res = await (await fetch(`/api/v4/t6-monitor?market=ALL`)).json();
  const modeLabel = res.data_source_mode === "uploaded_t6_csv" ? "实测 T6 CSV" : (res.data_source_mode === "derived_from_meta_csv" ? "衍生自 Meta 实测" : "示例快照");
  const sourcePill = document.getElementById("t6-source-pill");
  if (sourcePill) sourcePill.textContent = `${modeLabel} · ${humanizeText(res.source_label || "")}`;
  document.getElementById("t6-reallow-pill").textContent = `${modeLabel} · 关停释放可重配 $${res.released_reallocation_pool}`;
  document.getElementById("t6-tracks-container").innerHTML = res.tracks.map(t => {
    const cls = t.severity === "P0" ? "err" : (t.severity === "P1" ? "warn" : "ok");
    const anoHtml = t.anomalies.length
      ? t.anomalies.map(a => `<span class="pill err">${escapeHtml(humanizeText(a))}</span>`).join(" ")
      : `<span class="pill ok">无进度/夜间异常</span>`;
    return `<div class="decision-card ${cls}" style="margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <div>
          <span class="decision-tag">${escapeHtml(t.market)} · ${escapeHtml(t.phase)} · ${escapeHtml(humanizeCode(t.act_code))}</span>
          <div class="decision-title" style="margin-top:2px;">${escapeHtml(t.channel_id)}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <span class="pill">消耗进度 ${t.pace_pct}% ($${t.actual_daily_spend} / $${t.expected_daily_spend})</span>
          <span class="pill ${t.roi_status.includes('RED') ? 'err' : (t.roi_status.includes('ORANGE') ? 'warn' : 'ok')}">7日 ROI ${t.rolling_7d_roi}x (目标 ${t.target_roi}x)</span>
        </div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">${anoHtml}</div>
      <div class="decision-body"><strong>执行动作：</strong>${escapeHtml(humanizeText(t.act_instruction))}</div>
    </div>`;
  }).join("");
}

async function refreshPreflight() {
  const payload = {
    market: globalMarket,
    country_code: document.getElementById("pf-cc")?.value || "US",
    pool: document.getElementById("pf-pool")?.value || "TEST",
    ad_status: document.getElementById("pf-adstatus")?.value || null,
    sku_code: document.getElementById("pf-sku")?.value || "M9",
    budget_type: document.getElementById("pf-budget")?.value || "CBO",
    material_id: document.getElementById("pf-material")?.value || "AD001",
    hook: document.getElementById("pf-pain")?.value || "PainPoint-NightFeed",
    designer: document.getElementById("pf-designer")?.value || "Alex",
  };
  const res = await (await fetch("/api/v4/meta-preflight", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  })).json();
  const pill = document.getElementById("pf-status-pill");
  pill.className = res.all_checks_passed ? "pill ok" : "pill err";
  pill.textContent = res.all_checks_passed ? "三层命名门禁全绿" : "命名拦截";
  const lenNote = Object.entries(res.name_lengths || {})
    .map(([k, v]) => `${k.replace("_name", "")}:${v}字符`).join(" · ");
  document.getElementById("pf-output-box").innerHTML = `
    <div class="spec-formula" style="margin-bottom:8px;"><strong>Campaign:</strong> ${escapeHtml(res.names.campaign_name)} <span style="color:var(--ink-muted);font-size:12px;">(${res.tcpl_anchor} · ${lenNote})</span></div>
    <div class="spec-formula" style="margin-bottom:8px;"><strong>AdSet:</strong> ${escapeHtml(res.names.adset_name)}</div>
    <div class="spec-formula" style="margin-bottom:8px;"><strong>Ad:</strong> ${escapeHtml(res.names.ad_name)} ${res.ad_status_tag ? `<span class="pill blue">${escapeHtml(res.ad_status_tag)}</span>` : ""}</div>
    <div class="kpi-label" style="margin:10px 0 4px;">Meta 动态 UTM (发布前贴入 URL Parameters · 含 ad_id/placement 防篡改主键)</div>
    <div class="spec-formula" style="color:var(--action);margin-bottom:10px;">${escapeHtml(res.meta_dynamic_utm_params)}</div>
    <div class="decision-card warn" style="padding:12px 14px;">
      <div class="decision-body" style="font-size:12.5px;">${escapeHtml(res.critical_launch_warning)}</div>
    </div>
  `;
}

async function refreshMetaRules() {
  const payload = {
    sku_code: document.getElementById("pf-sku")?.value || "M5",
    market: globalMarket,
    under_attribution_rate_pct: parseFloat(document.getElementById("rules-underattr")?.value || "20"),
    threshold_profile: document.getElementById("rules-profile")?.value || "s104_playbook",
  };
  const res = await (await fetch("/api/v4/meta-rules-compile", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  })).json();
  compiledRulesCache = res;
  document.getElementById("rules-anchor-pill").textContent = `${res.market.market} 显示锚点 ${res.market.symbol}${res.platform_display_tcpl_anchor} (真实 ${res.market.symbol}${res.real_tcpl}) · ${res.threshold_profile === "s25_aligned" ? "S25 全通知" : "S104 自动执行"}`;
  document.getElementById("rules-warning-box").innerHTML = res.conflict_warning
    ? `<div class="decision-card ${res.threshold_profile === "s25_aligned" ? "ok" : "warn"}" style="padding:10px 14px;"><div class="decision-body" style="font-size:12px;">${escapeHtml(res.conflict_warning)}<br/><span style="color:var(--ink-muted);">${escapeHtml(res.retarget_note || "")}</span></div></div>`
    : "";
  document.getElementById("rules-list-box").innerHTML = res.rules.map(r => `
    <div class="spec-card" style="padding:12px 14px;gap:6px;">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
        <strong style="font-size:13px;">${escapeHtml(r.rule_id)}</strong>
        <span class="pill ${r.pool.includes('Testing') ? 'blue' : ''}">${escapeHtml(r.pool)}</span>
      </div>
      <div class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(r.name_filter)} · ${escapeHtml(r.schedule)}</div>
      <div class="spec-formula" style="padding:6px 9px;">IF ${escapeHtml(r.conditions)}</div>
      <div style="font-size:12.5px;font-weight:600;color:var(--action);">THEN → ${escapeHtml(r.action)}</div>
    </div>
  `).join("");
}

function copyCompiledRules() {
  if (!compiledRulesCache) return;
  navigator.clipboard?.writeText(JSON.stringify(compiledRulesCache, null, 2));
  showToast("已复制 6 条 Meta Automated Rules 规则 JSON");
}

async function refreshBudgetConstitution() {
  const payload = {
    market: globalMarket,
    cash_cap: parseFloat(document.getElementById("bc-cash")?.value || "120000"),
    prev_month_spend: parseFloat(document.getElementById("bc-prev")?.value || "95000"),
    target_gmv: parseFloat(document.getElementById("bc-gmv")?.value || "480000"),
    target_roi: parseFloat(document.getElementById("bc-roi")?.value || "4.2"),
    inventory_coverage_ratio: parseFloat(document.getElementById("bc-inv")?.value || "1.25"),
  };
  const res = await (await fetch("/api/v4/budget-constitution", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  })).json();
  const sym = res.market.symbol;
  document.getElementById("bc-binding-pill").textContent = `瓶颈约束: ${humanizeText(res.binding_constraint)}`;
  const alertsHtml = res.guardrail_alerts.length
    ? `<div class="decision-card err" style="margin-bottom:14px;"><div class="decision-body">${res.guardrail_alerts.map(a => escapeHtml(humanizeText(a))).join("<br/>")}</div></div>`
    : "";
  document.getElementById("bc-output-box").innerHTML = `
    ${alertsHtml}
    <div class="grid-3">
      <div class="kpi-tile"><div class="kpi-label">月度总盘上限 (${res.market.currency})</div><div class="kpi-big num" style="font-size:32px;">${sym}${res.monthly_total_cap.toLocaleString()}</div><div class="kpi-foot">三轨取最小 · 瓶颈: ${escapeHtml(humanizeText(res.binding_constraint))}</div></div>
      <div class="kpi-tile"><div class="kpi-label">常规平台矩阵盘 (88%)</div><div class="kpi-big num" style="font-size:32px;color:var(--action);">${sym}${res.active_matrix_budget.toLocaleString()}</div><div class="kpi-foot">最大余数法精确取整对账</div></div>
      <div class="kpi-tile"><div class="kpi-label">锁定机动金 (12% · 授权≠消耗)</div><div class="kpi-big num" style="font-size:32px;color:var(--warn-ink);">${sym}${res.reserve_pool.total.toLocaleString()}</div><div class="kpi-foot">${res.reserve_pool.buckets.map(b => `${b.label.split(' ')[0]} ${sym}${b.amount.toLocaleString()}`).join(' · ')}</div></div>
    </div>
    <div class="grid-2" style="margin-bottom:0;">
      <div>
        <div class="tile-hd-mono" style="margin-bottom:10px;">平台预算切分 (15%-35% 护栏)</div>
        ${res.platform_allocation.map(p => `<div class="bar-row"><div class="bar-head"><span>${escapeHtml(p.platform)}</span><strong class="mono">${sym}${p.budget.toLocaleString()} (${p.share_pct}%)</strong></div><div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, p.share_pct * 2.5)}%"></div></div></div>`).join("")}
      </div>
      <div>
        <div class="tile-hd-mono" style="margin-bottom:10px;">档期权重曲线与目标 ROAS (25 / 55 / 20)</div>
        <table><thead><tr><th>阶段</th><th>预算</th><th>阶段系数</th><th>目标 ROAS</th></tr></thead><tbody>
          ${res.phase_schedule.map(ph => `<tr><td><strong>${escapeHtml(ph.label)}</strong></td><td class="mono">${sym}${ph.budget.toLocaleString()} (${ph.share_pct}%)</td><td class="mono">${ph.roas_stage_factor}x</td><td class="mono" style="color:var(--action);font-weight:700;">${ph.target_roas}x</td></tr>`).join("")}
        </tbody></table>
      </div>
    </div>
  `;
}

async function refreshTCPLCalibrator() {
  const payload = {
    sku_code: document.getElementById("tcpl-sku")?.value || "M5",
    market: globalMarket,
    target_net_margin_pct: parseFloat(document.getElementById("tcpl-netm")?.value || "15"),
    refund_rate_pct: parseFloat(document.getElementById("tcpl-ref")?.value || "6.5"),
    under_attribution_rate_pct: parseFloat(document.getElementById("tcpl-u")?.value || "20"),
    ltv_repeat_multiplier: parseFloat(document.getElementById("tcpl-ltv")?.value || "1.25"),
  };
  const res = await (await fetch("/api/v4/tcpl-calibrate", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  })).json();
  const sym = res.market.symbol;
  const st = res.steps;
  document.getElementById("tcpl-mkt-pill").textContent = `${res.market.market} · ${res.market.currency} · ${res.market.compliance_regime}`;
  document.getElementById("tcpl-output-box").innerHTML = `
    <div class="grid-4">
      <div class="kpi-tile"><div class="kpi-label">Step 1 扣税&amp;退款有效 AOV</div><div class="kpi-big num" style="font-size:28px;">${sym}${st.step1_refund_effective_aov}</div><div class="kpi-foot">税后 ${sym}${st.step0_tax_net_aov} (VAT ${res.inputs.vat_rate_pct}%)</div></div>
      <div class="kpi-tile"><div class="kpi-label">真实目标 TCPL</div><div class="kpi-big num" style="font-size:28px;color:var(--ok-ink);">${sym}${st.step1_real_tcpl}</div><div class="kpi-foot">保本 CPA ${sym}${st.step1_breakeven_cpa} · 目标 ROAS ${st.step1_target_roas}x</div></div>
      <div class="kpi-tile"><div class="kpi-label">Step 2 后台显示 CPA 上限</div><div class="kpi-big num" style="font-size:28px;color:var(--action);">${sym}${st.step2_platform_display_cpa_ceiling}</div><div class="kpi-foot">动态容错带 +${st.step2_dynamic_tolerance_band_pct}% (抗 ${res.inputs.under_attribution_rate_pct}% 丢单)</div></div>
      <div class="kpi-tile"><div class="kpi-label">Step 3 LTV 校准后台 CPA</div><div class="kpi-big num" style="font-size:28px;">${sym}${st.step3_ltv_platform_display_cpa}</div><div class="kpi-foot">真实 LTV TCPL ${sym}${st.step3_ltv_calibrated_real_tcpl}</div></div>
    </div>
    <div class="decision-card ok">
      <div class="decision-tag">平台欠归因容错结论 · ${escapeHtml(res.market.insurance_note)}</div>
      <div class="decision-body"><strong>${escapeHtml(res.executive_guidance)}</strong></div>
      ${res.click_to_site_loss_note ? `<div class="decision-body" style="margin-top:6px;font-size:12px;color:var(--ink-secondary);">${escapeHtml(res.click_to_site_loss_note)}</div>` : ""}
    </div>
  `;
}

let actionLogStatus = "all";
function filterActionLogs(status, btn) {
  actionLogStatus = status;
  document.querySelectorAll("#actionlog-filter-seg .seg-item").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  refreshActionLogs();
}
async function refreshActionLogs() {
  const resp = await fetch(`/api/v4/action-logs?status=${encodeURIComponent(actionLogStatus)}`);
  const r = await resp.json();
  latestActionSummary = r;
  updateRollbackAlertPill();
  document.getElementById("actionlog-list").innerHTML = (r.logs || []).map(x => {
    const cls = x.review_status === "ROLLBACK_REQUIRED" ? "err" : (x.review_status === "PENDING_REVIEW" ? "warn" : "ok");
    return `<div class="decision-card ${cls}">
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div><div class="decision-tag">${escapeHtml(humanizeCode(x.priority))} · ${escapeHtml(x.operator)} · ${escapeHtml(x.created_at)}</div>
        <div class="decision-title">${escapeHtml(x.ad_id)} · ${escapeHtml(humanizeCode(x.review_status))}</div></div>
        <span class="pill">基线 CPA $${x.baseline_cpa_usd} · ROAS ${x.baseline_roas}x</span>
      </div>
      <div class="decision-body"><strong>动作：</strong>${escapeHtml(x.action_detail || "")}<br/><strong>复核：</strong>${escapeHtml(x.rollback_reason || "等待下一批次 Meta 实测数据复核")}</div>
      ${x.review_status === "ROLLBACK_REQUIRED" && currentUserRole !== "guest" ? `<button class="btn-pill outline-blue sm" onclick="resolveRollback('${jsStr(x.log_id)}')">确认已回滚</button>` : ""}
    </div>`;
  }).join("") || '<div class="kpi-foot">暂无留痕</div>';
}
async function resolveRollback(id) {
  const resp = await fetch(`/api/v4/action-logs/${id}/resolve-rollback`, { method: "POST" });
  if (!resp.ok) { showToast("确认回滚失败"); return; }
  showToast("已确认回滚");
  refreshActionLogs();
}
function openActionLogTab() {
  switchView("tickets");
  const order = ["g0g8", "t6", "preflight", "actionlog", "amazonppc"];
  const btn = document.querySelectorAll("#sub-02-seg .seg-item")[order.indexOf("actionlog")];
  switchSub02("actionlog", btn);
}
async function uploadT6Csv() {
  const f = document.getElementById("t6-file").files[0];
  if (!f) { showToast("请先选择 T6 CSV"); return; }
  const fd = new FormData(); fd.append("file", f);
  const resp = await fetch("/api/v4/t6-upload-csv", { method: "POST", body: fd });
  const data = await readJsonOrToast(resp, "上传 T6 实测 CSV");
  if (!data) return;
  showToast(`已接入 ${data.tracks_count} 条 T6 实测渠道`);
  refreshT6Monitor();
}
async function resetT6() {
  const resp = await fetch("/api/v4/t6-reset", { method: "POST" });
  const data = await readJsonOrToast(resp, "恢复 T6 默认数据");
  if (!data) return;
  showToast("已恢复 T6 数据源优先级");
  refreshT6Monitor();
}

  async function markTicketExecuted(adId) {
    if (!latestDiag) return;
    const t = latestDiag.tickets.find(x => x.ad_id === adId);
    if (!t) { showToast("未找到对应工单"); return; }
    const fn = t.funnel_snapshot || {};
    const payload = {
      ad_id: t.ad_id,
      sku_code: t.sku_code,
      channel: t.channel,
      campaign_role: t.campaign_role,
      priority: t.priority,
      automation_level: t.automation_level,
      anomaly: t.five_part_contract["1_anomaly"],
      root_cause_layer: t.five_part_contract["3_root_cause"],
      action_type: "manual_single_variable",
      action_detail: t.five_part_contract["4_smallest_action"],
      baseline_spend_usd: fn.spend_usd || 0,
      baseline_cpa_usd: fn.cpa_usd || 0,
      baseline_roas: fn.roas || 0,
      market: "NA",
    };
    const resp = await fetch("/api/v4/action-logs", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
    });
    const data = await readJsonOrToast(resp, "写入21列留痕");
    if (!data) return;
    showToast(`已写入 Action-Log：${data.log_id}`);
    if (typeof refreshActionLogs === "function") refreshActionLogs();
  }

  function updateRollbackAlertPill() {
    const pill = document.getElementById("rollback-alert-pill");
    if (!pill) return;
    const cnt = Number(latestActionSummary?.rollback_required_count ?? latestDiag?.rollback_alerts?.rollback_required_count ?? 0);
    pill.style.display = cnt > 0 ? "" : "none";
    pill.textContent = `需回滚 ${cnt} 条`;
  }
