/* AD-Growth v6.0.0-alpha2 Stitch 08.1: 9-Market 7-Platform 5-State Brand Guard Case Workbench */
(function () {
  const NINE_MKTS = [
    ["ALL", "全部 9 国"], ["US", "T0 · US"], ["UK", "T1 · UK"], ["DE", "T1 · DE"], ["FR", "T1 · FR"],
    ["CA", "T1 · CA"], ["AU", "T2 · AU"], ["PL", "T2 · PL"], ["IT", "T2 · IT"], ["ES", "T2 · ES"],
  ];
  const NETWORKS = ["ALL", "Impact", "Awin", "CJ", "Rakuten", "Webgains", "Fosho", "Recomsale", "Shopping 渠道乱价"];
  const STATES = [
    ["ALL", "全部五态"], ["PENDING_VERIFY", "待人工复核"], ["CONFIRMED_VIOLATION", "确认违规"],
    ["NOTICE_SENT", "已发警告/申诉中"], ["CLAWBACK_RESOLVED", "已追回清退"], ["WHITELIST_DISMISSED", "误报加白"],
  ];
  const state = { market: "ALL", network: "ALL", status: "ALL", cases: [], selectedId: "", dossierCache: {}, kpis: {}, budget: {} };
  const esc = v => (typeof escapeHtml === "function" ? escapeHtml(v) : String(v == null ? "" : v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const activeSlot = () => (typeof workspaceSlot !== "undefined" && workspaceSlot ? workspaceSlot : "na_main");
  const isWriter = () => (typeof currentUserRole === "string" ? currentUserRole : "admin") !== "guest";
  const stateTone = st => (st === "CONFIRMED_VIOLATION" ? "err" : (st === "PENDING_VERIFY" || st === "NOTICE_SENT") ? "warn" : st === "CLAWBACK_RESOLVED" ? "ok" : "");

  function renderShell() {
    const mount = document.getElementById("brandcases-v6-mount");
    if (!mount || mount.dataset.rendered) return;
    mount.dataset.rendered = "1";
    mount.innerHTML = `
      <div class="tile-card" style="padding:16px;">
        <div class="bgv6-top-row">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <h2 style="font-size:15px;font-weight:600;margin:0;">品牌词违规抓捕与五态执法工单</h2>
            <span class="pill blue" id="bgv6-source-badge">演练基准案</span>
            <span class="pill" id="bgv6-budget-badge">月度预算 $0 / $220</span>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;" id="bgv6-action-bar">
            <button class="btn-pill primary sm" id="bgv6-sweep-btn" onclick="runBrandCases9MarketSweep()">9国零点击巡检</button>
            <button class="btn-pill sm" id="bgv6-intake-btn" onclick="toggleBrandCaseIntake()">+ 单链与乱价建单</button>
            <button class="btn-pill sm" onclick="exportBrandCasesCsv()">导出工单 CSV</button>
          </div>
        </div>
        <div class="bgv6-filter-strip">
          <div class="bgv6-chip-row" id="bgv6-mkt-chips"></div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <select id="bgv6-net-filter" aria-label="按联盟平台筛选" onchange="setBrandCaseFilter('network', this.value)">
              ${NETWORKS.map(n => `<option value="${esc(n)}">${n === "ALL" ? "全部 7 大联盟与购物卡" : esc(n)}</option>`).join("")}
            </select>
            <select id="bgv6-status-filter" aria-label="按五态工单状态筛选" onchange="setBrandCaseFilter('status', this.value)">
              ${STATES.map(([k, l]) => `<option value="${esc(k)}">${esc(l)}</option>`).join("")}
            </select>
          </div>
        </div>
        <div id="bgv6-intake-box" hidden class="bgv6-intake-panel">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:8px;">
            <strong style="font-size:13.5px;">单链接解包取证 / 主搜购物卡乱价手动建单</strong>
            <button class="btn-pill sm" onclick="toggleBrandCaseIntake(false)">收起</button>
          </div>
          <div class="bgv6-intake-grid">
            <select id="bgv6-in-market" aria-label="违规站点">${NINE_MKTS.slice(1).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select>
            <select id="bgv6-in-slot" aria-label="广告位类型"><option value="text_ad">主搜文字广告</option><option value="shopping_card">主搜附带购物卡乱价</option></select>
            <input type="text" id="bgv6-in-kw" placeholder="触发品牌词 (如 momcozy)" value="momcozy" />
            <input type="text" id="bgv6-in-domain" placeholder="展示域名 (如 www.momcozy.com)" value="www.momcozy.com" />
            <input type="text" id="bgv6-in-payer" placeholder="Google 实名付费方 (如 TIAN, YU)" />
            <input type="text" id="bgv6-in-country" placeholder="付费方地区 (如 中国)" />
            <input type="text" id="bgv6-in-price" placeholder="购物卡标价 (可选，如 $289.00)" />
            <input type="text" id="bgv6-in-subid" placeholder="二级子号 Sub-ID (可选，保母号)" />
          </div>
          <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;">
            <input type="url" id="bgv6-in-url" placeholder="粘贴可疑广告或落地页完整 URL (自动识别 7 大联盟、im_ref、gad_campaignid 与盗用横幅 ID)" style="flex:1;min-width:220px;" />
            <button class="btn-pill primary sm" onclick="submitBrandCaseIntake()">零点击初筛并建单</button>
          </div>
        </div>
        <div class="bgv6-ledger-strip" id="bgv6-ledger-strip"></div>
        <div class="bgv6-master-detail">
          <div class="table-scroll bgv6-table-pane">
            <table>
              <thead><tr><th>工单号 / 站点</th><th>违规标签与累犯</th><th>Google 实名付费方</th><th>联盟三元组 (防误封母号)</th><th>五态进度 / 金额</th></tr></thead>
              <tbody id="bgv6-tbody"></tbody>
            </table>
          </div>
          <aside class="bgv6-glass-pane" id="bgv6-detail-pane" aria-label="双截图取证与五态处置面板"></aside>
        </div>
      </div>
      <div class="bgv6-modal-bg" id="bgv6-dossier-modal" hidden onclick="if(event.target===this)closeBrandDossierModal()">
        <div class="bgv6-modal-card" role="dialog" aria-modal="true" aria-labelledby="bgv6-modal-title">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
            <h2 id="bgv6-modal-title" style="font-size:15px;font-weight:600;margin:0;">官方英文拒付清退申诉函与违规客终止函</h2>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn-pill primary sm" onclick="copyBrandDossierText()">一键复制申诉函</button>
              <a class="btn-pill sm" id="bgv6-print-link" target="_blank" rel="noopener noreferrer" style="text-decoration:none;">打开可打印 HTML/PDF 证据包 ↗</a>
              <button class="btn-pill sm" onclick="closeBrandDossierModal()">关闭</button>
            </div>
          </div>
          <pre id="bgv6-modal-pre" class="bgv6-pre"></pre>
        </div>
      </div>`;
  }

  function renderLedger() {
    const k = state.kpis || {}, b = state.budget || {}, box = document.getElementById("bgv6-ledger-strip");
    if (!box) return;
    const items = [
      ["待处置 P0 劫持工单", `${k.active_p0_count || 0} 单`, `盗用展示横幅洗白 ${k.banner_laundering_count || 0} 单`],
      ["零点击排己锁定", `${k.zero_click_flagged_count || 0} 单`, `Sub-ID 精准保母号 ${k.sub_id_surgical_count || 0} 单`],
      ["在途预估月佣金漏损", `$${Number(k.est_monthly_bleed_usd || 0).toLocaleString()}`, "未结案 P0/P1 月度风险敞口"],
      ["累计已冲回追回佣金", `$${Number(k.recovered_clawback_usd || 0).toLocaleString()}`, `月预算 $${Number(b.spend_month_usd || 0).toFixed(2)} / $${Number(b.monthly_workspace_cap_usd || 220).toFixed(0)}`],
    ];
    box.innerHTML = items.map(([l, v, s]) => `<div class="bgv6-ledger-cell"><div class="bgv6-ledger-lbl">${esc(l)}</div><div class="bgv6-ledger-val mono">${esc(v)}</div><div class="bgv6-ledger-sub">${esc(s)}</div></div>`).join("");
    const bBadge = document.getElementById("bgv6-budget-badge");
    if (bBadge) bBadge.textContent = `月度硬熔断 $${Number(b.spend_month_usd || 0).toFixed(2)} / $${Number(b.monthly_workspace_cap_usd || 220).toFixed(0)}`;
  }

  async function ensureDossier(caseId) {
    const key = `${activeSlot()}:${caseId}`;
    if (state.dossierCache[key]) return state.dossierCache[key];
    const resp = await fetch(`/api/v6/brand-cases/${encodeURIComponent(caseId)}/dossier?workspace=${encodeURIComponent(activeSlot())}`);
    if (!resp.ok) return null;
    return (state.dossierCache[key] = await resp.json());
  }

  async function renderDetail(c) {
    const pane = document.getElementById("bgv6-detail-pane");
    if (!pane) return;
    if (!c) { pane.innerHTML = `<div style="color:var(--ink-muted);font-size:13px;">点击左侧任意违规工单查看双截图取证与英文拒付申诉函</div>`; return; }
    const writer = isWriter();
    const bannerAlert = c.banner_misuse_detected ? `<div class="bgv6-alert-strip">识破洗白手法：盗用展示横幅素材 <span class="mono">#${esc(c.creative_id || "Banner")}</span> 掩护付费搜索直跳官网竞价</div>` : "";
    const linked = (c.linked_case_ids || []).length ? `<div style="font-size:12px;color:var(--ink-secondary);margin-top:6px;">跨国串案关联：<span class="mono">${esc(c.linked_case_ids.join(", "))}</span></div>` : "";
    pane.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap;">
        <div><h3 style="font-size:14px;font-weight:600;margin:0;">取证详情 · <span class="mono">${esc(c.case_id)}</span></h3>
        <div style="font-size:12px;color:var(--ink-secondary);margin-top:2px;">${esc(c.market)} (${esc(c.market_label)}) · 展示域 <span class="mono">${esc(c.display_domain)}</span></div></div>
        <span class="pill ${stateTone(c.status)}">${esc(c.status_label)}</span>
      </div>
      ${bannerAlert}
      <div class="bgv6-shots-stack" id="bgv6-shots-box"><div style="font-size:12px;color:var(--ink-muted);">正在加载双截图存证卡…</div></div>
      <div class="bgv6-kv-list">
        <div><span>实名付费方</span><strong class="mono">${esc(c.verified_payer_name || "—")} (${esc(c.verified_payer_country || "—")})</strong></div>
        <div><span>联盟归因三元组</span><strong class="mono">${esc(c.network)} / #${esc(c.publisher_id || "—")} / Sub:${esc(c.sub_id || "Direct")}</strong></div>
        <div><span>流水号 / 计划 ID</span><strong class="mono">ref=${esc(c.click_ref || "—")} · gad=${esc(c.gad_campaign_id || "—")}</strong></div>
      </div>
      ${linked}
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
        <button class="btn-pill primary sm" onclick="openBrandDossierModal('${esc(c.case_id)}')">生成英文拒付清退函</button>
        ${writer ? `<button class="btn-pill sm" onclick="previewBrandCaseAlert('${esc(c.case_id)}')">预览飞书/邮件告警</button>` : ""}
      </div>
      ${writer ? `<div class="bgv6-transition-box">
        <div style="font-size:12px;font-weight:600;margin-bottom:6px;">五态工单流转与实追回佣金入账</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
          <input type="number" id="bgv6-rec-usd" min="0" step="10" value="${Number(c.recovered_usd || c.est_bleed_usd || 0)}" aria-label="追回佣金美元" style="width:96px;" />
          <button class="btn-pill sm" onclick="updateBrandCaseState('${esc(c.case_id)}','CONFIRMED_VIOLATION')">确认违规</button>
          <button class="btn-pill sm" onclick="updateBrandCaseState('${esc(c.case_id)}','NOTICE_SENT')">已发申诉</button>
          <button class="btn-pill sm" onclick="updateBrandCaseState('${esc(c.case_id)}','CLAWBACK_RESOLVED')">已追回清退</button>
          <button class="btn-pill sm" onclick="updateBrandCaseState('${esc(c.case_id)}','WHITELIST_DISMISSED')">误报加白</button>
        </div></div>` : ""}`;
    const dossier = await ensureDossier(c.case_id);
    const shotsBox = document.getElementById("bgv6-shots-box");
    if (shotsBox && dossier && state.selectedId === c.case_id) {
      shotsBox.innerHTML = `<img src="${dossier.serp_data_uri}" alt="SERP 与并行追踪归因截图" class="bgv6-shot-img" /><img src="${dossier.transparency_data_uri}" alt="Google 实名认证付费主体核验截图" class="bgv6-shot-img" />`;
    }
  }

  function renderTable() {
    const tbody = document.getElementById("bgv6-tbody");
    if (!tbody) return;
    if (!state.cases.length) {
      tbody.innerHTML = `<tr><td colspan="5" style="color:var(--ink-muted);padding:18px;">当前筛选条件下暂无违规工单</td></tr>`;
      renderDetail(null);
      return;
    }
    if (!state.selectedId || !state.cases.some(c => c.case_id === state.selectedId)) state.selectedId = state.cases[0].case_id;
    tbody.innerHTML = state.cases.map(c => {
      const cls = c.case_id === state.selectedId ? ' class="bgv6-row-selected"' : "";
      const tags = [
        `<span class="pill ${c.severity === "P0" ? "err" : "warn"}">${esc(c.violation_label)}</span>`,
        c.repeat_count > 1 ? `<span class="pill err">${esc(c.repeat_count)}次累犯</span>` : "",
        c.banner_misuse_detected ? `<span class="pill warn">盗用横幅 #${esc(c.creative_id || "Banner")}</span>` : "",
        c.parent_account_protected ? `<span class="pill blue">Sub-ID 保母号</span>` : "",
      ].filter(Boolean).join(" ");
      const triple = `${c.network || "Direct"}${c.publisher_id ? " · #" + c.publisher_id : ""}${c.sub_id ? " / Sub:" + c.sub_id : ""}`;
      const money = c.status === "CLAWBACK_RESOLVED" ? `已追回 $${Number(c.recovered_usd || 0).toLocaleString()}` : `预估漏损 $${Number(c.est_bleed_usd || 0).toLocaleString()}`;
      return `<tr${cls} onclick="selectBrandCaseV6('${esc(c.case_id)}')" style="cursor:pointer;">
        <td><strong class="mono">${esc(c.case_id)}</strong><br/><span class="mono" style="color:var(--ink-secondary);">${esc(c.market_tier)} · ${esc(c.market)} · "${esc(c.keyword)}"</span></td>
        <td><div style="display:flex;gap:4px;flex-wrap:wrap;">${tags}</div></td>
        <td><strong>${esc(c.verified_payer_name || "—")}</strong><br/><span style="color:var(--ink-muted);">${esc(c.verified_payer_country || "—")}${c.price_text ? " · " + esc(c.price_text) : ""}</span></td>
        <td><strong>${esc(triple)}</strong><br/><span class="mono" style="color:var(--ink-muted);">gad=${esc(c.gad_campaign_id || "—")}</span></td>
        <td><span class="pill ${stateTone(c.status)}">${esc(c.status_label)}</span><br/><span class="mono">${esc(money)}</span></td>
      </tr>`;
    }).join("");
    renderDetail(state.cases.find(c => c.case_id === state.selectedId) || null);
  }

  window.refreshBrandCasesV6 = async function () {
    renderShell();
    const chipBox = document.getElementById("bgv6-mkt-chips");
    if (chipBox) chipBox.innerHTML = NINE_MKTS.map(([code, lbl]) => `<button type="button" class="bgv6-chip${state.market === code ? " active" : ""}" onclick="setBrandCaseFilter('market','${code}')">${esc(lbl)}</button>`).join("");
    ["bgv6-sweep-btn", "bgv6-intake-btn"].forEach(id => { const el = document.getElementById(id); if (el) el.style.display = isWriter() ? "" : "none"; });
    try {
      const qs = new URLSearchParams({ market: state.market, network: state.network, status: state.status });
      const resp = await fetch(`/api/v6/brand-cases/summary?${qs.toString()}`);
      if (!resp.ok) return;
      const data = await resp.json();
      state.cases = data.cases || []; state.kpis = data.kpis || {}; state.budget = data.monthly_budget || {};
      const badge = document.getElementById("bgv6-source-badge");
      if (badge) {
        const isDemo = data.data_source_mode === "demo_sandbox_benchmark";
        badge.textContent = isDemo ? "演练基准案 (含 TIAN, YU 真案复刻)" : "当前槽位实测工单库";
        badge.className = isDemo ? "pill warn" : "pill ok";
      }
      renderLedger();
      renderTable();
    } catch (_e) { /* offline safe */ }
  };

  window.setBrandCaseFilter = (kind, val) => { state[kind] = val; window.refreshBrandCasesV6(); };
  window.selectBrandCaseV6 = caseId => { state.selectedId = caseId; renderTable(); };
  window.toggleBrandCaseIntake = force => { const b = document.getElementById("bgv6-intake-box"); if (b) b.hidden = typeof force === "boolean" ? !force : !b.hidden; };
  window.submitBrandCaseIntake = async function () {
    if (!isWriter()) { showToast("访客角色为只读"); return; }
    const val = id => document.getElementById(id)?.value || "";
    const payload = { market: val("bgv6-in-market") || "US", ad_slot_type: val("bgv6-in-slot") || "text_ad", keyword: val("bgv6-in-kw") || "momcozy", display_domain: val("bgv6-in-domain") || "www.momcozy.com", verified_payer_name: val("bgv6-in-payer"), verified_payer_country: val("bgv6-in-country"), price_text: val("bgv6-in-price"), sub_id: val("bgv6-in-subid"), ad_url: val("bgv6-in-url"), allow_network: false };
    const resp = await fetch("/api/v6/brand-cases/triage-create", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { showToast(data.detail || "建单失败"); return; }
    if (!data.case_created) { showToast("命中官方认证白名单，已零点击排己跳过"); return; }
    state.selectedId = data.case.case_id; window.toggleBrandCaseIntake(false); showToast(`已生成工单 ${data.case.case_id}`);
    await window.refreshBrandCasesV6();
  };
  window.runBrandCases9MarketSweep = async function () {
    if (!isWriter()) { showToast("访客角色为只读"); return; }
    const mkts = state.market === "ALL" ? NINE_MKTS.slice(1).map(x => x[0]) : [state.market];
    const resp = await fetch("/api/v6/brand-cases/sweep-9markets", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ markets: mkts, max_cost_usd: 0 }) });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { showToast(data.detail || "巡检失败"); return; }
    showToast(`9国初筛完成：新建 ${data.cases_created || 0} 单 · 零点击排己跳过 ${data.skipped_official_count || 0} 条`);
    await window.refreshBrandCasesV6();
  };
  window.updateBrandCaseState = async function (caseId, nextState) {
    const rec = parseFloat(document.getElementById("bgv6-rec-usd")?.value || "0");
    const body = { status: nextState, recovered_usd: nextState === "CLAWBACK_RESOLVED" ? (Number.isFinite(rec) ? rec : 0) : undefined };
    const resp = await fetch(`/api/v6/brand-cases/${encodeURIComponent(caseId)}/transition`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!resp.ok) { showToast("状态更新失败"); return; }
    delete state.dossierCache[`${activeSlot()}:${caseId}`]; showToast(`工单 ${caseId} 已更新`);
    await window.refreshBrandCasesV6();
  };
  window.openBrandDossierModal = async function (caseId) {
    const d = await ensureDossier(caseId);
    if (!d) { showToast("读取拒付证据包失败"); return; }
    document.getElementById("bgv6-modal-title").textContent = `英文官方拒付清退函 · ${d.case_id} (${d.network})`;
    document.getElementById("bgv6-modal-pre").textContent = `${d.network_clawback_letter_en}\n\n${"=".repeat(68)}\n\n${d.publisher_termination_notice_en}`;
    document.getElementById("bgv6-print-link").href = `/api/v6/brand-cases/${encodeURIComponent(caseId)}/dossier?format=html&workspace=${encodeURIComponent(activeSlot())}`;
    document.getElementById("bgv6-dossier-modal").hidden = false;
  };
  window.closeBrandDossierModal = () => { const m = document.getElementById("bgv6-dossier-modal"); if (m) m.hidden = true; };
  window.copyBrandDossierText = () => { navigator.clipboard?.writeText(document.getElementById("bgv6-modal-pre")?.textContent || ""); showToast("英文拒付申诉函已复制"); };
  window.exportBrandCasesCsv = () => window.open(`/api/v6/brand-cases/export-csv?workspace=${encodeURIComponent(activeSlot())}`);
  window.previewBrandCaseAlert = async function (caseId) {
    const resp = await fetch("/api/v6/brand-cases/alert", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ case_id: caseId, dry_run: true }) });
    const data = await resp.json().catch(() => null);
    if (data && typeof openDrawer === "function") openDrawer(`多渠道告警预览 · ${caseId}`, "飞书卡片 / Teams / 邮件摘要 (默认零外发安全预览)", [["模式", "本地安全预览"], ["工单号", caseId]], JSON.stringify(data, null, 2), true);
  };

  renderShell();
  document.addEventListener("click", e => {
    if (e.target.closest && e.target.closest("[data-slot]")) {
      const sec = document.getElementById("sub-02-brandguard");
      if (sec && sec.style.display !== "none") setTimeout(() => window.refreshBrandCasesV6(), 120);
    }
  });
})();
