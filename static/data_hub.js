/* AD-Growth v4.6 Data Hub console: credential vault, circuit breakers, waterfall routes, $0 VoC ingest */
let dataHubMarket = "NA";
let dataHubLoaded = false;

function renderDataHubSkeleton() {
  const mount = document.getElementById("sub05-panel-datahub");
  if (!mount || mount.dataset.rendered) return;
  mount.dataset.rendered = "1";
  mount.innerHTML = `
    <div class="tile-card" id="dh-vault-card">
      <div class="tile-hd">
        <div>
          <span class="tile-hd-title">第三方供应商密钥加密保险箱</span>
          <span class="pill ok" id="dh-vault-count" style="margin-left:8px;">0/9 已就绪</span>
        </div>
        <span class="tile-hd-mono">单向只写 · 零明文回显 · 即时生效</span>
      </div>
      <div class="vault-note" style="margin-bottom:12px;">密钥经 SESSION_SECRET 派生密钥加密后落盘；保存后全站毫秒级热生效。Admin 仅见末 4 位掩码，Operator/Guest 只见状态灯，接口永不回传明文。</div>
      <div class="vault-grid" id="dh-vault-grid"><div class="vault-note">正在读取供应商就绪状态…</div></div>
    </div>

    <div class="tile-card" id="dh-policy-card">
      <div class="tile-hd">
        <div>
          <span class="tile-hd-title">全局防烧钱熔断策略</span>
          <span class="pill blue" id="dh-policy-lock-pill" style="margin-left:8px;">零成本锁未开启</span>
        </div>
        <span class="tile-hd-mono">宁可阻断也不静默扣费</span>
      </div>
      <div style="display:flex;gap:14px;flex-wrap:wrap;align-items:flex-end;">
        <label style="display:inline-flex;align-items:center;gap:8px;font-size:13.5px;font-weight:600;cursor:pointer;">
          <input type="checkbox" id="dh-maxcost-zero-lock" /> 零成本保护锁 ($0.00)
        </label>
        <label style="display:inline-flex;align-items:center;gap:8px;font-size:12.5px;font-weight:600;cursor:pointer;">
          <input type="checkbox" id="dh-allow-monid-wallet" /> 允许调用 Monid 充值余额 (0-Markup 付费池)
        </label>
        <label style="font-size:12.5px;color:var(--ink-secondary);">单次上限 ($)<br /><input type="number" id="dh-per-run-cap" step="0.01" min="0" style="width:110px;margin-top:4px;" /></label>
        <label style="font-size:12.5px;color:var(--ink-secondary);">单日上限 ($)<br /><input type="number" id="dh-daily-cap" step="0.1" min="0" style="width:105px;margin-top:4px;" /></label>
        <label style="font-size:12.5px;color:var(--ink-secondary);">月度硬上限 ($)<br /><input type="number" id="dh-monthly-cap" step="5" min="0" style="width:110px;margin-top:4px;" /></label>
        <label style="font-size:12.5px;color:var(--ink-secondary);">缓存 TTL (天)<br /><input type="number" id="dh-cache-ttl" step="1" min="1" max="90" style="width:90px;margin-top:4px;" /></label>
        <button class="btn-pill primary sm" id="dh-policy-save" onclick="saveDataHubPolicy()">保存策略</button>
        <button class="btn-pill sm" id="dh-purge-btn" onclick="purgeDataHubCache()">立即清理过期缓存</button>
        <a class="btn-pill outline-blue sm" href="/tools" style="text-decoration:none;">打开完整 /tools →</a>
      </div>
      <div style="font-size:12px;color:var(--ink-muted);margin-top:10px;" id="dh-policy-note">策略写入 DuckDB 并即时生效;operator/guest 只读。</div>
    </div>

    <div class="grid-4" id="dh-kpi-grid" style="margin:18px 0;"></div>

    <div class="tile-card">
      <div class="tile-hd">
        <span class="tile-hd-title">YouTube / Reddit $0 一键喂入 VoC 反击包</span>
        <span class="tile-hd-mono">SFT 免费源较慢 · 通常 5-15 秒</span>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
        <input type="text" id="dh-voc-topic" placeholder="竞品或主题,如 Eufy S1 Pro wearable pump" style="flex:1;min-width:260px;" value="Eufy S1 Pro wearable pump" />
        <div class="segmented">
          <button class="seg-item active" id="dh-mkt-na" onclick="setDataHubMarket('NA')">NA</button>
          <button class="seg-item" id="dh-mkt-eu" onclick="setDataHubMarket('EU')">EU</button>
        </div>
        <button class="btn-pill primary sm" id="dh-voc-run" onclick="runSocialVocIngest()">$0 拉取并生成反击包</button>
      </div>
      <div id="dh-voc-status" style="font-size:12.5px;color:var(--ink-muted);margin-top:10px;"></div>
      <div id="dh-voc-result" style="margin-top:12px;"></div>
    </div>

    <div class="tile-hd" style="margin:20px 0 10px;">
      <span class="tile-hd-title">7 大场景瀑布流路由</span>
      <span class="tile-hd-mono">$0 主路由 → 微美分备选 → deterministic_replay 兜底</span>
    </div>
    <div class="grid-3" id="dh-scenario-grid"></div>`;
}

