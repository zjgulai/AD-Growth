/* /tools standalone registry: filters, live cost comparison, credential vault, EU fanout inspect drawer */
let toolsCatalog = null;
let toolsCredentials = {};
let toolsUserRole = "guest";
let toolsOpenConnectorId = "";
let toolsEuCountries = ["DE"];
let toolsFilter = { scenario: "all", tier: "all", protocol: "all", readiness: "all", keyword: "" };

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
    toolsUserRole = me && me.user && me.user.role ? me.user.role : "guest";
    const badge = document.getElementById("tools-role-badge");
    if (me && me.user && me.user.role) {
      badge.textContent = toolsUserRole;
      badge.style.display = "";
    }
  } catch (err) { toolsUserRole = "guest"; }
  await refreshToolsData();
}

async function refreshToolsData() {
  try {
    const [catalog, credentials] = await Promise.all([
      fetch("/api/v4/data-hub/catalog").then(r => r.ok ? r.json() : Promise.reject(new Error(`catalog HTTP ${r.status}`))),
      fetch("/api/v4/credentials").then(r => r.ok ? r.json() : Promise.reject(new Error(`credentials HTTP ${r.status}`))),
    ]);
    toolsCatalog = catalog;
    toolsCredentials = Object.fromEntries((credentials.credentials || []).map(row => [row.key_name, row]));
    renderToolsPolicyStrip(catalog);
    renderToolsVault(credentials);
    const badge = document.getElementById("tools-role-badge");
    if (badge && badge.style.display !== "none") badge.textContent = `${toolsUserRole} · Keys ${credentials.configured_count || 0}/${credentials.total_count || 9}`;
    renderScenarioFilter();
    renderToolsGallery();
    await recalcCostComparison();
  } catch (err) {
    const grid = document.getElementById("conn-grid");
    if (grid) grid.innerHTML = `<div class="empty-note">数据工具目录读取失败:${escapeHtml(err.message)}</div>`;
  }
}

function renderScenarioFilter() {
  const seg = document.getElementById("filter-scenario");
  const labels = toolsCatalog.scenario_categories || {};
  const items = [["all", "全部"], ...Object.entries(labels)];
  seg.innerHTML = items.map(([key, label]) =>
    `<button class="seg-item${toolsFilter.scenario === key ? " active" : ""}" onclick="setToolsFilter('scenario','${key}',this)">${escapeHtml(label)}</button>`).join("");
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

function sourcePill(c) {
  if (c.config_source === "web_vault") return '<span class="pill ok">Web保险箱</span>';
  if (c.config_source === "env") return '<span class="pill warn">.env</span>';
  if (c.config_source === "builtin_free") return '<span class="pill blue">内置$0</span>';
  return c.is_configured ? '<span class="pill ok">就绪</span>' : '<span class="pill">未配钥</span>';
}

function connectorProtocols(c) {
  const surfaces = new Set(c.protocols || []);
  surfaces.add("REST");
  surfaces.add("MCP");
  surfaces.add("SKILL.md");
  if (c.mcp_or_cli_snippet) surfaces.add("CLI");
  return [...surfaces];
}

function renderToolsGallery() {
  const kw = (document.getElementById("filter-keyword")?.value || "").trim().toLowerCase();
  const grid = document.getElementById("conn-grid");
  const rows = (toolsCatalog.connectors || []).filter(c => {
    const protocols = connectorProtocols(c);
    if (toolsFilter.scenario !== "all" && c.scenario !== toolsFilter.scenario) return false;
    if (toolsFilter.tier !== "all" && c.tier !== toolsFilter.tier) return false;
    if (toolsFilter.protocol !== "all" && !protocols.includes(toolsFilter.protocol)) return false;
    if (toolsFilter.readiness === "ready" && !c.is_configured) return false;
    if (toolsFilter.readiness === "unconfigured" && c.is_configured) return false;
    if (kw && !`${c.name} ${c.provider} ${c.connector_id} ${protocols.join(" ")}`.toLowerCase().includes(kw)) return false;
    return true;
  });
  grid.innerHTML = rows.map(c => {
    const trap = c.price_trap_warning;
    const pills = [
      `<span class="pill blue">${escapeHtml(c.scenario_label || c.scenario)}</span>`,
      c.quota_pool_key ? `<span class="pill">共享池 ${c.free_quota_daily}/d</span>` : "",
      sourcePill(c),
      trap ? `<span class="pill err">价格陷阱</span>` : "",
    ].filter(Boolean).join("");
    return `<div class="conn-card${trap ? " trap" : ""}">
      <div class="pill-row">${pills}</div>
      <div class="conn-name">${escapeHtml(c.name)}</div>
      <div class="conn-price">${escapeHtml(priceLabel(c))} · ${escapeHtml(c.pricing_model)} · rank ${c.recommended_waterfall_rank}</div>
      <div class="conn-tip">${escapeHtml(c.anti_burn_tip || "")}</div>
      <div class="conn-foot">
        <span class="conn-foot-meta mono">${escapeHtml(c.access_path)}${c.typical_latency_p50_ms ? ` · p50 ${(c.typical_latency_p50_ms / 1000).toFixed(0)}s` : ""}</span>
        <button class="btn-pill outline-blue sm" onclick="openInspectDrawer('${c.connector_id}')">Inspect &amp; 接入代码</button>
      </div>
    </div>`;
  }).join("") || '<div class="empty-note">无匹配连接器</div>';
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
    { title: "盲选高价陷阱 Agent", price: `$${data.naive_agent_trap_cost_usd}`, note: "AI 结构化提取器 $0.324/页 为代表;官方基准测试中 Agent 曾两次烧 $24.62" },
    { title: "AD-Growth 瀑布流", price: `$${wf.total_cost_usd}`, note: `数据 API $${wf.data_api_cost_usd} + 宿主 LLM 读数约 $${wf.estimated_host_llm_cost_usd};省 ${data.savings_vs_saas_pct}% vs SaaS` },
  ].map(x => `<div class="tile-card">
      <div class="kpi-label">${escapeHtml(x.title)}</div>
      <div class="calc-price">${escapeHtml(x.price)}</div>
      <div class="calc-note">${escapeHtml(x.note)}</div>
    </div>`).join("") +
    `<div class="calc-footnote">${escapeHtml(wf.llm_cost_note || "")}</div>`;
}

