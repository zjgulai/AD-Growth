// v4.8 Brand Guard + Competitor Aff intelligence panels.
function baHuman(v) { return typeof humanizeCode === "function" ? humanizeCode(v) : String(v || "").replace(/[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+/g, "业务状态"); }
let latestBrandIncidents = [];
let latestCompetitorAffSnapshot = null;
function baSourceLabel(mode, filename) {
  if (mode === "uploaded_csv") return `实测上传 · ${filename || "CSV"}`;
  if (mode === "live_provider") return "Live Provider 外采";
  if (mode === "deterministic_replay") return "确定性离线回放";
  if (mode === "blocked_before_provider_call") return "预算阻断 · 未调用 Provider";
  if (mode === "sample_builtin") return "内置样本基线（非生产实测）";
  return `未知证据模式 ${mode || "missing"} · 不得作为实测证据`;
}
function baIsNonEvidenceStatus(status) {
  const value = String(status || "").toUpperCase();
  return value === "FAILED" || value.startsWith("BLOCKED");
}
function baScanMeta(status) {
  const value = String(status || "UNKNOWN").toUpperCase();
  if (value === "OK") return { cls: "ok", text: "扫描成功", toast: "完成" };
  if (value === "PARTIAL_SUCCESS") return { cls: "warn", text: "部分成功；失败明细见 scan_errors", toast: "部分完成；请查看 scan_errors" };
  if (value === "FAILED") return { cls: "err", text: "扫描失败；样本/空结果不得作为实测证据", toast: "失败；样本行不得作为实测证据" };
  if (value.startsWith("BLOCKED")) return { cls: "err", text: "扫描被成本/预算闸门阻断；未产生证据", toast: "被阻断；未产生可用证据" };
  return { cls: "err", text: `未知扫描状态 ${value}`, toast: `返回未知状态 ${value}` };
}
function baScanStatusHtml(result) {
  const status = String(result.status || "UNKNOWN").toUpperCase();
  const meta = baScanMeta(status);
  const errors = (result.scan_errors || []).slice(0, 3).map(e => `${e.status || "ERROR"}${e.blocker ? `: ${e.blocker}` : ""}`).join("；");
  const suffix = baIsNonEvidenceStatus(status) ? " · 当前响应已按非证据处理" : "";
  const cr = result.cost_receipt || {};
  return `<div class="decision-card ${meta.cls}" data-scan-status="${escapeHtml(status)}" style="margin-bottom:14px;"><div class="decision-tag">扫描 ${escapeHtml(baHuman(status))}</div><div class="decision-body">${escapeHtml(meta.text + suffix)}<br/><span class="mono">scan_errors=${escapeHtml((result.scan_errors || []).length)}${errors ? " · " + escapeHtml(errors) : ""} · 预估 $${Number(cr.estimated_cost_usd || 0).toFixed(4)} / 实付 $${Number(cr.actual_cost_usd || 0).toFixed(4)}</span></div></div>`;
}
function baScanCompletionToast(label, result) {
  showToast(`${label}${baScanMeta(result?.status).toast}`);
}
function baMetric(label, value, foot = "") {
  return `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(label)}</div><div class="kpi-big num" style="font-size:28px;">${escapeHtml(value)}</div><div class="kpi-foot">${escapeHtml(foot)}</div></div>`;
}
function baVerdictClass(verdict) {
  if (String(verdict).startsWith("P0")) return "err";
  if (String(verdict).startsWith("P1")) return "warn";
  if (String(verdict).startsWith("P2")) return "blue";
  return "ok";
}
async function baFetchJson(url, options, label) {
  const resp = await fetch(url, options || {});
  return await readJsonOrToast(resp, label);
}
const BRAND_GUARD_PANEL_HTML = `
      <div class="tile-card omni-panel brand-aff-panel">
        <div class="tile-hd">
          <div><span class="tile-hd-title">品牌词违规竞价抓捕 (TM+)</span><span class="pill blue" id="brandguard-source-pill">样本基线</span></div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;"><span class="tile-hd-mono">联盟指纹优先 · SSRF 逐跳防护 · 证据 CSV</span><button class="btn-pill outline-blue sm" onclick="window.open('/api/v4/brand-guard/export-evidence-csv?workspace=' + encodeURIComponent(typeof workspaceSlot !== 'undefined' ? workspaceSlot : 'na_main'))" aria-label="导出品牌词执法取证 CSV">导出执法取证 CSV</button></div>
        </div>
        <div class="omni-controls" id="brandguard-write-controls">
          <select id="bg-market" title="市场" aria-label="Brand Guard 市场"><option>US</option><option>CA</option><option>GB</option><option>DE</option><option>FR</option></select>
          <input type="text" id="bg-keywords" aria-label="Brand Guard 关键词" placeholder="关键词，空=保护词矩阵" style="min-width:210px;" />
          <input type="number" id="bg-maxcost" aria-label="Brand Guard 单次成本上限美元" value="0" min="0" step="0.01" title="maxCost USD" style="width:105px;" />
          <select id="bg-provider" title="provider" aria-label="Brand Guard SERP provider"><option value="auto">auto</option><option value="litescrape">litescrape</option><option value="dataforseo">dataforseo</option><option value="monid">monid</option><option value="replay">replay</option></select>
          <button class="btn-pill outline-blue sm" onclick="scanBrandGuardUI()">扫描付费 SERP</button>
          <input type="file" id="bg-file" accept=".csv" aria-label="选择 Brand Guard SERP CSV" />
          <button class="btn-pill outline-blue sm" onclick="uploadBrandGuardCsv()">上传 SERP CSV</button>
          <a class="btn-pill outline-blue sm" href="/api/v4/brand-guard/sample-csv">下载样本</a>
          <button class="btn-pill outline-blue sm" onclick="resetBrandGuard()">恢复样本</button>
        </div>
        <div class="pill-row" id="brandguard-engine-lights" style="margin-bottom:10px;"></div>
        <div class="grid-4 omni-metric-grid" id="brandguard-kpis"></div>
        <div id="brandguard-coverage-box"></div>
        <div class="tile-card" style="margin-bottom:16px;">
          <div class="tile-hd" style="margin-bottom:10px;"><span class="tile-hd-title">单 URL 解包器</span><span class="tile-hd-mono">默认静态零网络</span></div>
          <div class="omni-controls" id="brandguard-uncloak-controls">
            <input type="url" id="bg-uncloak-url" aria-label="可疑广告跳转 URL" placeholder="https://可疑广告跳转链" style="min-width:280px;flex:1;" />
            <label style="font-size:12px;display:flex;gap:6px;align-items:center;"><input type="checkbox" id="bg-uncloak-network" /> 允许公网逐跳请求</label>
            <button class="btn-pill outline-blue sm" onclick="runBrandGuardUncloak()">解包并归因</button>
          </div>
          <div id="bg-uncloak-result"></div>
        </div>
        <div class="table-scroll"><table><thead><tr><th>关键词 / 市场 / 排名</th><th>裁决</th><th>Network + Publisher</th><th>最终/最内层域名</th><th>预估月漏损</th><th>操作</th></tr></thead><tbody id="brandguard-tbody"></tbody></table></div>
      </div>
`;
const COMPETITOR_AFF_PANEL_HTML = `
      <div class="tile-card omni-panel brand-aff-panel">
        <div class="tile-hd">
          <div><span class="tile-hd-title">站外竞对 Aff 布局与挖角雷达</span><span class="pill blue" id="compaff-source-pill">样本基线</span></div>
          <span class="tile-hd-mono">四层渠道 · A10/Levanta 信号 · 毛利安全佣金</span>
        </div>
        <div class="omni-controls" id="compaff-write-controls">
          <select id="ca-market" title="市场" aria-label="竞对 Aff 市场"><option>NA</option><option>EU</option></select>
          <input type="number" id="ca-maxcost" aria-label="竞对 Aff 单次成本上限美元" value="0" min="0" step="0.01" title="maxCost USD" style="width:105px;" />
          <button class="btn-pill outline-blue sm" onclick="scanCompetitorAffUI()">扫描竞对 Aff</button>
          <input type="file" id="ca-file" accept=".csv" aria-label="选择竞对 Aff 触点 CSV" />
          <button class="btn-pill outline-blue sm" onclick="uploadCompetitorAffCsv()">上传触点 CSV</button>
          <a class="btn-pill outline-blue sm" href="/api/v4/competitor-aff/sample-csv">下载样本</a>
          <button class="btn-pill outline-blue sm" onclick="resetCompetitorAff()">恢复样本</button>
        </div>
        <div class="pill-row" id="compaff-engine-lights" style="margin-bottom:10px;"></div>
        <div id="compaff-status-box"></div>
        <div id="compaff-signal-strip" style="margin-bottom:14px;"></div>
        <div class="grid-3 omni-metric-grid" id="compaff-cards"></div>
        <div class="tile-hd" style="margin:14px 0 10px;"><span class="tile-hd-title">Poaching Watchlist</span><span class="tile-hd-mono">库存改派 + 毛利底线 + 合规 Brief</span></div>
        <div class="table-scroll"><table><thead><tr><th>媒体/达人</th><th>渠道层</th><th>当前竞对</th><th>流量/播放</th><th>Momcozy 缺口</th><th>迎战 SKU</th><th>最高安全佣金</th><th>策略</th><th>操作</th></tr></thead><tbody id="compaff-tbody"></tbody></table></div>
      </div>
`;
function renderBrandAffPanelShells() {
  const bg = document.getElementById("brandguard-panel-mount");
  const ca = document.getElementById("compaff-panel-mount");
  if (bg && !bg.dataset.rendered) { bg.innerHTML = BRAND_GUARD_PANEL_HTML; bg.dataset.rendered = "true"; }
  if (ca && !ca.dataset.rendered) { ca.innerHTML = COMPETITOR_AFF_PANEL_HTML; ca.dataset.rendered = "true"; }
}
renderBrandAffPanelShells();
async function refreshBaEngineLights() {
  const mounts = ["brandguard-engine-lights", "compaff-engine-lights"].map(id => document.getElementById(id)).filter(Boolean); if (!mounts.length) return;
  try {
    const cred = await fetch("/api/v4/credentials").then(r => r.ok ? r.json() : null), rows = cred?.credentials || [], ready = k => rows.some(r => r.key_name === k && r.is_configured);
    const lamp = (ok, label) => `<span class="pill ${ok ? "ok" : ""}">${escapeHtml(label)} ${ok ? "已就绪" : "未配置"}</span>`;
    mounts.forEach(m => { m.innerHTML = [lamp(ready("MONID_API_KEY"), "Monid SERP"), lamp(ready("EXA_API_KEY"), "Exa 语义外链"), lamp(ready("TIKHUB_API_KEY"), "TikHub YouTube")].join(" "); });
  } catch (err) { mounts.forEach(m => { m.innerHTML = `<span class="pill">引擎状态待刷新</span>`; }); }
}
function renderBrandGuard(result) {
  if (!result) return;
  const nonEvidence = baIsNonEvidenceStatus(result.status);
  latestBrandIncidents = nonEvidence ? [] : (result.incidents || []);
  document.getElementById("brandguard-source-pill").textContent = baSourceLabel(result.data_source_mode, result.source_filename);
  const kpis = nonEvidence ? {} : (result.kpis || {});
  document.getElementById("brandguard-kpis").innerHTML = [
    baMetric("P0 内鬼联盟劫持", `${kpis.p0_affiliate_hijack_count || 0}`, "联盟指纹优先于官方白名单"),
    baMetric("预估月佣金漏损", `$${Number(kpis.est_monthly_commission_bleed_usd || 0).toLocaleString()}`, "heuristic prior · 非财务审计真值"),
    baMetric("P0 商标侵权 / 钓鱼", `${kpis.p0_tm_or_phishing_count || 0}`, "竞对 TM 文案 + copycat 域名"),
    baMetric("P2 合规竞品截流", `${kpis.p2_legal_conquest_count || 0}`, "买词合法但需监控"),
  ].join("");
  const coverage = result.paid_coverage || {};
  const incomplete = result.data_source_mode === "live_provider" && !coverage.is_complete_paid_serp_coverage;
  const coverageWarning = incomplete
    ? `<div class="decision-card warn" style="margin-bottom:14px;"><div class="decision-body">本次上游未返回付费广告位覆盖；以下结果不得视为完整付费 SERP 巡检。paid ${escapeHtml(coverage.paid_items || 0)} / rows ${escapeHtml(coverage.returned_serp_items || 0)}</div></div>`
    : "";
  document.getElementById("brandguard-coverage-box").innerHTML = baScanStatusHtml(result) + coverageWarning;
  document.getElementById("brandguard-tbody").innerHTML = latestBrandIncidents.map((row, idx) => {
    const fp = row.fingerprint || {};
    return `<tr>
      <td><strong>${escapeHtml(row.keyword || "")}</strong><br/><span class="mono">${escapeHtml(row.market || "")} · pos ${escapeHtml(row.position || "")}</span></td>
      <td><span class="pill ${baVerdictClass(row.verdict)}">${escapeHtml(baHuman(row.verdict || ""))}</span></td>
      <td>${fp.is_affiliate ? `<strong>${escapeHtml(fp.network || "")}</strong><br/><span class="mono">${escapeHtml(fp.publisher_id || fp.associate_tag || "unknown")}</span>` : `<span class="pill">无联盟指纹</span>`}</td>
      <td><span class="mono">${escapeHtml(row.final_domain || row.advertiser_domain || row.display_url || "")}</span></td>
      <td class="mono">$${Number(row.est_monthly_commission_bleed_usd || 0).toLocaleString()}</td>
      <td><button class="btn-pill outline-blue sm" onclick="openBrandIncidentDrawer(${idx})">证据抽屉</button></td>
    </tr>`;
  }).join("") || `<tr><td colspan="6">${nonEvidence ? "扫描未成功；响应中的样本/空结果已按非证据隐藏。" : "暂无品牌词违规证据。上传 SERP CSV 或执行付费 SERP 扫描。"}</td></tr>`;
}
async function refreshBrandGuard() {
  const box = document.getElementById("brandguard-tbody");
  if (!box) return;
  refreshBaEngineLights();
  try { renderBrandGuard(await baFetchJson("/api/v4/brand-guard/summary", null, "读取品牌词违规抓捕")); }
  catch (err) { box.innerHTML = `<tr><td colspan="6">无法加载 Brand Guard：${escapeHtml(err.message || err)}</td></tr>`; }
}
async function scanBrandGuardUI() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能执行品牌词扫描"); return; }
  const bgCost = parseFloat(document.getElementById("bg-maxcost")?.value || "0");
  const payload = {
    market: document.getElementById("bg-market")?.value || "US",
    keywords: document.getElementById("bg-keywords")?.value || "",
    max_cost_usd: Number.isFinite(bgCost) ? Math.max(0, bgCost) : 0,
    provider: document.getElementById("bg-provider")?.value || "auto",
    allow_network: false,
  };
  const result = await baFetchJson("/api/v4/brand-guard/scan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }, "执行品牌词扫描");
  if (result) { renderBrandGuard(result); baScanCompletionToast("品牌词扫描", result); }
}
async function uploadBrandGuardCsv() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能上传覆盖快照"); return; }
  const file = document.getElementById("bg-file")?.files?.[0];
  if (!file) { showToast("请先选择 SERP CSV"); return; }
  if (!file.name.toLowerCase().endsWith(".csv")) { showToast("品牌词证据文件必须是 .csv"); return; }
  const form = new FormData();
  form.append("file", file);
  const result = await baFetchJson("/api/v4/brand-guard/upload-csv", { method: "POST", body: form }, "上传品牌词 SERP CSV");
  if (result) { renderBrandGuard(result); showToast("品牌词 SERP 证据已解析"); }
}
async function resetBrandGuard() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能清除快照"); return; }
  const result = await baFetchJson("/api/v4/brand-guard/reset", { method: "POST" }, "清除 Brand Guard 快照");
  if (result) { await refreshBrandGuard(); showToast("已恢复 Brand Guard 样本"); }
}
function hopChainMarkdown(row) {
  const hops = row.uncloak_result?.hops || [];
  if (!hops.length) return "未执行联网多跳解包；当前证据来自静态嵌套链接剥离与广告目标 URL。";
  return hops.map((hop, idx) => `Hop ${idx + 1}: ${hop.url}\n  status=${hop.status || "-"} content_type=${hop.content_type || "-"} guard=${hop.guard_result || "-"} ${hop.block_reason ? `block=${hop.block_reason}` : ""}`).join("\n");
}
function openBrandIncidentDrawer(idx) {
  const row = latestBrandIncidents[idx];
  if (!row) return;
  const fp = row.fingerprint || {};
  const raw = [
    `# ${baHuman(row.verdict)}`,
    "",
    `## 跳转链`,
    hopChainMarkdown(row),
    "",
    `## 命中的联盟指纹`,
    JSON.stringify(fp, null, 2),
    "",
    `## 执法文书`,
    row.enforcement_document || "当前裁决不需要自动执法文书；人工复核后处理。",
    "",
    `## 原始 JSON`,
    JSON.stringify(row, null, 2),
  ].join("\n");
  openDrawer(`品牌词证据 ${row.evidence_id || idx + 1}`, `${row.keyword || ""} · ${row.market || ""} · ${row.final_domain || ""}`, [
    ["裁决", baHuman(row.verdict || "")], ["URL 证据级别", row.final_url_basis || "static_innermost_unverified"], ["Network", fp.network || "无"], ["Publisher ID", fp.publisher_id || fp.associate_tag || "unknown"], ["预估月漏损", `$${Number(row.est_monthly_commission_bleed_usd || 0).toLocaleString()}`],
  ], raw, true);
}
async function runBrandGuardUncloak() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，HTTP 解包端点仅 operator/admin 可用"); return; }
  const url = document.getElementById("bg-uncloak-url")?.value || "";
  const allowNetwork = Boolean(document.getElementById("bg-uncloak-network")?.checked);
  const result = await baFetchJson("/api/v4/brand-guard/uncloak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url, allow_network: allowNetwork, max_hops: 8 }) }, "解包可疑广告 URL");
  if (!result) return;
  const fp = result.fingerprint || {};
  document.getElementById("bg-uncloak-result").innerHTML = `<div class="decision-card ${fp.is_affiliate ? "err" : "ok"}" style="margin-top:12px;">
    <div class="decision-tag">${escapeHtml(baHuman(fp.network || "无联盟指纹"))}</div>
    <div class="decision-body">最终域名 <strong>${escapeHtml(result.final_domain || "")}</strong> · hops ${escapeHtml(result.hop_count || 0)} · network_used=${escapeHtml(result.network_used)} · evidence=${escapeHtml(result.final_url_basis || "static_innermost_unverified")}<br/><span class="mono">${escapeHtml(result.final_url || "")}</span></div>
  </div>`;
}
function openCompAffSignalDrawer(idx) {
  const sig = (latestCompetitorAffSnapshot?.signals || [])[idx];
  if (!sig) return;
  const thresholds = {
    AMAZON_OFFSITE_A10_BLITZ: "竞对联盟链中 Amazon attribution/listing 占比 >= 40%",
    HIGH_COMMISSION_CREATOR_LOCK: "佣金 >= 15% 或专属折扣 >= 20%",
    EDITORIAL_AUTHORITY_GAP: "流量 >= 50,000 的权威榜单收录竞对 Top 3，且 Momcozy 未收录或落后超过 2 位",
    DEAL_SITE_INVENTORY_DUMP: "Deal/券站出现 >= 25% OFF",
  };
  const threshold = thresholds[sig.signal_type] || "未登记的自定义信号阈值";
  const raw = JSON.stringify({ signal_type: sig.signal_type, competitor: sig.competitor, threshold, evidence: sig.evidence || {} }, null, 2);
  openDrawer(`竞对异动信号 ${sig.signal_type || ""}`, `${sig.competitor || ""} · 站外 Aff 触点证据`, [
    ["触发阈值", threshold], ["证据对象", JSON.stringify(sig.evidence || {})], ["处理动作", "优先进入 Poaching Watchlist；不得把本信号当作 Momcozy 商标执法证据"],
  ], raw, true);
}
function baPoachStrategyCell(row) {
  const plan = row.poach_plan || {};
  if (plan.status === "BLOCKED_COMPLIANCE_VETO" || plan.compliance_gate?.verdict === "BLOCKED_VETO") return `<span class="pill err">BLOCKED_COMPLIANCE_VETO</span>`;
  return `<span class="pill ${row.strategy === "POACH_FEASIBLE_OUTBID" ? "ok" : "warn"}">${escapeHtml(baHuman(row.strategy || ""))}</span>`;
}
function renderCompetitorAff(result) {
  if (!result) return;
  const nonEvidence = baIsNonEvidenceStatus(result.status);
  const signals = nonEvidence ? [] : (result.signals || []);
  const competitors = nonEvidence ? {} : (result.competitors || {});
  const rows = nonEvidence ? [] : (result.watchlist || []);
  latestCompetitorAffSnapshot = { ...result, signals, competitors, watchlist: rows };
  document.getElementById("compaff-source-pill").textContent = baSourceLabel(result.data_source_mode, result.source_filename);
  document.getElementById("compaff-status-box").innerHTML = baScanStatusHtml(result);
  const signalLabels = {
    AMAZON_OFFSITE_A10_BLITZ: "A10 冲榜", HIGH_COMMISSION_CREATOR_LOCK: "高佣锁客",
    EDITORIAL_AUTHORITY_GAP: "权威榜单缺口", DEAL_SITE_INVENTORY_DUMP: "Deal 清库",
  };
  document.getElementById("compaff-signal-strip").innerHTML = nonEvidence
    ? `<span class="pill err">扫描未成功；信号与竞对卡片已按非证据隐藏</span>`
    : signals.length
    ? signals.map((sig, sigIdx) => `<span class="pill warn compaff-signal" role="button" tabindex="0" title="${escapeHtml(JSON.stringify(sig.evidence || {}))}" onclick="openCompAffSignalDrawer(${sigIdx})" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openCompAffSignalDrawer(${sigIdx})}">${escapeHtml(sig.competitor)} · ${escapeHtml(signalLabels[sig.signal_type] || sig.signal_type)}</span>`).join(" ")
    : `<span class="pill ok">未检测到 4 类战略异动信号</span>`;
  document.getElementById("compaff-cards").innerHTML = Object.values(competitors).map(comp => `
    <div class="kpi-tile">
      <div class="kpi-label">${escapeHtml(comp.competitor)}</div>
      <div class="kpi-big num" style="font-size:26px;">${Number(comp.amazon_attribution_share_pct || 0).toFixed(1)}%</div>
      <div class="kpi-foot">Amazon attribution · 联盟链 ${escapeHtml(comp.affiliate_links_total || 0)} 条</div>
      <div class="kpi-foot">网络：${escapeHtml(Object.keys(comp.networks || {}).slice(0, 3).join(" / ") || "unattributed")}</div>
      <div class="kpi-foot">渠道：${escapeHtml(Object.entries(comp.channel_distribution || {}).map(([k, v]) => `${k}×${v}`).join(" · "))}</div>
    </div>`).join("") || `<div class="radar-empty">暂无竞对 Aff 触点。</div>`;
  document.getElementById("compaff-tbody").innerHTML = rows.map((row, idx) => `
    <tr>
      <td><strong>${escapeHtml(row.publisher_name || row.publisher_domain_or_channel || "")}</strong><br/><span class="mono">${escapeHtml(row.publisher_domain_or_channel || "")}</span></td>
      <td><span class="pill blue">${escapeHtml(baHuman(row.channel_type || ""))}</span></td>
      <td>${escapeHtml(row.competitor || "")}</td>
      <td class="mono">${Number(row.monthly_traffic_or_views || 0).toLocaleString()}</td>
      <td>${row.momcozy_present ? `Momcozy #${escapeHtml(row.momcozy_rank || 0)} 落后` : "Momcozy 未收录"}</td>
      <td><strong>${escapeHtml(row.selected_sku || "")}</strong></td>
      <td class="mono">${escapeHtml(row.max_safe_commission_pct || 0)}%</td>
      <td>${baPoachStrategyCell(row)}</td>
      <td><button class="btn-pill outline-blue sm" onclick="openPoachPlanDrawer(${idx})">挖角方案</button></td>
    </tr>`).join("") || `<tr><td colspan="9">${nonEvidence ? "扫描未成功；响应中的样本/空结果已按非证据隐藏。" : "暂无高价值挖角靶点。上传触点 CSV 或执行竞对 Aff 扫描。"}</td></tr>`;
}
async function refreshCompetitorAff() {
  const box = document.getElementById("compaff-tbody");
  if (!box) return;
  refreshBaEngineLights();
  try { renderCompetitorAff(await baFetchJson("/api/v4/competitor-aff/summary", null, "读取竞对 Aff 布局")); }
  catch (err) { box.innerHTML = `<tr><td colspan="9">无法加载竞对 Aff：${escapeHtml(err.message || err)}</td></tr>`; }
}
async function scanCompetitorAffUI() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能执行竞对 Aff 扫描"); return; }
  const caCost = parseFloat(document.getElementById("ca-maxcost")?.value || "0");
  const payload = { market: document.getElementById("ca-market")?.value || "NA", max_cost_usd: Number.isFinite(caCost) ? Math.max(0, caCost) : 0, include_monid_zero_cost: true, include_serp: true, refresh: true };
  const result = await baFetchJson("/api/v4/competitor-aff/scan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }, "执行竞对 Aff 扫描");
  if (result) { renderCompetitorAff(result); baScanCompletionToast("竞对 Aff 扫描", result); }
}
async function uploadCompetitorAffCsv() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能上传覆盖快照"); return; }
  const file = document.getElementById("ca-file")?.files?.[0];
  if (!file) { showToast("请先选择竞对 Aff CSV"); return; }
  if (!file.name.toLowerCase().endsWith(".csv")) { showToast("竞对 Aff 文件必须是 .csv"); return; }
  const form = new FormData();
  form.append("file", file);
  const result = await baFetchJson("/api/v4/competitor-aff/upload-csv", { method: "POST", body: form }, "上传竞对 Aff CSV");
  if (result) { renderCompetitorAff(result); showToast("竞对 Aff 触点已解析"); }
}
async function resetCompetitorAff() {
  if (currentUserRole === "guest") { showToast("guest 为只读角色，不能清除快照"); return; }
  const result = await baFetchJson("/api/v4/competitor-aff/reset", { method: "POST" }, "清除竞对 Aff 快照");
  if (result) { await refreshCompetitorAff(); showToast("已恢复竞对 Aff 样本"); }
}
function openPoachPlanDrawer(idx) {
  const row = (latestCompetitorAffSnapshot?.watchlist || [])[idx];
  const plan = row?.poach_plan;
  if (!row || !plan) return;
  const finance = plan.finance || {}, inventory = plan.inventory || {};
  const target = row.publisher_name || row.publisher_domain_or_channel;
  if (plan.status === "BLOCKED_COMPLIANCE_VETO" || plan.compliance_gate?.verdict === "BLOCKED_VETO") {
    const gates = plan.compliance_gate?.blocking_gates || plan.compliance_gate?.blocked_gates || [];
    const reason = plan.compliance_block_reason || `P0 compliance veto in ${gates.join(", ") || "unknown gate"}`;
    openDrawer(`${row.competitor} Aff 挖角方案 · 合规阻断`, `${target} · ${row.channel_type}`, [["合规状态", baHuman("BLOCKED_COMPLIANCE_VETO")], ["阻断原因", reason], ["处理动作", "禁止复制/外发 BD Brief；重写目标触点并人工复审"]], `# 合规 veto 阻断\n\n${reason}\n\nBD Brief 已移除；禁止复制、外发或绕过人工合规复审。`, true, { allowCopy: false });
    return;
  }
  const raw = [
    `# ${target} 挖角方案`, "",
    `## 财务账本\nVAT stripped GM: ${finance.vat_stripped_gm_pct}% · refund: ${finance.refund_rate_pct}% · effective GM: ${finance.effective_gm_pct}%\n20% net contribution floor + fan discount ${finance.planned_fan_discount_pct}% ×0.6 -> raw capacity ${finance.raw_capacity_pct}%\nmargin_floor_passed=${finance.margin_floor_passed} · max_safe_commission=${finance.max_safe_commission_pct}%`, "",
    `## 库存账本\nprimary=${plan.primary_sku} ${inventory.primary_inventory_rate_pct}% · selected=${plan.selected_sku} ${inventory.selected_inventory_rate_pct}% · rerouted=${inventory.inventory_rerouted}`, "",
    `## NA/EU BD 建联信\n${plan.bd_brief_en || ""}\n\n${plan.bd_brief_zh || ""}`, "",
    `## 合规闸\n${JSON.stringify(plan.compliance_gate || {}, null, 2)}`,
  ].join("\n");
  openDrawer(`${row.competitor} Aff 挖角方案`, `${target} · ${row.channel_type}`, [["迎战 SKU", plan.selected_sku || ""], ["最高安全佣金", `${finance.max_safe_commission_pct || 0}%`], ["策略", plan.strategy || ""], ["库存改派", inventory.inventory_rerouted ? `${plan.primary_sku} → ${plan.selected_sku}` : "未触发"]], raw, true);
}
function applyBrandAffGuestGuards() {
  if (currentUserRole !== "guest") return;
  ["brandguard-write-controls", "brandguard-uncloak-controls", "compaff-write-controls"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = "none";
  });
}
setTimeout(() => { applyBrandAffGuestGuards(); refreshBaEngineLights(); }, 780);