renderDataHubSkeleton();

function switchSub05(tab, btn) {
  ["params", "datahub", "catstrategy"].forEach(name => {
    const el = document.getElementById(`sub05-panel-${name}`);
    if (el) el.style.display = name === tab ? "" : "none";
  });
  document.querySelectorAll("#sub-05-seg .seg-item").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  if (tab === "datahub") refreshDataHubConsole();
  if (tab === "catstrategy" && typeof window.refreshCategoryStrategyConsole === "function") window.refreshCategoryStrategyConsole();
}

function setDataHubMarket(market) {
  dataHubMarket = market === "EU" ? "EU" : "NA";
  document.getElementById("dh-mkt-na")?.classList.toggle("active", dataHubMarket === "NA");
  document.getElementById("dh-mkt-eu")?.classList.toggle("active", dataHubMarket === "EU");
}

async function dataHubActorRole() {
  if (typeof currentUserRole === "string" && currentUserRole) return currentUserRole;
  try {
    const me = await fetch("/api/auth/me").then(r => r.ok ? r.json() : null);
    return me?.user?.role || "guest";
  } catch (err) {
    return "guest";
  }
}

async function refreshDataHubConsole() {
  try {
    const [catalogResp, policyResp, credentialResp, role] = await Promise.all([
      fetch("/api/v4/data-hub/catalog").then(r => r.json()),
      fetch("/api/v4/data-hub/policy").then(r => r.json()),
      fetch("/api/v4/credentials").then(r => r.json()),
      dataHubActorRole(),
    ]);
    renderCredentialVault(credentialResp, role);
    renderDataHubPolicy(policyResp, role);
    renderDataHubKpis(catalogResp, policyResp);
    renderDataHubScenarios(catalogResp);
    dataHubLoaded = true;
  } catch (err) {
    const grid = document.getElementById("dh-vault-grid");
    if (grid) grid.innerHTML = '<div class="vault-note">密钥保险箱状态读取失败，请刷新重试。</div>';
  }
}

function credentialStatus(row) {
  if (row.is_configured && row.source === "web_vault") return { text: "已就绪(Web保险箱)", pill: "ok", dot: "ready" };
  if (row.is_configured && row.source === "env") return { text: "已就绪(.env)", pill: "warn", dot: "env" };
  return { text: "未配置", pill: "", dot: "" };
}

