/* AD-Growth v6.0.0-beta1 Stitch 08.2: Competitor Dual-Caliber Creative Velocity & Dual-Source Product Launch Radar */
(function () {
  "use strict";
  const state = { cadence: "weekly", data: null };
  const esc = v => (typeof escapeHtml === "function" ? escapeHtml(v) : String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const activeSlot = () => (typeof workspaceSlot !== "undefined" && workspaceSlot ? workspaceSlot : "na_main");
  const activeCategory = () => {
    const raw = typeof window.activeCategoryId === "string" && window.activeCategoryId ? window.activeCategoryId : "baby_monitor_bm04";
    return raw === "ALL" ? "baby_monitor_bm04" : raw;
  };
  const isWriter = () => (typeof currentUserRole === "string" ? currentUserRole : "admin") !== "guest";
  const isVisible = () => {
    const view = document.getElementById("view-category"), sub = document.getElementById("sub-03-velocity");
    return Boolean(view && view.classList.contains("active") && sub && sub.style.display !== "none");
  };

  function installSub03Bridge() {
    window.switchSub03 = function (tab, btn) {
      ["matrix", "velocity", "content", "compliance", "radar", "voc"].forEach(name => {
        const el = document.getElementById(`sub-03-${name}`);
        if (el) el.style.display = name === tab ? "" : "none";
      });
      document.querySelectorAll("#sub-03-seg .seg-item").forEach(b => b.classList.remove("active"));
      const targetBtn = btn || document.querySelector(`#sub-03-seg .seg-item[data-sub03="${tab}"]`);
      if (targetBtn) targetBtn.classList.add("active");
      if (tab === "velocity") window.refreshVelocityLaunchV6();
      if (tab === "compliance" && typeof refreshComplianceLogs === "function") refreshComplianceLogs();
      if (tab === "radar" && typeof refreshRadarSummary === "function") refreshRadarSummary();
      if (tab === "voc" && typeof refreshVocSummary === "function") refreshVocSummary();
    };
    window.openContentFactory = function (skuCode = "", persona = "", market = "") {
      if (typeof switchView === "function") switchView("category");
      window.switchSub03("content", document.querySelector('#sub-03-seg .seg-item[data-sub03="content"]'));
      if (skuCode && document.getElementById("cf-sku")) document.getElementById("cf-sku").value = skuCode;
      if (persona && document.getElementById("cf-persona")) document.getElementById("cf-persona").value = persona;
      if (market && typeof setContentFactoryMarket === "function") setContentFactoryMarket(market);
    };
    window.openComplianceAuditor = function (prefillText = "") {
      if (typeof switchView === "function") switchView("category");
      window.switchSub03("compliance", document.querySelector('#sub-03-seg .seg-item[data-sub03="compliance"]'));
      if (prefillText && document.getElementById("cmp-text")) document.getElementById("cmp-text").value = prefillText;
    };
  }

  function renderShell() {
    const mount = document.getElementById("velocity-launch-v6-mount");
    if (!mount || mount.dataset.rendered) return;
    mount.dataset.rendered = "1";
    mount.innerHTML = `
      <div class="vl6-wrap">
        <div class="vl6-header-bar">
          <div class="vl6-title-group">
            <h2 class="vl6-page-title">竞对投放变化率与新品雷达</h2>
            <span class="vl6-tag vl6-tag-neutral" id="vl6-mode-tag">沙盒基准</span>
            <span class="vl6-tag vl6-tag-neutral mono" id="vl6-budget-tag">月预算 $0.00 / $220</span>
          </div>
          <div class="vl6-controls">
            <div class="segmented" role="group" aria-label="统计周期" id="vl6-cadence-seg">
              <button type="button" class="seg-item active" data-cadence="weekly" onclick="setVelocityCadence('weekly')">按周快照</button>
              <button type="button" class="seg-item" data-cadence="daily_promo" onclick="setVelocityCadence('daily_promo')">大促按日</button>
            </div>
            <label class="vl6-btn vl6-writer-only" id="vl6-csv-lbl">导入快照 CSV<input type="file" accept=".csv" style="display:none" onchange="uploadVelocitySnapshotCsv(event)" /></label>
            <button type="button" class="vl6-btn vl6-btn-strong" id="vl6-refresh-btn" onclick="triggerLaunchRadarRefresh()">立即更新快照</button>
          </div>
        </div>
        <div class="vl6-ledger" id="vl6-ledger-strip"></div>
        <div class="vl6-split-68-32">
          <article class="vl6-panel">
            <div class="vl6-panel-hd">
              <h3 class="vl6-sec-title">核心竞对近 8 周上新趋势（实线：去重真新片 / 虚线：广告组实例）</h3>
              <span class="vl6-tag vl6-tag-danger mono" id="vl6-surge-badge">监测中</span>
            </div>
            <div class="vl6-chart-box" id="vl6-chart-box"></div>
            <div class="vl6-alert-row" id="vl6-alert-row"></div>
          </article>
          <article class="vl6-panel vl6-format-panel">
            <div>
              <div class="vl6-panel-hd"><h3 class="vl6-sec-title">素材形态与存活结构</h3><span class="vl6-meta-note">近 30 天</span></div>
              <div class="vl6-bars" id="vl6-format-bars"></div>
            </div>
            <div class="vl6-evergreen-foot"><span>45天以上常青片占比</span><strong class="mono" id="vl6-evergreen-val">18.4%</strong></div>
          </article>
        </div>
        <section class="vl6-panel vl6-table-panel">
          <div class="vl6-table-hd"><h3 class="vl6-sec-title">官网与新落地页新品捕获清单</h3><span class="vl6-meta-note mono" id="vl6-launch-count">新捕获 0 款</span></div>
          <div class="table-scroll">
            <table class="vl6-table">
              <thead><tr><th>新品型号</th><th>首发定价</th><th>捕获来源</th><th>核心升级与投放动态</th><th style="text-align:right;">快捷分发</th></tr></thead>
              <tbody id="vl6-launch-tbody"></tbody>
            </table>
          </div>
        </section>
      </div>`;
  }

  function polyPoints(values, maxVal) {
    const n = Math.max(1, values.length), cap = Math.max(10, maxVal);
    return values.map((v, idx) => [n === 1 ? 300 : Math.round(32 + (idx * 538) / (n - 1)), Math.max(18, Math.min(130, Math.round(126 - (Math.max(0, Number(v || 0)) / cap) * 102)))]);
  }

  function renderSvgChart(data) {
    const box = document.getElementById("vl6-chart-box");
    if (!box) return;
    const periods = data.periods || [], brands = data.brands || [];
    const own = brands.find(b => b.is_own_brand) || brands[1] || { brand_name: "Momcozy", series: [] };
    const rivals = brands.filter(b => !b.is_own_brand);
    const lead = rivals[0] || brands[0] || { brand_name: "eufy Baby", series: [] }, peer = rivals[1] || null;
    const leadInst = (lead.series || []).map(x => x.added_ad_instances), leadUniq = (lead.series || []).map(x => x.added_unique_creatives);
    const ownUniq = (own.series || []).map(x => x.added_unique_creatives), peerUniq = peer ? (peer.series || []).map(x => x.added_unique_creatives) : [];
    const maxVal = Math.max(20, ...leadInst, ...leadUniq, ...ownUniq, ...peerUniq);
    const pInst = polyPoints(leadInst, maxVal), pLead = polyPoints(leadUniq, maxVal), pOwn = polyPoints(ownUniq, maxVal), pPeer = peerUniq.length ? polyPoints(peerUniq, maxVal) : [];
    const toAttr = pts => pts.map(([x, y]) => `${x},${y}`).join(" ");
    const lastLead = pLead[pLead.length - 1] || [570, 54], lastOwn = pOwn[pOwn.length - 1] || [570, 84];
    const xLabels = periods.map((p, idx) => `<text x="${periods.length <= 1 ? 300 : Math.round(32 + (idx * 538) / (periods.length - 1))}" y="148" text-anchor="middle" class="vl6-axis-lbl">${esc(p)}</text>`).join("");
    const leadLast = lead.latest || { added_unique_creatives: 0, added_ad_instances: 0 };

    box.innerHTML = `
      <svg viewBox="0 0 600 156" class="vl6-svg" role="img" aria-label="核心竞对近8周双口径上新趋势折线图">
        <line x1="26" y1="28" x2="576" y2="28" class="vl6-grid-line" /><line x1="26" y1="77" x2="576" y2="77" class="vl6-grid-line" /><line x1="26" y1="126" x2="576" y2="126" class="vl6-grid-line" />
        ${pInst.length ? `<polyline fill="none" class="vl6-line-danger-dash" points="${toAttr(pInst)}" />` : ""}
        ${pLead.length ? `<polyline fill="none" class="vl6-line-danger" points="${toAttr(pLead)}" />` : ""}
        ${pOwn.length ? `<polyline fill="none" class="vl6-line-own" points="${toAttr(pOwn)}" />` : ""}
        ${pPeer.length ? `<polyline fill="none" class="vl6-line-peer" points="${toAttr(pPeer)}" />` : ""}
        <circle cx="${lastLead[0]}" cy="${lastLead[1]}" r="4" class="vl6-dot-danger" /><circle cx="${lastOwn[0]}" cy="${lastOwn[1]}" r="4" class="vl6-dot-own" />
        ${xLabels}
      </svg>
      <div class="vl6-legend mono">
        <span class="vl6-leg-danger">● ${esc(lead.brand_name)}（本期 ${Number(leadLast.added_unique_creatives || 0)} 新片 / ${Number(leadLast.added_ad_instances || 0)} 实例）</span>
        <span class="vl6-leg-own">● ${esc(own.brand_name)}（基准）</span>
        ${peer ? `<span class="vl6-leg-peer">● ${esc(peer.brand_name)}</span>` : ""}
      </div>`;
  }

  const sourceTagClass = code => (code === "DUAL_SOURCE_CONFIRMED" ? "vl6-tag-danger" : (code === "SITE_NEW_ONLY" ? "vl6-tag-warn" : "vl6-tag-info"));

  function renderView(data) {
    renderShell();
    const k = data.kpis || {}, fmt = data.format_structure || {}, b = data.budget || {}, lr = data.launch_radar || {}, launches = lr.launches || [];
    const modeTag = document.getElementById("vl6-mode-tag");
    if (modeTag) modeTag.textContent = data.data_source_mode === "persisted_snapshots" ? "实测快照" : "演练基准";
    const bTag = document.getElementById("vl6-budget-tag");
    if (bTag) bTag.textContent = `月预算 $${Number(b.spend_month_usd || 0).toFixed(2)} / $${Number(b.monthly_workspace_cap_usd || 220).toFixed(0)}`;
    document.querySelectorAll(".vl6-writer-only").forEach(el => { el.style.display = isWriter() ? "" : "none"; });

    const ledger = document.getElementById("vl6-ledger-strip");
    if (ledger) {
      const netSign = Number(k.lead_net_delta || 0) >= 0 ? "+" : "";
      const cells = [
        ["头号竞对双口径上新", `${k.lead_added_unique || 0} 新片 / ${k.lead_added_instances || 0} 实例`, `${k.lead_rival_brand || "—"} · 净增 ${netSign}${k.lead_net_delta || 0} 条`],
        ["单落地页 7 日变体峰值", `${k.top_lp_variants_7d || 0} 条`, k.top_lp_path || "—"],
        ["45天以上常青片占比", `${Number(k.evergreen_45d_pct || 0).toFixed(1)}%`, `竖屏视频占比 ${Number(fmt.video_pct || 0).toFixed(0)}%`],
        ["双源新品捕获", `${launches.length} 款`, `双源共振命中 ${Number(lr.dual_confirmed_count || 0)} 款`],
      ];
      ledger.innerHTML = cells.map(([l, v, s]) => `<div class="vl6-ledger-cell"><div class="vl6-ledger-lbl">${esc(l)}</div><div class="vl6-ledger-val mono">${esc(v)}</div><div class="vl6-ledger-sub mono">${esc(s)}</div></div>`).join("");
    }

    const alerts = data.alerts || [], surgeBadge = document.getElementById("vl6-surge-badge");
    if (surgeBadge) {
      surgeBadge.textContent = alerts.length ? alerts[0].title : "本期竞对投放节奏平稳";
      surgeBadge.className = `vl6-tag ${alerts.length ? "vl6-tag-danger" : "vl6-tag-ok"} mono`;
    }
    const alertRow = document.getElementById("vl6-alert-row");
    if (alertRow) alertRow.innerHTML = alerts.slice(1).map(a => `<span class="vl6-tag ${a.severity === "P0" ? "vl6-tag-danger" : "vl6-tag-warn"} mono">${esc(a.title)}</span>`).join("");

    renderSvgChart(data);

    const bars = document.getElementById("vl6-format-bars");
    if (bars) {
      const vd = Number(fmt.video_delta_pct || 0), deltaTxt = vd ? ` (${vd > 0 ? "+" : ""}${vd.toFixed(0)}%)` : "";
      const rows = [
        ["竖屏实测视频", Number(fmt.video_pct || 0), `${Number(fmt.video_pct || 0).toFixed(0)}%${deltaTxt}`, "vl6-bar-primary"],
        ["参数对比单图", Number(fmt.image_pct || 0), `${Number(fmt.image_pct || 0).toFixed(0)}%`, "vl6-bar-lapis"],
        ["轮播", Number(fmt.carousel_pct || 0), `${Number(fmt.carousel_pct || 0).toFixed(0)}%`, "vl6-bar-muted"],
      ];
      bars.innerHTML = rows.map(([lbl, pct, txt, cls]) => `<div class="vl6-bar-item"><div class="vl6-bar-top"><span>${esc(lbl)}</span><span class="mono">${esc(txt)}</span></div><div class="vl6-bar-track"><div class="vl6-bar-fill ${cls}" style="width:${Math.min(100, Math.max(0, pct))}%;"></div></div></div>`).join("");
    }
    const egEl = document.getElementById("vl6-evergreen-val");
    if (egEl) egEl.textContent = `${Number(fmt.evergreen_45d_pct || 0).toFixed(1)}%`;

    const cntEl = document.getElementById("vl6-launch-count");
    if (cntEl) cntEl.textContent = `新捕获 ${launches.length} 款`;
    const tbody = document.getElementById("vl6-launch-tbody");
    if (tbody) {
      tbody.innerHTML = launches.length ? launches.map((item, idx) => `
        <tr>
          <td class="vl6-td-strong">${esc(item.model_name)}</td>
          <td class="mono">${esc(item.price_text || "—")}</td>
          <td><span class="vl6-tag ${sourceTagClass(item.detection_source)}">${esc(item.source_label)}</span></td>
          <td class="vl6-td-note">${esc(item.highlight_note)}</td>
          <td style="text-align:right;white-space:nowrap;"><div class="vl6-row-actions">
            <button type="button" class="vl6-btn" onclick="previewLaunchFeishuCard('${esc(item.launch_id)}')">推送选品群</button>
            <button type="button" class="vl6-btn ${idx === 0 ? "vl6-btn-primary" : "vl6-btn-accent-text"}" onclick="openInterceptKeywordsDrawer('${esc(item.launch_id)}')">生成截流词单</button>
          </div></td>
        </tr>`).join("") : `<tr><td colspan="5" style="color:var(--ink-muted);padding:16px;">当前品类暂无新品异动</td></tr>`;
    }
  }

  window.refreshVelocityLaunchV6 = async function () {
    renderShell();
    const resp = await fetch(`/api/v6/velocity/summary?category_id=${encodeURIComponent(activeCategory())}&cadence=${encodeURIComponent(state.cadence)}`, { headers: { "X-ADG-Workspace": activeSlot() } });
    if (!resp.ok) return;
    state.data = await resp.json();
    renderView(state.data);
  };

  window.setVelocityCadence = function (cadence) {
    state.cadence = cadence === "daily_promo" ? "daily_promo" : "weekly";
    document.querySelectorAll("#vl6-cadence-seg .seg-item").forEach(btn => btn.classList.toggle("active", btn.dataset.cadence === state.cadence));
    window.refreshVelocityLaunchV6();
  };

  window.uploadVelocitySnapshotCsv = async function (event) {
    const file = event?.target?.files?.[0];
    if (!file) return;
    if (!isWriter()) { if (typeof showToast === "function") showToast("访客角色为只读"); return; }
    const fd = new FormData();
    fd.append("file", file); fd.append("category_id", activeCategory()); fd.append("cadence", state.cadence);
    const resp = await fetch("/api/v6/velocity/upload-csv", { method: "POST", headers: { "X-ADG-Workspace": activeSlot() }, body: fd });
    event.target.value = "";
    const out = await resp.json().catch(() => ({}));
    if (!resp.ok) { if (typeof showToast === "function") showToast(out.detail || "快照导入失败"); return; }
    if (typeof showToast === "function") showToast(`已导入 ${out.ingested_rows || 0} 条广告快照并重算双口径差集`);
    await window.refreshVelocityLaunchV6();
  };

  window.triggerLaunchRadarRefresh = async function () {
    await window.refreshVelocityLaunchV6();
    if (typeof showToast === "function") showToast("已同步当前品类双口径快照与新品捕获清单");
  };

  window.previewLaunchFeishuCard = async function (launchId) {
    if (!isWriter()) {
      const item = ((state.data?.launch_radar?.launches) || []).find(x => x.launch_id === launchId);
      if (item && typeof openDrawer === "function") openDrawer(`选品飞书群情报预览 · ${item.model_name}`, item.source_label, [["首发定价", item.price_text], ["迎战主力款", item.counter_sku]], item.highlight_note, false);
      return;
    }
    const resp = await fetch("/api/v6/launch-radar/feishu-push", { method: "POST", headers: { "Content-Type": "application/json", "X-ADG-Workspace": activeSlot() }, body: JSON.stringify({ category_id: activeCategory(), launch_id: launchId, target_group: "merchandising", dry_run: true }) });
    const out = await resp.json().catch(() => null);
    if (!resp.ok || !out) { if (typeof showToast === "function") showToast(out?.detail || "生成选品群卡片失败"); return; }
    const l = out.launch || {};
    if (typeof openDrawer === "function") openDrawer(`推送选品飞书群预览 · ${l.model_name || launchId}`, "本地安全预览（未向外部群发送）", [["捕获来源", l.source_label || "—"], ["首发定价", l.price_text || "—"], ["对标自家款", l.counter_sku || "—"]], JSON.stringify(out.feishu_card, null, 2), true);
  };

  window.openInterceptKeywordsDrawer = async function (launchId) {
    const slot = activeSlot(), cid = activeCategory();
    const resp = await fetch(`/api/v6/launch-radar/intercept-keywords?category_id=${encodeURIComponent(cid)}&launch_id=${encodeURIComponent(launchId)}&workspace=${encodeURIComponent(slot)}`);
    const pack = await resp.json().catch(() => null);
    if (!resp.ok || !pack) { if (typeof showToast === "function") showToast("生成截流词单失败"); return; }
    const csvUrl = `/api/v6/launch-radar/export-keywords-csv?category_id=${encodeURIComponent(cid)}&launch_id=${encodeURIComponent(launchId)}&workspace=${encodeURIComponent(slot)}`;
    if (typeof openDrawer === "function") {
      const lines = (pack.keywords || []).map(r => `[${r.match_type}] ${r.keyword}  →  ${r.momcozy_counter_sku} (${r.tactical_intent} · ${r.compliant_copy_angle})`).join("\n");
      openDrawer(`新品防御截流词单 · ${pack.launch?.model_name || launchId}`, `共 ${pack.keyword_count || 0} 组合规词 · 已过品类避短与医疗红线校验`, [["对标自家款", pack.launch?.counter_sku || "—"], ["工作区槽位", slot]], lines, true);
      const body = document.getElementById("drawer-body");
      if (body) {
        const dl = document.createElement("a");
        dl.href = csvUrl; dl.className = "vl6-btn vl6-btn-primary"; dl.style.cssText = "display:inline-flex;margin-top:12px;text-decoration:none;";
        dl.textContent = `导出 ${pack.keyword_count || 0} 组词单 CSV`;
        body.appendChild(dl);
      }
    }
  };

  window.jumpToV6Axis = function (view, switchFn, tab, panelId) {
    if (typeof jumpFromTriggerHub === "function") {
      jumpFromTriggerHub("", "", "", `${view}:${switchFn}:${tab}:${panelId}`);
    }
  };

  window.renderV6CockpitStrip = function (cockpit) {
    const strip = document.getElementById("v6-cockpit-strip");
    if (!strip || !cockpit || !Array.isArray(cockpit.axes)) return;
    strip.innerHTML = cockpit.axes.map(ax => {
      const r = ax.route || {};
      const cls = ax.severity === "P0" ? "err" : (ax.severity === "P1" ? "warn" : "ok");
      return `<div class="decision-card ${cls}">
        <div>
          <div class="decision-tag">${esc(ax.badge)}</div>
          <div class="decision-title" style="margin:6px 0;">${esc(ax.title)}</div>
          <div class="decision-body">${esc(ax.summary)}</div>
        </div>
        <div><button type="button" class="btn-pill outline-blue sm" onclick="jumpToV6Axis('${esc(r.view)}','${esc(r.switch_fn)}','${esc(r.tab)}','${esc(r.panel_id)}')">${esc(r.button_label || "直达处置")}</button></div>
      </div>`;
    }).join("");
  };

  installSub03Bridge();
  renderShell();
  document.addEventListener("adg:category-changed", () => {
    if (isVisible()) window.refreshVelocityLaunchV6();
    if (typeof refreshTriggerHub === "function" && document.getElementById("view-brief")?.classList.contains("active")) refreshTriggerHub();
  });
  document.addEventListener("workspace-slot-change", () => {
    if (isVisible()) window.refreshVelocityLaunchV6();
    if (typeof refreshTriggerHub === "function" && document.getElementById("view-brief")?.classList.contains("active")) refreshTriggerHub();
  });
})();
