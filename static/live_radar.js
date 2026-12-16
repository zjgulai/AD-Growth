let latestEntryCRadar = null;
let latestCompetitorVoc = null;
let latestRadarClusters = [];
let latestVocPacks = [];

function radarFmtMoney(v) {
  const n = Number(v || 0);
  return n === 0 ? "$0.0000" : `$${n.toFixed(n < 0.01 ? 6 : 4)}`;
}
function radarErrorMessage(err) {
  return String(err?.message || err || "未知错误");
}
async function radarFetchJson(url, options = {}) {
  const res = await fetch(url, options);
  let payload = null;
  try { payload = await res.json(); } catch (_) { payload = {}; }
  if (!res.ok) {
    const detail = payload.detail || payload.error || `${res.status} ${res.statusText}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return payload;
}
function radarKpi(label, value, foot) {
  return `<div class="radar-kpi-card"><div class="kpi-label">${escapeHtml(label)}</div><div class="radar-kpi-value num">${escapeHtml(value)}</div><div class="radar-kpi-foot">${escapeHtml(foot)}</div></div>`;
}
function radarEmpty(text) {
  return `<div class="radar-empty">${escapeHtml(text)}</div>`;
}
function applyLiveRadarGuestGuards() {
  const locked = currentUserRole === "guest";
  document.querySelectorAll(".radar-write-control,.voc-write-control").forEach(el => {
    el.style.display = locked ? "none" : "";
  });
}

function renderRadarResult(result) {
  latestEntryCRadar = result;
  latestRadarClusters = result.topology?.clusters || [];
  const receipt = result.cost_receipt || {};
  const topo = result.topology || {};
  document.getElementById("radar-cost-grid").innerHTML = [
    radarKpi("实测数据 API 费", radarFmtMoney(receipt.data_api_cost_usd), `${receipt.data_api_calls || 0} 次实测调用 · 生产等价 ${radarFmtMoney(receipt.production_equivalent_cost_usd)}`),
    radarKpi("估算 LLM Token 费", radarFmtMoney(receipt.estimated_llm_cost_usd), `${receipt.estimated_llm_tokens || 0} tokens · 与爬虫费分列`),
    radarKpi("两级漏斗省算力", `${receipt.multimodal_waste_saved_pct || 0}%`, `${result.scanned_ads || 0} 扫描 · ${result.winners?.length || 0} 常青深拆`),
    radarKpi("母片多剪杠杆", `${topo.multi_cut_leverage_ratio || 0}×`, `${topo.unique_mother_shoots || topo.unique_shoots || 0} 个母片簇`),
  ].join("");
  const providerPill = document.getElementById("radar-provider-pill");
  providerPill.textContent = `${result.provider_used || result.provider || "unknown"}${result.provider_fallback_reason ? " · fallback" : ""}`.toUpperCase();
  providerPill.className = `pill ${result.provider_used === "deterministic_replay" ? "blue" : "ok"}`;
  const status = document.getElementById("radar-scan-status");
  status.textContent = `${result.scanned_ads || 0} ADS · ${result.winners?.length || 0} EVERGREEN · ${result.persist?.persisted ? "PERSISTED" : "DECISION SUPPORT"}`;
  status.className = `pill ${result.persist?.persisted ? "ok" : "blue"}`;
  renderRadarTopology();
  renderRadarWinnerLists();
}

function renderRadarTopology() {
  const box = document.getElementById("radar-topology-box");
  if (!latestRadarClusters.length) {
    box.innerHTML = radarEmpty("尚无母片簇。执行一次雷达扫描后展示 6s / 15s / 30s 同源切条拓扑。");
    return;
  }
  const labels = { cut_6s_bumper: "6s", cut_15s_core: "15s", cut_30s_trust: "30s" };
  box.innerHTML = latestRadarClusters.slice(0, 9).map((cluster, idx) => `
    <div class="radar-mini-card">
      <div class="radar-mini-title"><span>${escapeHtml(cluster.brand)} · ${escapeHtml(cluster.mother_hook_stem)}</span><span class="pill blue">${escapeHtml(cluster.max_days_active)}d</span></div>
      <div class="radar-cut-strip">${Object.entries(labels).map(([key, label]) => `<span class="pill ${cluster.duration_matrix?.[key] ? "ok" : "warn"}">${label} × ${cluster.duration_matrix?.[key] || 0}</span>`).join("")}</div>
      <div class="radar-mini-meta">${escapeHtml(cluster.total_ad_instances)} instances · ${escapeHtml((cluster.aspect_coverage || []).join(" / "))}<br>${escapeHtml((cluster.member_ad_ids || []).join(" · "))}</div>
      <button class="btn-pill outline-blue sm" onclick="openRadarClusterDrawer(${idx})">查看母片簇证据</button>
    </div>`).join("");
}

function renderRadarWinnerLists() {
  const winners = latestEntryCRadar?.winners || [];
  const losers = latestEntryCRadar?.losers || [];
  document.getElementById("radar-winners-box").innerHTML = winners.length ? `<div class="radar-list">${winners.slice(0, 6).map(ad => `
    <div class="radar-row"><div class="radar-row-title"><span>${escapeHtml(ad.brand)} · ${escapeHtml(ad.ad_id)}</span><span class="pill ok">${escapeHtml(ad.days_active)}d</span></div><div class="radar-row-copy">${escapeHtml(ad.headline)}<br>${escapeHtml(ad.classification_16d?.pain_point_cluster || ad.classification_16d?.pain_cluster || "unclassified")} · 信息一致度 ${escapeHtml(humanizeCode(ad.landing_page_audit?.message_match || "UNKNOWN"))}</div></div>`).join("")}</div>` : radarEmpty("没有常青赢家进入 Stage 2。");
  document.getElementById("radar-losers-box").innerHTML = losers.length ? `<div class="radar-list">${losers.slice(0, 6).map(ad => `
    <div class="radar-row"><div class="radar-row-title"><span>${escapeHtml(ad.brand)} · ${escapeHtml(ad.ad_id)}</span><span class="pill warn">SKIPPED</span></div><div class="radar-row-copy">${escapeHtml(ad.headline)}<br>${escapeHtml(ad.reason)} · ${escapeHtml(ad.days_active)}d 即停，未烧多模态深拆算力</div></div>`).join("")}</div>` : radarEmpty("没有短命废片。");
}

async function runEntryCScanUI() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能执行外部扫描"); return; }
  const status = document.getElementById("radar-scan-status");
  status.textContent = "SCANNING · STAGE 1 METADATA";
  status.className = "pill warn";
  try {
    const payload = {
      competitor_domain_or_brand: document.getElementById("radar-target-input").value.trim() || "eufy.com",
      market: document.getElementById("radar-market-select").value,
      provider: document.getElementById("radar-provider-select").value,
      max_ads: Number(document.getElementById("radar-max-ads").value || 120),
      persist_winners: Boolean(document.getElementById("radar-persist")?.checked),
    };
    const result = await radarFetchJson("/api/v4/radar/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    renderRadarResult(result);
    showToast("Entry-C 两级漏斗扫描完成");
  } catch (err) {
    if (err && err.name === "AbortError") { status.textContent = "已取消本次扫描"; status.className = "pill"; showToast("已取消 Entry-C 扫描"); return; }
    status.textContent = `ERROR · ${radarErrorMessage(err).slice(0, 72)}`;
    status.className = "pill err";
    showToast(`雷达扫描失败：${radarErrorMessage(err)}`);
  }
}

async function refreshRadarSummary() {
  try {
    renderRadarResult(await radarFetchJson("/api/v4/radar/summary"));
  } catch (err) {
    document.getElementById("radar-cost-grid").innerHTML = radarEmpty(`无法加载雷达摘要：${radarErrorMessage(err)}`);
  }
}

function openRadarClusterDrawer(idx) {
  const cluster = latestRadarClusters[idx];
  if (!cluster) return;
  openDrawer(`${cluster.brand} 母片簇拓扑证据`, cluster.cluster_id, [
    ["存活峰值", `${cluster.max_days_active} 天`],
    ["广告实例", `${cluster.total_ad_instances} 条`],
    ["时长覆盖", (cluster.cut_coverage || []).join(" / ")],
    ["版位覆盖", (cluster.aspect_coverage || []).join(" / ")],
  ], cluster);
}

function openRadarProductionPackDrawer() {
  const pack = latestEntryCRadar?.counter_production_pack;
  if (!pack) { showToast("先执行或刷新一次 Entry-C 雷达"); return; }
  const lines = [
    `# 一次布景 · 三时长六版位编导交付单`,
    ``,
    `SKU: ${pack.sku_code} · Market: ${pack.market} · Competitor context: ${pack.competitor_context}`,
    ``,
    `## 布景与道具`,
    JSON.stringify(pack.production_brief?.single_set_props_and_lighting || pack.production_brief || {}, null, 2),
    ``,
    `## 三条同源剪辑`,
    ...(pack.cuts || []).map(cut => `### ${cut.cut_id} · ${cut.duration_sec}s\nHook: ${cut.hook_en}\nTimeline: ${JSON.stringify(cut.timeline || cut.beats || {}, null, 2)}\nCompliance: ${cut.compliance_audit?.verdict || cut.compliance_verdict?.verdict || cut.compliance?.verdict || "not blocked"}`),
  ].join("\n\n");
  openDrawer("一次布景 · 三时长六版位拍摄单", `${pack.sku_code} · ${pack.market} · 反商标贬损安全`, [
    ["三切条合规", pack.all_cuts_compliance_not_blocked ? "均未触发红线否决" : "需人工复核"],
    ["Hook 约束", "英文 ≤12 词 · 利益点 ≤2"],
    ["信任锚点", pack.trust_anchor?.anchor_type || pack.trust_anchor?.market_anchor || "NA/EU 分轨"],
  ], lines, true);
}