function renderCredentialVault(payload, role) {
  const grid = document.getElementById("dh-vault-grid");
  if (!grid) return;
  const rows = payload.credentials || [];
  const count = document.getElementById("dh-vault-count");
  if (count) { count.textContent = `${payload.configured_count || 0}/${payload.total_count || rows.length || 9} 已就绪`; count.className = payload.configured_count ? "pill ok" : "pill blue"; }
  const isAdmin = role === "admin";
  grid.innerHTML = rows.map(row => {
    const st = credentialStatus(row);
    const masked = row.masked_preview ? ` <span class="mono">${escapeHtml(row.masked_preview)}</span>` : "";
    const verify = row.last_verify_status ? `<span class="pill ${row.last_verify_status === "VERIFIED_OK" ? "ok" : "warn"}">${escapeHtml(humanizeCode(row.last_verify_status))}</span>` : "";
    const verifyHint = row.key_name === "EXA_API_KEY" ? `<div class="vault-note">Exa 验活默认仅本地格式校验（0 HTTP/0 费用）；付费探针需开启充值钱包后由 admin 二次确认。</div>` : "";
    const adminEditor = isAdmin ? `
      <input class="vault-input" id="dh-key-${row.key_name}" type="password" autocomplete="new-password" placeholder="粘贴 ${escapeHtml(row.key_name)}，保存后不回显" />
      <div class="vault-actions">
        <button class="btn-pill primary sm" onclick="saveProviderCredential('${row.key_name}')">加密保存</button>
        <button class="btn-pill outline-blue sm" onclick="verifyProviderCredential('${row.key_name}')">一键验活</button>
        <button class="btn-pill sm" onclick="clearProviderCredential('${row.key_name}')">清除回退</button>
      </div>` : `<div class="vault-note">只读状态灯；如需配置请联系 admin。</div>`;
    return `<div class="vault-card">
      <div class="vault-card-hd">
        <div><div class="vault-name">${escapeHtml(row.name)}</div><div class="vault-key">${escapeHtml(row.key_name)}</div></div>
        <span class="vault-status"><span class="vault-status-dot ${st.dot}"></span>${st.text}</span>
      </div>
      <div class="vault-meta"><span class="pill blue">${escapeHtml(row.tier)}</span><span class="pill ${st.pill}">${st.text}</span>${masked}${verify}</div>
      <div class="vault-benefit">${escapeHtml(row.free_benefit || "")}</div>
      ${verifyHint}
      ${row.apply_url ? `<a class="vault-link" href="${escapeHtml(row.apply_url)}" target="_blank" rel="noopener noreferrer">去官网申请/领免费 Key ↗</a>` : `<div class="vault-note">使用现有 LLM 中转站配置</div>`}
      ${adminEditor}
    </div>`;
  }).join("");
}

async function saveProviderCredential(keyName) {
  const input = document.getElementById(`dh-key-${keyName}`);
  const secret = (input?.value || "").trim();
  if (!secret) { alert("请先粘贴 API Key"); return; }
  const resp = await fetch("/api/v4/credentials", {
    method: "PUT", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key_name: keyName, secret }),
  });
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可保存密钥" : "密钥保存失败"); return; }
  if (input) input.value = "";
  await refreshDataHubConsole();
}

async function verifyProviderCredential(keyName) {
  const resp = await fetch(`/api/v4/credentials/${keyName}/verify`, { method: "POST" });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可验活密钥" : (data.detail || "验活失败")); return; }
  alert(`${keyName}: ${humanizeCode(data.status || "UNKNOWN")}`);
  await refreshDataHubConsole();
}

async function clearProviderCredential(keyName) {
  if (!confirm(`确认清除 ${keyName} 的 Web 保险箱覆盖？系统将立即回退 .env 或未配置状态。`)) return;
  const resp = await fetch(`/api/v4/credentials/${keyName}`, { method: "DELETE" });
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可清除密钥" : "清除失败"); return; }
  await refreshDataHubConsole();
}

