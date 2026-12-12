/* /tools standalone registry: filters, live cost comparison, inspect drawer with copyable connect snippets */
let toolsCatalog = null;
let toolsFilter = { scenario: "all", tier: "all", keyword: "" };

function escapeHtml(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function setToolsTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("ad_growth_theme", theme);
  document.getElementById("theme-light")?.classList.toggle("active", theme === "light");
  document.getElementById("theme-dark")?.classList.toggle("active", theme === "dark");
}

async function bootToolsPage() {
  setToolsTheme(localStorage.getItem("ad_growth_theme") || "light");
  try {
    const me = await fetch("/api/auth/me").then(r => r.ok ? r.json() : null);
    if (me && me.role) {
      const badge = document.getElementById("tools-role-badge");
      badge.textContent = me.role;
      badge.style.display = "";
    }
  } catch (err) { /* role badge optional */ }
  toolsCatalog = await fetch("/api/v4/data-hub/catalog").then(r => r.json());
  renderScenarioFilter();
  renderToolsGallery();
  recalcCostComparison();
}

function renderScenarioFilter() {
  const seg = document.getElementById("filter-scenario");
  const labels = toolsCatalog.scenario_categories || {};
  seg.innerHTML = `<button class="seg-item active" onclick="setToolsFilter('scenario','all',this)">全部</button>` +
    Object.entries(labels).map(([key, label]) =>
      `<button class="seg-item" onclick="setToolsFilter('scenario','${key}',this)">${escapeHtml(label)}</button>`).join("");
}

function setToolsFilter(kind, value, btn) {
  toolsFilter[kind] = value;
  const seg = btn.parentElement;
  seg.querySelectorAll(".seg-item").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  renderToolsGallery();
}

function priceLabel(c) {
  if (c.tier === "free_zero") return "$0.00 · 免费额度";
  if (c.tier === "subscription") return `$${c.monthly_cost_usd}/mo · 月租`;
  if (c.pricing_model === "PER_RESULT") return `$${c.per_result_cost_usd}/result`;
  return `$${(c.base_cost_usd || 0).toFixed(5)}/call`;
}

function renderToolsGallery() {
  const kw = (document.getElementById("filter-keyword")?.value || "").trim().toLowerCase();
  const grid = document.getElementById("conn-grid");
  const rows = (toolsCatalog.connectors || []).filter(c => {
    if (toolsFilter.scenario !== "all" && c.scenario !== toolsFilter.scenario) return false;
    if (toolsFilter.tier !== "all" && c.tier !== toolsFilter.tier) return false;
    if (kw && !`${c.name} ${c.provider} ${c.connector_id} ${(c.protocols || []).join(" ")}`.toLowerCase().includes(kw)) return false;
    return true;
  });
  grid.innerHTML = rows.map(c => {
    const trap = c.price_trap_warning;
    const pills = [
      `<span class="pill blue">${escapeHtml(c.scenario_label || c.scenario)}</span>`,
      c.quota_pool_key ? `<span class="pill">共享池 ${c.free_quota_daily}/d</span>` : "",
      c.is_configured ? `<span class="pill ok">就绪</span>` : `<span class="pill">未配钥</span>`,
      trap ? `<span class="pill err">价格陷阱</span>` : "",
    ].filter(Boolean).join("");
    return `<div class="conn-card${trap ? " trap" : ""}">
      <div class="pill-row">${pills}</div>
      <div class="conn-name">${escapeHtml(c.name)}</div>
      <div class="conn-price">${escapeHtml(priceLabel(c))} · ${escapeHtml(c.pricing_model)} · rank ${c.recommended_waterfall_rank}</div>
      <div class="conn-tip">${escapeHtml(c.anti_burn_tip || "")}</div>
      <div class="conn-foot">
        <span style="font-size:11px;color:var(--ink-muted);" class="mono">${escapeHtml(c.access_path)}${c.typical_latency_p50_ms ? ` · p50 ${(c.typical_latency_p50_ms / 1000).toFixed(0)}s` : ""}</span>
        <button class="btn-pill outline-blue sm" onclick="openInspectDrawer('${c.connector_id}')">Inspect &amp; 接入代码</button>
      </div>
    </div>`;
  }).join("") || '<div style="font-size:13px;color:var(--ink-muted);">无匹配连接器</div>';
}