function renderVocResult(result) {
  latestCompetitorVoc = result;
  latestVocPacks = result.counter_packs || [];
  const summary = result.summary || {};
  document.getElementById("voc-summary-grid").innerHTML = [
    radarKpi("1–2 星差评", `${summary.negative_review_count || 0}`, `${summary.total_rows || 0} 行输入 · ${summary.competitor_count || 0} 个竞品`),
    radarKpi("PII 脱敏点", `${summary.pii_redaction_count || 0}`, "邮箱 / 电话 / @个人账号全部替换"),
    radarKpi("故障簇", `${Object.keys(summary.failure_cluster_counts || {}).length}`, (summary.sources || []).join(" · ") || "amazon / trustpilot / reddit"),
    radarKpi("库存改派", `${latestVocPacks.filter(x => x.inventory_rerouted).length}`, "首选 SKU 低于 90% 安全库存时自动改派"),
  ].join("");
  const source = document.getElementById("voc-source-pill");
  source.textContent = result.data_source_mode === "uploaded_csv" ? `UPLOADED · ${result.source_filename || "CSV"}` : "SAMPLE BASELINE";
  source.className = `pill ${result.data_source_mode === "uploaded_csv" ? "ok" : "blue"}`;
  renderVocQuotes();
  renderVocPacks();
}