function renderDataHubPolicy(policy, role) {
  const isAdmin = role === "admin";
  const lock = document.getElementById("dh-maxcost-zero-lock");
  const wallet = document.getElementById("dh-allow-monid-wallet");
  const perRun = document.getElementById("dh-per-run-cap");
  const daily = document.getElementById("dh-daily-cap");
  const ttl = document.getElementById("dh-cache-ttl");
  if (!lock) return;
  lock.checked = !!policy.max_cost_zero_lock;
  if (wallet) wallet.checked = !!policy.allow_monid_paid_wallet;
  perRun.value = policy.per_run_cap_usd;
  daily.value = policy.daily_workspace_cap_usd;
  const monthly = document.getElementById("dh-monthly-cap");
  if (monthly) monthly.value = policy.monthly_workspace_cap_usd ?? 220;
  ttl.value = policy.cache_ttl_days;
  [lock, wallet, perRun, daily, monthly, ttl].forEach(el => { if (el) el.disabled = !isAdmin; });
  const saveBtn = document.getElementById("dh-policy-save");
  if (saveBtn) saveBtn.style.display = isAdmin ? "" : "none";
  const purgeBtn = document.getElementById("dh-purge-btn");
  if (purgeBtn) purgeBtn.style.display = role === "guest" ? "none" : "";
  const pill = document.getElementById("dh-policy-lock-pill");
  if (pill) {
    pill.textContent = policy.max_cost_zero_lock ? "零成本锁已开启 ($0.00)" : "零成本锁未开启";
    pill.className = policy.max_cost_zero_lock ? "pill ok" : "pill blue";
  }
}

function renderDataHubKpis(catalog, policy) {
  const grid = document.getElementById("dh-kpi-grid");
  if (!grid) return;
  const pool = catalog.sft_social_pool || {};
  const remaining = Math.max(0, (pool.daily_cap || 200) - (pool.pool_daily_used || 0));
  const spend = (policy.cost_summary || {}).total_cost_usd || 0;
  const hits = (policy.cost_summary || {}).cache_hit_count || 0;
  const ready = (catalog.connectors || []).filter(c => c.is_configured).length;
  const cards = [
    { label: "Monid $0 社媒池今日余量", value: `${remaining}/${pool.daily_cap || 200}`, note: "六平台共享池 · 全 SFT 300/日" },
    { label: "今日已用按量 API 费", value: `$${spend.toFixed(3)}`, note: `单日熔断上限 $${policy.daily_workspace_cap_usd}` },
    { label: "缓存命中省钱次数", value: `${hits}`, note: "SHA-256 命中 · 重复采集 $0" },
    { label: "已就绪连接器", value: `${ready}/${catalog.connector_count || 0}`, note: "Web 保险箱 / 环境密钥 / 内置能力" },
  ];
  grid.innerHTML = cards.map(c => `
    <div class="tile-card" style="margin:0;">
      <div class="kpi-label">${escapeHtml(c.label)}</div>
      <div class="mono" style="font-size:26px;font-weight:700;margin:8px 0 4px;color:var(--ink);">${escapeHtml(c.value)}</div>
      <div style="font-size:12px;color:var(--ink-muted);">${escapeHtml(c.note)}</div>
    </div>`).join("");
}