function vaultStatus(row) {
  if (row.is_configured && row.source === "web_vault") return { text: "已就绪(Web保险箱)", pill: "ok", dot: "ready" };
  if (row.is_configured && row.source === "env") return { text: "已就绪(.env)", pill: "warn", dot: "env" };
  return { text: "未配置", pill: "", dot: "" };
}

function renderToolsVault(credentials) {
  const grid = document.getElementById("tools-vault-grid");
  if (!grid) return;
  const count = document.getElementById("tools-vault-count");
  if (count) count.textContent = `${credentials.configured_count || 0}/${credentials.total_count || 9} 已就绪`;
  grid.innerHTML = (credentials.credentials || []).map(row => renderCredentialCard(row.key_name, "tools-vault-key-")).join("");
}

function renderCredentialCard(key, inputPrefix = "tools-key-") {
  const row = toolsCredentials[key];
  if (!row) return `<div class="vault-note" style="margin-top:14px;">${escapeHtml(key)} 不属于 9 个 Web 保险箱供应商。</div>`;
  const st = vaultStatus(row);
  const verify = row.last_verify_status ? `<span class="pill ${row.last_verify_status === "VERIFIED_OK" ? "ok" : "warn"}">${escapeHtml(typeof humanizeCode === "function" ? humanizeCode(row.last_verify_status) : row.last_verify_status)}</span>` : "";
  const verifyHint = key === "EXA_API_KEY" ? `<div class="vault-note">Exa 验活默认仅本地格式校验（0 HTTP/0 费用）；付费探针需管理员开启充值钱包后显式触发。</div>` : "";
  const masked = row.masked_preview ? `<span class="mono">${escapeHtml(row.masked_preview)}</span>` : "";
  const editor = toolsUserRole === "admin" ? `
    <input class="vault-input" id="${inputPrefix}${key}" type="password" autocomplete="new-password" placeholder="粘贴 ${escapeHtml(key)}，保存后不回显" />
    <div class="vault-actions">
      <button class="btn-pill primary sm" onclick="saveToolsCredential('${key}','${inputPrefix}')">加密保存</button>
      <button class="btn-pill outline-blue sm" onclick="verifyToolsCredential('${key}')">一键验活</button>
      <button class="btn-pill sm" onclick="clearToolsCredential('${key}')">清除回退</button>
    </div>` : `<div class="vault-note">当前角色只读；无任何掩码密钥下发。</div>`;
  return `<div class="vault-card" style="margin:14px 0;background:var(--canvas);">
    <div class="vault-card-hd">
      <div><div class="vault-name">密钥保险箱 · ${escapeHtml(row.name)}</div><div class="vault-key">${escapeHtml(key)}</div></div>
      <span class="vault-status"><span class="vault-status-dot ${st.dot}"></span>${st.text}</span>
    </div>
    <div class="vault-meta"><span class="pill blue">${escapeHtml(row.tier)}</span><span class="pill ${st.pill}">${st.text}</span>${masked}${verify}</div>
    <div class="vault-benefit">${escapeHtml(row.free_benefit || "")}</div>
    ${verifyHint}
    ${row.apply_url ? `<a class="vault-link" href="${escapeHtml(row.apply_url)}" target="_blank" rel="noopener noreferrer">去官网申请/领免费 Key ↗</a>` : ""}
    ${editor}
  </div>`;
}