function renderVocQuotes() {
  const rows = latestCompetitorVoc?.reviews || [];
  document.getElementById("voc-quotes-box").innerHTML = rows.length ? rows.slice(0, 8).map(row => `
    <div class="voc-quote-card"><div class="voc-quote-text">“${escapeHtml(row.verbatim_quote_20w)}”</div><div class="voc-quote-meta"><span class="pill warn">${escapeHtml(row.rating)}★</span><span class="pill blue">${escapeHtml(row.competitor)}</span><span class="pill">${escapeHtml(row.failure_cluster)}</span><span class="radar-mini-meta">${escapeHtml(row.market)} · ${escapeHtml(row.source)} · PII ×${escapeHtml(row.pii_redaction_count || 0)}</span></div></div>`).join("") : radarEmpty("暂无差评样本。上传 CSV 或加载内置样本。");
}

function renderVocPacks() {
  const box = document.getElementById("voc-packs-box");
  if (!latestVocPacks.length) { box.innerHTML = radarEmpty("尚无反击包。"); return; }
  box.innerHTML = latestVocPacks.slice(0, 6).map((pack, idx) => {
    const compliant = pack.compliance?.all_cuts_not_blocked;
    return `<div class="voc-pack-card">
      <div class="voc-pack-head"><div><div class="voc-pack-title">${escapeHtml(pack.failure_cluster)} · ${escapeHtml(pack.market)}</div><div class="radar-mini-meta">${escapeHtml(pack.competitor)} · ${escapeHtml(pack.review_count)} 条证据 · 推荐 ${escapeHtml(pack.recommended_testing_slot?.slot_id || "T20")}</div></div><span class="pill ${compliant ? "ok" : "err"}">${compliant ? "TRADEMARK SAFE" : "HUMAN REVIEW"}</span></div>
      <div class="voc-pack-facts"><div class="voc-fact">首选 ${escapeHtml(pack.primary_sku)} · 库存 ${escapeHtml(pack.primary_inventory_rate_pct)}%</div><div class="voc-fact">迎战 ${escapeHtml(pack.selected_sku)} · 库存 ${escapeHtml(pack.selected_inventory_rate_pct)}%</div><div class="voc-fact">${pack.inventory_rerouted ? `库存不足自动改派：${escapeHtml(pack.primary_sku)} → ${escapeHtml(pack.selected_sku)}` : "首选 SKU 通过 90% 库存锁"}</div><div class="voc-fact">Hook ≤12 词 · 反商标贬损 · 自动写入 Testing 20%</div></div>
      <div class="radar-row-copy">${escapeHtml(pack.amazon_objection_neutralizers?.step3_4_6s_proof_trust || "")}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;"><button class="btn-pill outline-blue sm" onclick="openVocPackDrawer(${idx})">查看三时长脚本 + Amazon 6–8s</button></div>
    </div>`;
  }).join("");
}