async function recalcCostComparison() {
  const payload = {
    ads_count: +document.getElementById("s-ads").value,
    lp_pages: +document.getElementById("s-lp").value,
    yt_videos: +document.getElementById("s-yt").value,
    reddit_threads: 15,
    amazon_reviews: +document.getElementById("s-rv").value,
  };
  document.getElementById("v-ads").textContent = payload.ads_count;
  document.getElementById("v-lp").textContent = payload.lp_pages;
  document.getElementById("v-yt").textContent = payload.yt_videos;
  document.getElementById("v-rv").textContent = payload.amazon_reviews;
  const data = await fetch("/api/v4/data-hub/calculate-cost", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  }).then(r => r.json());
  const wf = data.ad_growth_waterfall_optimal || {};
  const out = document.getElementById("calc-out");
  out.innerHTML = [
    { title: "传统月租 SaaS 组合", price: `$${data.traditional_saas_bundle_monthly_usd}/mo`, note: "Foreplay+Ahrefs+Firecrawl+评论 SaaS;买工具而不是买结果" },
    { title: "盲选高价陷阱 Agent", price: `$${data.naive_agent_trap_cost_usd}`, note: "AI 结构化提取器 $0.324/页 为代表;官方基准测试中 Agent 曾两次烧 $24.62", tone: "err" },
    { title: "AD-Growth 瀑布流", price: `$${wf.total_cost_usd}`, note: `数据 API $${wf.data_api_cost_usd} + 宿主 LLM 读数约 $${wf.estimated_host_llm_cost_usd};省 ${data.savings_vs_saas_pct}% vs SaaS`, tone: "ok" },
  ].map(x => `<div class="tile-card">
      <div class="kpi-label">${escapeHtml(x.title)}</div>
      <div class="calc-price">${escapeHtml(x.price)}</div>
      <div class="calc-note">${escapeHtml(x.note)}</div>
    </div>`).join("") +
    `<div style="grid-column:1/-1;font-size:11.5px;color:var(--ink-muted);">${escapeHtml(wf.llm_cost_note || "")}</div>`;
}

async function openInspectDrawer(connectorId) {
  const bg = document.getElementById("inspect-drawer-bg");
  const body = document.getElementById("inspect-body");
  document.getElementById("inspect-title").textContent = "Inspect & 接入代码";
  body.innerHTML = '<div style="color:var(--ink-muted);font-size:12.5px;">$0 dry-run 询价中…</div>';
  bg.classList.add("open");
  const data = await fetch("/api/v4/data-hub/inspect", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ connector_id: connectorId, planned_calls: 20, expected_results_per_call: 20 }),
  }).then(r => r.json());
  if (data.detail) { body.innerHTML = `<div>${escapeHtml(data.detail)}</div>`; return; }
  const c = data.connector || {};
  const verdictTone = data.verdict && data.verdict.startsWith("ALLOW") ? "ok" : data.verdict === "WARN_PRICE_TRAP" ? "warn" : "err";
  const snippet = c.mcp_or_cli_snippet || `# 连接器 ${c.connector_id}\n# MCP 工具调用:\nexecute_budget_guarded_data_collection(scenario="${c.scenario}", target_query="<你的采集目标>", max_cost_usd=0.0)`;
  const mcpJson = JSON.stringify({ tool: "execute_budget_guarded_data_collection", args: { scenario: c.scenario, target_query: "<target>", max_cost_usd: 0 } }, null, 2);
  body.innerHTML = `
    <div class="pill-row" style="margin-bottom:12px;"><span class="pill ${verdictTone}">${escapeHtml(data.verdict || "")}</span><span class="pill blue">${escapeHtml(c.pricing_model || "")}</span></div>
    <div style="font-size:12.5px;color:var(--ink-secondary);margin-bottom:12px;">${escapeHtml(data.verdict_notes || "")}</div>
    <div class="kv-line"><b>20 次调用估价</b><span class="mono">$${data.estimated_data_api_cost_usd}</span></div>
    <div class="kv-line"><b>对同场景最低价倍率</b><span class="mono">${data.price_trap_ratio_vs_cheapest}x${data.price_trap_ratio_vs_cheapest >= 8 ? " · WARN_PRICE_TRAP" : ""}</span></div>
    <div class="kv-line"><b>共享池用量 (1h/24h/global)</b><span class="mono">${data.pool_state.pool_hourly_used}/${data.pool_state.pool_daily_used}/${data.pool_state.sft_global_daily_used}</span></div>
    <div class="kv-line"><b>接入路径</b><span class="mono">${escapeHtml(c.access_path || "")}${c.env_key_name ? ` · env ${escapeHtml(c.env_key_name)}` : " · 内置"}</span></div>
    <h4 style="margin:16px 0 4px;font-size:13px;">CLI / cURL 接入片段</h4>
    <div class="snippet-block" id="snip-cli">${escapeHtml(snippet)}</div>
    <button class="btn-pill sm" onclick="copySnippet('snip-cli')">复制 CLI 片段</button>
    <h4 style="margin:16px 0 4px;font-size:13px;">MCP 工具调用 JSON</h4>
    <div class="snippet-block" id="snip-mcp">${escapeHtml(mcpJson)}</div>
    <button class="btn-pill sm" onclick="copySnippet('snip-mcp')">复制 MCP JSON</button>
    <div style="margin-top:16px;font-size:11.5px;color:var(--ink-muted);">Inspect 全程 $0;真实执行受 maxCost 硬锁与单/日熔断保护,4xx/5xx 或空结果零扣费。</div>`;
}

function copySnippet(id) {
  const text = document.getElementById(id)?.textContent || "";
  navigator.clipboard?.writeText(text);
}

function closeInspectDrawer() {
  document.getElementById("inspect-drawer-bg").classList.remove("open");
}

bootToolsPage();