function renderCredentialConfigurator(connector) {
  const keys = [...new Set([connector.alt_env_key_name, connector.env_key_name].filter(Boolean))];
  if (!keys.length) return "";
  return `<div class="drawer-section-title">密钥保险箱配置</div>${keys.map(renderCredentialCard).join("")}`;
}

function selectedEuCountries() {
  const boxes = [...document.querySelectorAll("[data-eu-country]")];
  const selected = boxes.filter(el => el.checked).map(el => el.value);
  if (selected.length) toolsEuCountries = selected;
  else if (boxes.length) toolsEuCountries = ["DE"];
  return toolsEuCountries;
}

async function rerunInspectFanout() {
  if (toolsOpenConnectorId) await openInspectDrawer(toolsOpenConnectorId);
}

async function openInspectDrawer(connectorId) {
  toolsOpenConnectorId = connectorId;
  const bg = document.getElementById("inspect-drawer-bg");
  const body = document.getElementById("inspect-body");
  document.getElementById("inspect-title").textContent = "Inspect & 接入配置";
  const euCountries = selectedEuCountries();
  body.innerHTML = '<div class="empty-note">$0 dry-run 询价中…</div>';
  bg.classList.add("open");
  let data;
  try {
    data = await fetch("/api/v4/data-hub/inspect", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ connector_id: connectorId, planned_calls: 20, expected_results_per_call: 20, eu_countries: euCountries }),
    }).then(r => r.json());
  } catch (err) {
    body.innerHTML = `<div>Inspect 请求失败:${escapeHtml(err.message)}</div>`;
    return;
  }
  if (data.detail) { body.innerHTML = `<div>${escapeHtml(data.detail)}</div>`; return; }
  const c = data.connector || {};
  const verdictTone = data.verdict && data.verdict.startsWith("ALLOW") ? "ok" : data.verdict === "WARN_PRICE_TRAP" ? "warn" : "err";
  const snippet = c.mcp_or_cli_snippet || `# 连接器 ${c.connector_id}\n# MCP 工具调用:\nexecute_budget_guarded_data_collection(scenario="${c.scenario}", target_query="<你的采集目标>", max_cost_usd=0.0)`;
  const mcpJson = JSON.stringify({ tool: "execute_budget_guarded_data_collection", args: { scenario: c.scenario, target_query: "<target>", max_cost_usd: 0 } }, null, 2);
  const activeEu = data.eu_countries || ["DE"];
  const euBox = code => `<label><input type="checkbox" data-eu-country value="${code}" ${activeEu.includes(code) ? "checked" : ""} onchange="rerunInspectFanout()" /> ${code}</label>`;
  body.innerHTML = `
    <div class="pill-row" style="margin-bottom:12px;"><span class="pill ${verdictTone}">${escapeHtml(data.verdict || "")}</span><span class="pill blue">${escapeHtml(c.pricing_model || "")}</span>${sourcePill(c)}</div>
    <div class="drawer-copy">${escapeHtml(data.verdict_notes || "")}</div>
    <div class="eu-fanout"><b>EU 多国 fanout 预估</b>${euBox("DE")}${euBox("GB")}${euBox("FR")}</div>
    <div class="kv-line"><b>调用量预估</b><span class="mono">${data.planned_calls_per_country}/国 × ${data.eu_country_fanout_multiplier} = ${data.planned_calls}</span></div>
    <div class="kv-line"><b>数据 API 估价</b><span class="mono">$${data.estimated_data_api_cost_usd}</span></div>
    <div class="kv-line"><b>对同场景最低价倍率</b><span class="mono">${data.price_trap_ratio_vs_cheapest}x${data.price_trap_ratio_vs_cheapest >= 8 ? " · WARN_PRICE_TRAP" : ""}</span></div>
    <div class="kv-line"><b>共享池用量 (1h/24h/global)</b><span class="mono">${data.pool_state.pool_hourly_used}/${data.pool_state.pool_daily_used}/${data.pool_state.sft_global_daily_used}</span></div>
    <div class="kv-line"><b>接入路径</b><span class="mono">${escapeHtml(c.access_path || "")}${c.env_key_name ? ` · ${escapeHtml(c.env_key_name)}` : " · 内置"}</span></div>
    ${renderCredentialConfigurator(c)}
    <div class="drawer-section-title">CLI / cURL 接入片段</div>
    <div class="snippet-block" id="snip-cli">${escapeHtml(snippet)}</div>
    <button class="btn-pill sm" onclick="copySnippet('snip-cli')">复制 CLI 片段</button>
    <div class="drawer-section-title">MCP 工具调用 JSON</div>
    <div class="snippet-block" id="snip-mcp">${escapeHtml(mcpJson)}</div>
    <button class="btn-pill sm" onclick="copySnippet('snip-mcp')">复制 MCP JSON</button>
    <div class="drawer-footnote">Inspect 全程 $0;真实执行受 maxCost 硬锁与单/日熔断保护,4xx/5xx 或空结果零扣费。</div>`;
}