async function refreshVocSummary() {
  try { renderVocResult(await radarFetchJson("/api/v4/voc/summary")); }
  catch (err) { document.getElementById("voc-summary-grid").innerHTML = radarEmpty(`无法加载 VoC 摘要：${radarErrorMessage(err)}`); }
}
async function uploadVocCsvInput(event) {
  const file = event.target.files?.[0];
  if (file) await uploadVocCsvFile(file);
  event.target.value = "";
}
async function uploadVocCsvFile(file) {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能上传覆盖快照"); return; }
  if (!file.name.toLowerCase().endsWith(".csv")) { showToast("竞品差评文件必须是 .csv"); return; }
  const form = new FormData();
  form.append("file", file);
  try {
    const result = await radarFetchJson("/api/v4/voc/upload-csv", { method: "POST", body: form });
    renderVocResult(result);
    showToast("竞品差评 VoC 已解析并过闸");
  } catch (err) { showToast(`VoC 上传失败：${radarErrorMessage(err)}`); }
}
async function resetVocSnapshotUI() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能清除快照"); return; }
  try {
    await radarFetchJson("/api/v4/voc/reset", { method: "POST" });
    await refreshVocSummary();
    showToast("已清除上传快照，回退内置样本基线");
  } catch (err) { showToast(`清除失败：${radarErrorMessage(err)}`); }
}

