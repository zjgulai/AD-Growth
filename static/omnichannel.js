// v4.3 Omnichannel engines: Amazon PPC, creator NetCVR detox and SKU health.
function omniSourceLabel(mode, filename) {
  if (mode === "uploaded_csv") return `实测上传 · ${filename || "CSV"}`;
  if (mode === "mcp_csv_path") return `MCP CSV · ${filename || "CSV"}`;
  if (mode === "demo_baseline") return "内置完整经营示例（非上传实测）";
  return "内置样本基线";
}
function omniSignedPct(v) {
  const n = Number(v || 0);
  return `${n > 0 ? "+" : ""}${n}%`;
}
function omniMetric(label, value, foot = "") {
  return `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(label)}</div><div class="kpi-big num" style="font-size:28px;">${escapeHtml(value)}</div><div class="kpi-foot">${escapeHtml(foot)}</div></div>`;
}

async function refreshAmazonPpc() {
  const resp = await fetch("/api/v4/amazon-ppc/summary");
  const r = await readJsonOrToast(resp, "读取 Amazon PPC 分流");
  if (!r) return;
  document.getElementById("amz-source-pill").textContent = omniSourceLabel(r.data_source_mode, r.source_filename);
  document.getElementById("amz-kpis").innerHTML = [
    omniMetric("健康分（仅排序）", `${r.health_score}/100`, r.disclaimer || "只读人工复核"),
    omniMetric("窗口成熟度", r.window_maturity === "UNDER_14D_LOW_CONFIDENCE" ? "<14天低置信" : `${r.window_days}天成熟窗口`, r.window_confidence_note || `否词冻结线 ${r.window_maturity === "UNDER_14D_LOW_CONFIDENCE" ? "已触发" : "未触发"}`),
    omniMetric("四层搜索词", `${r.terms_count} 个`, `未覆盖金词 ${r.uncovered_gold_terms?.length || 0} 个`),
    omniMetric("品牌防御 Bid Max", r.brand_defense?.bid_max != null ? `$${r.brand_defense.bid_max}` : "未测", "AOV × CVR_brand × target ACOS / 100"),
  ].join("");
  const syn = r.a10_external_synergy || {};
  const warnings = [];
  if (syn.external_heating_blocked) warnings.push(syn.block_reason || "库存不足，阻断站外加热");
  if (r.negative_suppressed_by_under_14d_window_count) warnings.push(`${r.negative_suppressed_by_under_14d_window_count} 个潜在否词因窗口不足 14 天被 kappa=20 先验保护冻结`);
  if ((r.priority_queue?.P0_negative_or_cannibalization || []).length) warnings.push(`P0 排查 ${r.priority_queue.P0_negative_or_cannibalization.length} 个：否词或 Top3 蚕食降档`);
  document.getElementById("amz-a10-box").innerHTML = `
    <div class="decision-card ${warnings.length ? "warn" : "ok"}" style="margin-bottom:14px;">
      <div class="decision-tag">A10 外部流量权重 3.2x · 等效站内推进 ${syn.equivalent_internal_search_push_clicks || 0} clicks/day</div>
      <div class="decision-body">${warnings.length ? warnings.map(escapeHtml).join("<br/>") : "自然排名、库存与站外流量未触发阻断；所有建议仍需人工复核。"}</div>
    </div>`;
  const clsFor = layer => layer === "NEGATIVE_EXACT_BAYES" ? "err" : (layer === "HARVEST_EXACT" ? "ok" : (layer === "EXPAND_PHRASE_BROAD" ? "blue" : ""));
  document.getElementById("amz-tbody").innerHTML = (r.terms || []).map(t => `<tr>
    <td><strong>${escapeHtml(t.search_term)}</strong><br/><span class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(t.match_type)} · ${escapeHtml(t.campaign_name)}${t.is_brand_term ? " · 品牌词" : ""}${t.organic_rank ? ` · 自然#${t.organic_rank}` : ""}</span></td>
    <td class="mono">${t.clicks} clicks · ${t.orders} orders<br/>${t.actual_acos_pct == null ? "实测 ACOS 未测" : `实测 ACOS ${t.actual_acos_pct}%`}</td>
    <td class="mono">${t.posterior_cvr_pct}% / ${t.posterior_acos_pct}%</td>
    <td><span class="pill ${clsFor(t.layer)}">${escapeHtml(t.layer)}</span>${t.uncovered_gold_term ? '<br/><span class="pill ok" style="margin-top:4px;">未覆盖金词</span>' : ""}${t.a10_synergy_action ? '<br/><span class="pill warn" style="margin-top:4px;">Top3 蚕食降档</span>' : ""}</td>
    <td class="mono">${omniSignedPct(t.recommended_bid_adjustment_pct)}<br/><span style="font-size:12px;color:var(--ink-muted);">边界 ±15%</span></td>
    <td style="min-width:260px;"><div style="font-size:12.5px;">${escapeHtml(humanizeText(t.recommended_action))}</div>${t.a10_recovery_line ? `<div style="font-size:12px;color:var(--warn-ink);margin-top:4px;">${escapeHtml(t.a10_recovery_line)}</div>` : ""}<div style="font-size:12px;color:var(--ink-muted);margin-top:4px;">auto_write_allowed=false</div></td>
  </tr>`).join("");
}
async function uploadAmazonPpcCsv() {
  const f = document.getElementById("amz-file").files[0];
  if (!f) { showToast("请先选择 Amazon 搜索词 CSV"); return; }
  const fd = new FormData(); fd.append("file", f);
  const target = encodeURIComponent(document.getElementById("amz-target-acos")?.value || "25");
  const resp = await fetch(`/api/v4/amazon-ppc/upload-csv?target_acos_pct=${target}`, { method: "POST", body: fd });
  const data = await readJsonOrToast(resp, "上传 Amazon 搜索词报告");
  if (!data) return;
  showToast(`已接入 ${data.terms_count} 个搜索词`);
  refreshAmazonPpc();
}
async function resetAmazonPpc() {
  const resp = await fetch("/api/v4/amazon-ppc/reset", { method: "POST" });
  if (!(await readJsonOrToast(resp, "恢复 Amazon 样本"))) return;
  showToast("已恢复 Amazon 样本基线");
  refreshAmazonPpc();
}

async function refreshSkuHealth() {
  const resp = await fetch("/api/v4/sku-health/summary");
  const r = await readJsonOrToast(resp, "读取 SKU 健康度");
  if (!r) return;
  document.getElementById("sku-health-source-pill").textContent = omniSourceLabel(r.data_source_mode, r.source_filename);
  document.getElementById("sku-degradation-box").innerHTML = r.honest_degradation_triggered
    ? `<div class="decision-card warn" style="margin-bottom:14px;"><div class="decision-tag">诚实降级已触发</div><div class="decision-body">缺失维度：${escapeHtml((r.missing_dimensions || []).join(" · "))}。禁止伪造净毛利或库存，仅按动销速度输出 PROVISIONAL_V1/V2；不产生正式 S 级。</div></div>`
    : `<div class="decision-card ok" style="margin-bottom:14px;"><div class="decision-tag">完整字段</div><div class="decision-body">固定权重：动销 30、净毛利 30、库存 25、口碑 15。S≥82，A 68–81.9，B 52–67.9，C&lt;52。</div></div>`;
  document.getElementById("sku-health-tbody").innerHTML = (r.skus || []).map(x => {
    const gradeCls = x.grade === "S" ? "ok" : (x.grade === "A" ? "blue" : (x.grade === "B" ? "warn" : "err"));
    return `<tr>
      <td><strong>${escapeHtml(x.sku_code)}</strong><br/><span style="font-size:12px;color:var(--ink-muted);">${escapeHtml(x.display_name || "")}</span></td>
      <td><span class="pill ${gradeCls}">${escapeHtml(x.grade)}</span><br/><span class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(humanizeCode(x.grading_mode))}</span></td>
      <td class="mono">${x.total_score == null ? "未测" : `${x.total_score}/100`}</td>
      <td class="mono">${x.net_margin_pct == null ? "未测" : `${x.net_margin_pct}%`}</td>
      <td><span class="pill ${x.inventory_alert ? "err" : "ok"}">${escapeHtml(humanizeCode(x.inventory_status))}</span></td>
      <td><span class="pill ${x.margin_strategy === "FORBID_PRICE_CUT_USE_GWP" ? "warn" : "ok"}">${x.margin_strategy === "FORBID_PRICE_CUT_USE_GWP" ? "禁止降价 · 用 GWP" : "标准毛利防御"}</span></td>
      <td>${x.scaling_blocked ? '<span class="pill err">Blocked</span>' : '<span class="pill ok">Open</span>'}</td>
    </tr>`;
  }).join("");
}
async function uploadSkuHealthCsv() {
  const f = document.getElementById("sku-file").files[0];
  if (!f) { showToast("请先选择 SKU 健康 CSV"); return; }
  const fd = new FormData(); fd.append("file", f);
  const resp = await fetch("/api/v4/sku-health/upload-csv", { method: "POST", body: fd });
  const data = await readJsonOrToast(resp, "上传 SKU 健康 CSV");
  if (!data) return;
  showToast(data.honest_degradation_triggered ? "已接入：缺字段诚实降级" : "已接入完整 SKU 健康数据");
  refreshSkuHealth();
}
async function resetSkuHealth() {
  const resp = await fetch("/api/v4/sku-health/reset", { method: "POST" });
  if (!(await readJsonOrToast(resp, "恢复 SKU 示例"))) return;
  showToast("已恢复 SKU 内置示例");
  refreshSkuHealth();
}

async function refreshCreators() {
  const resp = await fetch("/api/v4/creators/summary");
  const r = await readJsonOrToast(resp, "读取达人排毒台");
  if (!r) return;
  document.getElementById("creator-source-pill").textContent = omniSourceLabel(r.data_source_mode, r.source_filename);
  const counts = r.tier_counts || {};
  document.getElementById("creator-kpis").innerHTML = [
    omniMetric("白名单 Spark 加码", `${counts.WHITELIST_SPARK_SCALE || 0} 位`, "单次调幅 ≤ +10% · 5天回滚"),
    omniMetric("观察钩子整改", `${counts.WATCH_HOOK_OPTIMIZE || 0} 位`, "纯佣合作 · 7-14天换钩子"),
    omniMetric("淘汰排毒", `${counts.DETOX_ELIMINATE || 0} 位`, `券站疑似漏单 ${r.coupon_leak_count || 0} 位`),
  ].join("");
  const tierCls = t => t === "WHITELIST_SPARK_SCALE" ? "ok" : (t === "DETOX_ELIMINATE" ? "err" : "warn");
  document.getElementById("creator-tbody").innerHTML = (r.creators || []).map(x => `<tr>
    <td><strong>${escapeHtml(x.creator_handle)}</strong><br/><span class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(x.market)} · ${escapeHtml(x.sku_code)}</span></td>
    <td class="mono">$${Number(x.gmv || 0).toLocaleString()}<br/>${x.orders} orders</td>
    <td class="mono">${x.raw_cvr_pct}% / ${x.refund_rate_pct}% / <strong>${x.net_cvr_pct}%</strong></td>
    <td class="mono">$${Number(x.net_contribution || 0).toLocaleString()}<br/>${x.net_margin_pct == null ? "净利率未测" : `${x.net_margin_pct}%`}</td>
    <td><span class="pill ${x.audience_match_pct >= 60 ? "ok" : "err"}">受众 ${x.audience_match_pct}%</span><br/><span class="mono" style="font-size:12px;color:var(--ink-muted);">UTM ${x.utm_orders} · 码 ${x.code_orders}</span>${x.coupon_leak_suspected ? '<br/><span class="pill err" style="margin-top:4px;">券站漏单疑似</span>' : ""}</td>
    <td><span class="pill ${tierCls(x.tier)}">${escapeHtml(humanizeCode(x.tier))}</span><br/><span style="font-size:12px;color:var(--ink-secondary);">${escapeHtml(x.tier_action)}</span></td>
    <td><button class="btn-pill outline-blue sm" onclick="openCreatorBrief('${jsStr(x.creator_handle)}','${jsStr(x.sku_code)}','${jsStr(x.market)}')">合规 Brief</button></td>
  </tr>`).join("");
}
async function uploadCreatorCsv() {
  const f = document.getElementById("creator-file").files[0];
  if (!f) { showToast("请先选择达人 CSV"); return; }
  const fd = new FormData(); fd.append("file", f);
  const resp = await fetch("/api/v4/creators/upload-csv", { method: "POST", body: fd });
  const data = await readJsonOrToast(resp, "上传达人 CSV");
  if (!data) return;
  showToast(`已接入 ${data.creators_count} 位达人`);
  refreshCreators();
}
async function resetCreators() {
  const resp = await fetch("/api/v4/creators/reset", { method: "POST" });
  if (!(await readJsonOrToast(resp, "恢复达人样本"))) return;
  showToast("已恢复达人样本基线");
  refreshCreators();
}
async function openCreatorBrief(handle, sku, market) {
  const resp = await fetch("/api/v4/creators/brief", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ creator_handle: handle, sku_code: sku, market, persona_slice: "second_time_working" }),
  });
  const data = await readJsonOrToast(resp, "生成达人合规 Brief");
  if (!data) return;
  const verdict = data.compliance_verdict?.verdict || "UNKNOWN";
  openDrawer(
    `${handle} · ${market} 合规达人 Brief`,
    `${sku} · ${verdict} · can_publish_auto=${data.compliance_verdict?.can_publish_auto}`,
    [["TrustBrief 事实", (data.trust_brief?.objective_parameter_facts || []).slice(0, 2).join("；")], ["机器初筛", verdict], ["铁律", "不自动发布，必须人工终审"]],
    data.brief_markdown,
    true,
  );
}

function bindOmniCsvDropzone(panelSelector, inputId, uploadFn) {
  const panel = document.querySelector(panelSelector);
  const input = document.getElementById(inputId);
  if (!panel || !input) return;
  ["dragenter", "dragover"].forEach(type => panel.addEventListener(type, e => {
    if (currentUserRole === "guest") return;
    e.preventDefault();
    panel.classList.add("omni-drop-active");
  }));
  ["dragleave", "drop"].forEach(type => panel.addEventListener(type, e => {
    e.preventDefault();
    panel.classList.remove("omni-drop-active");
  }));
  panel.addEventListener("drop", e => {
    if (currentUserRole === "guest") { showToast("guest 为只读角色，不能上传覆盖快照"); return; }
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    input.files = e.dataTransfer.files;
    uploadFn();
  });
}

function applyOmnichannelGuestGuards() {
  if (currentUserRole !== "guest") return;
  ["amz-write-controls", "sku-write-controls", "creator-write-controls"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = "none";
  });
}
function initOmnichannelDropzones() {
  bindOmniCsvDropzone("#sub-02-amazonppc .omni-panel", "amz-file", uploadAmazonPpcCsv);
  bindOmniCsvDropzone("#sub-04-skuhealth .omni-panel", "sku-file", uploadSkuHealthCsv);
  bindOmniCsvDropzone("#sub-04-creators .omni-panel", "creator-file", uploadCreatorCsv);
}
setTimeout(() => { applyOmnichannelGuestGuards(); initOmnichannelDropzones(); }, 750);
