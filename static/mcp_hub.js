/* EMG-MCP v1.0 host/config generator for /tools. Zero secrets are rendered. */
let mcpManifest = null;
let mcpHubState = { host: "sage", preset: "meta", transport: "streamable_http" };

const MCP_PRESETS = {
  meta: { label: "Meta 投手专席", toolsets: ["core", "meta_ops"] },
  creative: { label: "创意编导与合规专席", toolsets: ["core", "creative_compliance"] },
  omnichannel: { label: "Amazon & 达人全渠道专席", toolsets: ["core", "omnichannel"] },
  causal: { label: "增长总监与因果仲裁专席", toolsets: ["core", "causal_defense"] },
  admin: { label: "全量管理员", toolsets: ["core", "meta_ops", "creative_compliance", "omnichannel", "causal_defense", "data_hub_admin"] },
};

function mcpEsc(value) {
  return typeof escapeHtml === "function" ? escapeHtml(value) : String(value == null ? "" : value).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function mcpUniqueSelectedCount() {
  if (!mcpManifest) return 0;
  const selected = new Set(MCP_PRESETS[mcpHubState.preset].toolsets);
  const names = new Set();
  (mcpManifest.toolsets || []).forEach(ts => {
    if (selected.has(ts.id)) (ts.tools || []).forEach(name => names.add(name));
  });
  ["list_available_mcp_toolsets", "get_mcp_job_status", "cancel_mcp_job"].forEach(name => names.add(name));
  return names.size;
}

function mcpTokenSavings() {
  const total = Number(mcpManifest?.tool_count || 68);
  const used = mcpUniqueSelectedCount();
  return Math.max(0, Math.round((1 - used / Math.max(total, 1)) * 100));
}

function resolveEffectivePublicOrigin() {
  if (mcpManifest?.origin_explicitly_configured && mcpManifest?.app_public_origin) {
    return String(mcpManifest.app_public_origin).replace(/\/+$/, "");
  }
  if (typeof window !== "undefined" && /^https?:\/\//i.test(window.location?.origin || "")) {
    return window.location.origin.replace(/\/+$/, "");
  }
  return String(mcpManifest?.app_public_origin || "https://aigc.sagegogo.com").replace(/\/+$/, "");
}

function mcpToolsetSummary() {
  const toolsets = MCP_PRESETS[mcpHubState.preset].toolsets;
  return toolsets.map(id => {
    const meta = (mcpManifest?.toolsets || []).find(ts => ts.id === id) || {};
    return `${id} (${meta.tool_count || 0})`;
  }).join(" + ");
}

function buildMcpConfigSnippet() {
  if (!mcpManifest) return "加载 manifest 中…";
  const toolsets = MCP_PRESETS[mcpHubState.preset].toolsets.join(",");
  const url = `${resolveEffectivePublicOrigin()}/mcp`;
  const host = mcpHubState.host;
  if (mcpHubState.transport === "streamable_http") {
    const headers = {
      Authorization: "Bearer ${AD_GROWTH_MCP_TOKEN}",
      "X-MCP-Toolsets": toolsets,
    };
    if (host === "sage") {
      headers["X-Sage-Actor"] = "${SAGE_ACTOR}";
      headers["X-Sage-Workspace"] = "${SAGE_WORKSPACE}";
    }
    const server = host === "claude_code" ? { type: "http", url, headers } : { url, headers };
    return JSON.stringify({ mcpServers: { "ad-growth": server } }, null, 2);
  }
  if (mcpHubState.transport === "stdio_proxy") {
    const command = host === "claude_code" ? "ad-growth-mcp-proxy" : "python";
    const args = host === "claude_code"
      ? ["--remote", url, "--toolsets", toolsets]
      : ["/absolute/path/to/AD-Growth/mcp_server.py", "--remote", url, "--toolsets", toolsets];
    return JSON.stringify({
      mcpServers: {
        "ad-growth": {
          type: "stdio",
          command,
          args,
          env: { AD_GROWTH_MCP_TOKEN: "${AD_GROWTH_MCP_TOKEN}" },
        },
      },
    }, null, 2);
  }
  return JSON.stringify({
    mcpServers: {
      "ad-growth": {
        type: "stdio",
        command: "python",
        args: ["/absolute/path/to/AD-Growth/mcp_server.py", "--toolsets", toolsets],
      },
    },
  }, null, 2);
}

function renderMcpHub() {
  const hostSel = document.getElementById("mcp-host");
  const presetSel = document.getElementById("mcp-preset");
  const transportSel = document.getElementById("mcp-transport");
  if (!hostSel || !presetSel || !transportSel) return;
  if (mcpManifest && hostSel.options.length === 0) {
    hostSel.innerHTML = Object.entries(mcpManifest.hosts || {}).map(([id, host]) => `<option value="${mcpEsc(id)}">${mcpEsc(host.display_name || id)}</option>`).join("");
    hostSel.value = mcpHubState.host;
  }
  if (presetSel.options.length === 0) {
    presetSel.innerHTML = Object.entries(MCP_PRESETS).map(([id, row]) => `<option value="${id}">${mcpEsc(row.label)}</option>`).join("");
    presetSel.value = mcpHubState.preset;
  }
  if (transportSel.options.length === 0) {
    transportSel.innerHTML = [
      ["streamable_http", "云端 Streamable HTTP 零安装 (/mcp)"],
      ["stdio_proxy", "stdio 远程薄代理 (零锁冲突)"],
      ["local_stdio", "本地离线 stdio"],
    ].map(([id, label]) => `<option value="${id}">${label}</option>`).join("");
    transportSel.value = mcpHubState.transport;
  }
  const used = mcpUniqueSelectedCount();
  const total = Number(mcpManifest?.tool_count || 68);
  const heavyCnt = Number(mcpManifest?.heavy_tool_count || mcpManifest?.async_job_tools?.heavy_tools?.length || 15);
  const effOrigin = resolveEffectivePublicOrigin();
  const effMcpUrl = `${effOrigin}/mcp`;
  document.getElementById("mcp-selection-summary").textContent = `已选 ${used} / ${total} 工具 · 节省 ${mcpTokenSavings()}% 上下文 Token`;
  document.getElementById("mcp-toolset-detail").textContent = mcpManifest ? mcpToolsetSummary() : "manifest 未加载";
  document.getElementById("mcp-config-output").textContent = buildMcpConfigSnippet();
  document.getElementById("mcp-domain-note").textContent = `${effMcpUrl} = 投放诊断/雷达/合规/数据路由引擎；https://ad.sagegogo.com/mcp/ = AD-Agent 投放知识库检索，严禁混用。`;
  const originPill = document.getElementById("mcp-origin-pill");
  if (originPill) originPill.textContent = `${effOrigin} · ${total} Tools / ${heavyCnt} Heavy Async`;
}

function setMcpHubField(kind, value) {
  mcpHubState[kind] = value;
  renderMcpHub();
}

async function loadMcpManifest() {
  const status = document.getElementById("mcp-manifest-status");
  try {
    const resp = await fetch("/api/v4/mcp-manifest");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    mcpManifest = await resp.json();
    if (status) status.textContent = `manifest v${mcpManifest.version} · ${mcpManifest.tool_count} tools · ${mcpManifest.heavy_tool_count || (mcpManifest.async_job_tools?.heavy_tools || []).length || 15} heavy`;
    renderMcpHub();
  } catch (err) {
    if (status) status.textContent = `manifest 读取失败:${err.message}`;
  }
}

async function copyMcpConfig() {
  const text = document.getElementById("mcp-config-output")?.textContent || "";
  await navigator.clipboard?.writeText(text);
  const btn = document.getElementById("mcp-copy-btn");
  if (btn) { btn.textContent = "已复制"; setTimeout(() => { btn.textContent = "复制配置 JSON"; }, 1200); }
}

async function testMcpHandshake() {
  const out = document.getElementById("mcp-handshake-result");
  out.textContent = "正在执行 initialize + tools/list…";
  const toolsets = MCP_PRESETS[mcpHubState.preset].toolsets.join(",");
  try {
    const headers = { "Content-Type": "application/json", "X-MCP-Toolsets": toolsets };
    const init = await fetch("/mcp", { method: "POST", headers, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-03-26", capabilities: {}, clientInfo: { name: "tools-page-selftest", version: "6.0.0" } } }) });
    if (!init.ok) throw new Error(`initialize HTTP ${init.status}`);
    const initPayload = await init.json();
    const list = await fetch(`/mcp?toolsets=${encodeURIComponent(toolsets)}`, { method: "POST", headers, body: JSON.stringify({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} }) });
    if (!list.ok) throw new Error(`tools/list HTTP ${list.status}`);
    const listPayload = await list.json();
    const tools = listPayload.result?.tools || [];
    const annotated = tools.filter(tool => tool.annotations && typeof tool.annotations.readOnlyHint === "boolean").length;
    const names = tools.map(tool => tool.name).slice(0, 8).join(", ");
    out.innerHTML = `<span class="pill ok">握手通过</span> <span class="mono">${tools.length} tools · annotations ${annotated}/${tools.length} · ${mcpEsc(initPayload.result?.serverInfo?.version || "")}</span><div class="empty-note" style="margin-top:6px;">${mcpEsc(names)}${tools.length > 8 ? " …" : ""}</div>`;
  } catch (err) {
    out.innerHTML = `<span class="pill err">握手失败</span> <span class="mono">${mcpEsc(err.message)}</span>`;
  }
}

function renderMcpTokenRows(payload) {
  const box = document.getElementById("mcp-token-rows");
  if (!box) return;
  const rows = payload.tokens || [];
  box.innerHTML = rows.map(row => `
    <div class="mcp-token-row">
      <div><b>${mcpEsc(row.role)}</b><div class="mcp-token-meta mono">${mcpEsc(row.env_var)} · ${mcpEsc(row.source)} ${row.masked_preview ? `· ${mcpEsc(row.masked_preview)}` : ""}</div></div>
      <input class="vault-input" id="mcp-token-${mcpEsc(row.role)}" type="password" autocomplete="new-password" placeholder="输入新 ${mcpEsc(row.role)} token" />
      <div class="vault-actions">
        <button class="btn-pill sm" onclick="saveMcpRoleToken('${mcpEsc(row.role)}')">保存/轮换</button>
        <button class="btn-pill sm" onclick="deleteMcpRoleToken('${mcpEsc(row.role)}')">清除 Web 覆盖</button>
      </div>
    </div>`).join("");
}

async function loadMcpTokens() {
  const box = document.getElementById("mcp-token-rows");
  if (!box) return;
  try {
    const resp = await fetch("/api/v4/mcp-tokens");
    if (resp.status === 403) { box.innerHTML = '<div class="empty-note">仅 admin 可管理三角色 MCP Token。</div>'; return; }
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    renderMcpTokenRows(await resp.json());
  } catch (err) {
    box.innerHTML = `<div class="empty-note">MCP Token 状态读取失败:${mcpEsc(err.message)}</div>`;
  }
}

async function saveMcpRoleToken(role) {
  const input = document.getElementById(`mcp-token-${role}`);
  const token = (input?.value || "").trim();
  if (!token) { alert("请先输入新 token"); return; }
  const resp = await fetch("/api/v4/mcp-tokens", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ role, token }) });
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可保存 MCP Token" : "保存失败"); return; }
  if (input) input.value = "";
  await loadMcpTokens();
}

async function deleteMcpRoleToken(role) {
  if (!confirm(`确认清除 ${role} 的 Web Vault MCP Token 覆盖？`)) return;
  const resp = await fetch(`/api/v4/mcp-tokens/${role}`, { method: "DELETE" });
  if (!resp.ok) { alert(resp.status === 403 ? "仅 admin 可清除 MCP Token" : "清除失败"); return; }
  await loadMcpTokens();
}

async function bootMcpHub() {
  await loadMcpManifest();
  await loadMcpTokens();
}

bootMcpHub();