function openVocPackDrawer(idx) {
  const pack = latestVocPacks[idx];
  if (!pack) return;
  const lines = [
    `# ${pack.failure_cluster} · ${pack.market} 反击包`,
    ``,
    `迎战 SKU: ${pack.selected_sku}${pack.inventory_rerouted ? `（由 ${pack.primary_sku} 库存改派）` : ""}`,
    ``,
    `## 脱敏原话证据`,
    ...(pack.verbatim_evidence || []).map(x => `- “${x}”`),
    ``,
    `## 三时长反击脚本`,
    JSON.stringify(pack.one_shoot_three_cuts_pack?.cuts || [], null, 2),
    ``,
    `## Amazon 6–8s 第 3/4 步异议消除`,
    JSON.stringify(pack.amazon_objection_neutralizers || {}, null, 2),
    ``,
    `## Amazon 6–8s 五槽位说服链`,
    JSON.stringify(pack.amazon_listing_persuasion?.bullets_5_slot || [], null, 2),
    ``,
    `## 合规裁决`,
    JSON.stringify(pack.compliance || {}, null, 2),
  ].join("\n");
  openDrawer(`${pack.competitor} 差评 VoC 反击包`, `${pack.failure_cluster} · ${pack.selected_sku} · ${pack.market}`, [
    ["库存改派", pack.inventory_rerouted ? `${pack.primary_sku} → ${pack.selected_sku}` : "未触发"],
    ["测试槽位", pack.recommended_testing_slot?.slot_id || "T20"],
    ["合规", pack.compliance?.all_cuts_not_blocked ? "未触发红线否决" : "需要人工复核"],
  ], lines, true);
}

async function openSkillProtocolDrawer() {
  try {
    const manifest = await radarFetchJson("/api/v4/skill-manifest");
    const base = window.location.origin;
    const runtimeContext = manifest.runtime_context || {};
    const lines = [
      `# 远程 Agent SKILL.md 一行挂载`,
      ``,
      `版本: ${manifest.protocol_version} · MCP 工具: ${manifest.mcp_tool_count} · 当前预设: ${runtimeContext.active_preset_name || runtimeContext.active_preset_id || "unknown"}`,
      ``,
      `## Cursor / Claude Code / Codex / SAGE 挂载指令`,
      ...Object.entries(manifest.one_line_connect_commands || {}).map(([id, cmd]) => `- ${id}: \`${String(cmd).replaceAll("<BASE_URL>", base)}\``),
      ``,
      `## 子工作流`,
      ...Object.entries(manifest.workflow_sop_urls || {}).map(([id, path]) => `- ${id}: ${base}${path}`),
      ``,
      `## 五步强制纪律`,
      `先查 L0 G2 与 Trigger Hub 冲突 → 再跑微美分两级竞品/差评雷达 → 严过库存毛利锁 → 必过 NA/EU 四道 P0 合规否决闸 → 写入 21 列 Action-Log。`,
    ].join("\n");
    openDrawer("远程 Agent SKILL.md 挂载协议", "Cursor · Claude Code · SAGE", [
      ["协议版本", manifest.protocol_version],
      ["MCP 工具", `${manifest.mcp_tool_count} 个`],
      ["鉴权", "Session Cookie 或 X-Skill-Token；禁止 URL token"],
    ], lines, true);
  } catch (err) { showToast(`SKILL.md 加载失败：${radarErrorMessage(err)}`); }
}

function copySkillMountCommand() {
  const command = `curl -H 'X-Skill-Token: <SKILL_DISCOVERY_TOKEN>' ${window.location.origin}/skills/momcozy-ad-growth/SKILL.md`;
  navigator.clipboard?.writeText(command);
  showToast("已复制 SKILL.md 挂载指令");
}

document.addEventListener("DOMContentLoaded", () => {
  const zone = document.getElementById("voc-dropzone");
  if (zone) {
    ["dragenter", "dragover"].forEach(evt => zone.addEventListener(evt, event => { event.preventDefault(); zone.classList.add("voc-drop-active"); }));
    ["dragleave", "drop"].forEach(evt => zone.addEventListener(evt, event => { event.preventDefault(); zone.classList.remove("voc-drop-active"); }));
    zone.addEventListener("drop", event => {
      const file = event.dataTransfer?.files?.[0];
      if (file) uploadVocCsvFile(file);
    });
  }
  setTimeout(() => {
    applyLiveRadarGuestGuards();
    if (document.getElementById("sub-03-radar")) refreshRadarSummary();
    if (document.getElementById("sub-03-voc")) refreshVocSummary();
  }, 900);
});