function renderDataHubScenarios(catalog) {
  const grid = document.getElementById("dh-scenario-grid");
  if (!grid) return;
  const labels = catalog.scenario_categories || {};
  const grouped = {};
  (catalog.connectors || []).forEach(c => { (grouped[c.scenario] = grouped[c.scenario] || []).push(c); });
  grid.innerHTML = Object.keys(labels).map(scenario => {
    const conns = (grouped[scenario] || []).filter(c => c.recommended_waterfall_rank <= 3)
      .sort((a, b) => a.recommended_waterfall_rank - b.recommended_waterfall_rank);
    const rows = conns.slice(0, 3).map(c => {
      const price = c.tier === "free_zero" ? "$0.00" : c.tier === "subscription" ? `$${c.monthly_cost_usd}/mo` : `$${(c.base_cost_usd || c.per_result_cost_usd || 0).toFixed(5)}`;
      const badge = c.is_configured ? '<span class="pill ok">就绪</span>' : '<span class="pill">未配钥</span>';
      const source = c.config_source === "web_vault" ? '<span class="pill blue">Web保险箱</span>' : "";
      const poolTag = c.quota_pool_key ? ' <span class="pill blue">共享池</span>' : "";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 0;border-top:1px solid var(--hairline);font-size:12.5px;">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(c.name)} ${poolTag}</span>
        <span style="white-space:nowrap;">${badge}${source} <span class="mono" style="margin-left:6px;">${price}</span></span>
      </div>`;
    }).join("");
    return `<div class="tile-card" style="margin:0;">
      <div style="font-size:13.5px;font-weight:700;margin-bottom:8px;">${escapeHtml(labels[scenario])}</div>
      ${rows || '<div style="font-size:12px;color:var(--ink-muted);">无路由候选</div>'}
    </div>`;
  }).join("");
}

async function saveDataHubPolicy() {
  const payload = {
    max_cost_zero_lock: document.getElementById("dh-maxcost-zero-lock").checked,
    allow_monid_paid_wallet: !!document.getElementById("dh-allow-monid-wallet")?.checked,
    per_run_cap_usd: parseFloat(document.getElementById("dh-per-run-cap").value || "0.5"),
    daily_workspace_cap_usd: parseFloat(document.getElementById("dh-daily-cap").value || "5"),
    monthly_workspace_cap_usd: parseFloat(document.getElementById("dh-monthly-cap")?.value || "220"),
    cache_ttl_days: parseInt(document.getElementById("dh-cache-ttl").value || "7", 10),
  };
  const resp = await fetch("/api/v4/data-hub/policy", {
    method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  if (resp.status === 403) { alert("仅 admin 可修改熔断策略"); return; }
  if (!resp.ok) { alert("策略保存失败"); return; }
  await refreshDataHubConsole();
}

async function purgeDataHubCache() {
  const resp = await fetch("/api/v4/data-hub/purge-cache", { method: "POST" });
  if (!resp.ok) { alert("清理失败或权限不足"); return; }
  const data = await resp.json();
  alert(`已清理 ${data.purged_entries} 条过期原始缓存`);
  await refreshDataHubConsole();
}

async function runSocialVocIngest() {
  const btn = document.getElementById("dh-voc-run");
  const status = document.getElementById("dh-voc-status");
  const out = document.getElementById("dh-voc-result");
  const topic = document.getElementById("dh-voc-topic").value.trim() || "Eufy S1 Pro wearable pump";
  btn.disabled = true;
  status.textContent = "免费源较慢,通常 5-15 秒:正在经 maxCost=$0 硬锁拉取 YouTube 字幕与 Reddit 舆情…";
  out.innerHTML = "";
  try {
    const resp = await fetch("/api/v4/data-hub/social-voc-ingest", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic_or_competitor: topic, market: dataHubMarket, channel: "shopify_dtc" }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
    if (data.status !== "COMPLETED") {
      status.textContent = `已拦截：${humanizeCode(data.status)} — ${humanizeText(data.blocker || "配额或熔断触发，未产生任何费用")}`;
      return;
    }
    const s = data.summary || {};
    status.textContent = `完成 · 花费 $${(data.charged_data_api_cost_usd || 0).toFixed(4)} · PII 脱敏 ${s.pii_redaction_count || 0} 处 · 模式 ${data.provider_mode || ""}`;
    const packs = (data.counter_packs || []).map(pk => `
      <div style="border-top:1px solid var(--hairline);padding:10px 0;font-size:12.5px;">
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <span class="pill blue">${escapeHtml(pk.failure_cluster || "")}</span>
          <span style="font-weight:700;">改派 SKU:${escapeHtml(pk.selected_sku || "")}</span>
          <span class="pill ${pk.compliance && pk.compliance.all_cuts_not_blocked ? "ok" : "err"}">${pk.compliance && pk.compliance.all_cuts_not_blocked ? "四道 P0 闸通过" : "存在否决"}</span>
        </div>
        <div style="color:var(--ink-muted);margin-top:6px;">${escapeHtml((pk.verbatim_evidence || [])[0] || "")}</div>
      </div>`).join("");
    out.innerHTML = `<div style="font-size:13px;font-weight:700;margin-bottom:4px;">反击包 ${(data.counter_packs || []).length} 个 · 负面证据 ${s.negative_review_count || 0} 条(来源:${escapeHtml((s.sources || []).join("/") || "none")})</div>${packs}`;
    refreshDataHubConsole();
  } catch (err) {
    if (err && err.name === "AbortError") { status.textContent = "已取消本次 $0 社媒拉取"; return; }
    status.textContent = `执行失败：${err.message}`;
  } finally {
    btn.disabled = false;
  }
}