async function saveToolsCredential(key, inputPrefix = "tools-key-") {
  const input = document.getElementById(`${inputPrefix}${key}`);
  const secret = (input?.value || "").trim();
  if (!secret) { alert("请先粘贴 API Key"); return; }
  const resp = await fetch("/api/v4/credentials", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key_name: key, secret }) });
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可保存密钥" : "密钥保存失败"); return; }
  await refreshToolsData();
  if (toolsOpenConnectorId) await openInspectDrawer(toolsOpenConnectorId);
}

async function verifyToolsCredential(key) {
  const resp = await fetch(`/api/v4/credentials/${key}/verify`, { method: "POST" });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可验活密钥" : (data.detail || "验活失败")); return; }
  alert(`${key}: ${typeof humanizeCode === "function" ? humanizeCode(data.status || "UNKNOWN") : (data.status || "UNKNOWN")}`);
  await refreshToolsData();
  if (toolsOpenConnectorId) await openInspectDrawer(toolsOpenConnectorId);
}

async function clearToolsCredential(key) {
  if (!confirm(`确认清除 ${key} 的 Web 保险箱覆盖并回退 .env？`)) return;
  const resp = await fetch(`/api/v4/credentials/${key}`, { method: "DELETE" });
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可清除密钥" : "清除失败"); return; }
  await refreshToolsData();
  if (toolsOpenConnectorId) await openInspectDrawer(toolsOpenConnectorId);
}

function copySnippet(id) {
  const text = document.getElementById(id)?.textContent || "";
  navigator.clipboard?.writeText(text);
}

function closeInspectDrawer() {
  toolsOpenConnectorId = "";
  document.getElementById("inspect-drawer-bg").classList.remove("open");
}

function renderToolsPolicyStrip(catalog) {
  const p = (catalog && catalog.policy) || {};
  const mSpend = Number(catalog?.spend_month_usd || 0);
  const mCap = Number(p.monthly_workspace_cap_usd ?? 220);
  const pill = document.getElementById("tools-monthly-pill");
  if (pill) {
    pill.textContent = `月度消耗 $${mSpend.toFixed(2)} / $${mCap.toFixed(2)}`;
    pill.className = mSpend >= mCap ? "pill err" : "pill blue";
  }
  const fields = [["tools-per-run-cap", p.per_run_cap_usd ?? 0.5], ["tools-daily-cap", p.daily_workspace_cap_usd ?? 5], ["tools-monthly-cap", mCap]];
  const isAdmin = toolsUserRole === "admin";
  fields.forEach(([id, val]) => { const el = document.getElementById(id); if (el) { el.value = val; el.disabled = !isAdmin; } });
  const btn = document.getElementById("tools-policy-save");
  if (btn) btn.style.display = isAdmin ? "" : "none";
}

async function saveToolsBudgetPolicy() {
  const body = {
    per_run_cap_usd: parseFloat(document.getElementById("tools-per-run-cap")?.value || "0.5"),
    daily_workspace_cap_usd: parseFloat(document.getElementById("tools-daily-cap")?.value || "5"),
    monthly_workspace_cap_usd: parseFloat(document.getElementById("tools-monthly-cap")?.value || "220"),
  };
  const resp = await fetch("/api/v4/data-hub/policy", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可调整预算上限" : "预算策略保存失败"); return; }
  await refreshToolsData();
}

bootToolsPage();
