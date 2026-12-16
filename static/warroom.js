  let activeView = "brief";
  let caliberMode = "ceo_rmb";
  let selectedChannel = "tiktok_shop";
  let simulateP0 = false;
  let activeEventSource = null;
  let tileCache = {};
  let activeMatrixBrand = "ALL";
  let activeTicketFilter = "ALL";
  let activeConfigGroup = "ALL";

  let latestDiag = null;
  let latestSlotPlan = null;
  let latestWhitespace = [];
  let latestMismatches = [];
  let runtimeConfigData = null;
  let draftParams = {};
  let draftSkus = {};
  let drawerRawText = "";
  let drawerCopyEnabled = true;
  let latestBatchTrend = null;
  let latestActionSummary = null;
  let currentUserRole = null;

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, ch => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[ch]));
  }
  function jsStr(s) {
    return JSON.stringify(String(s ?? "")).slice(1, -1).replace(/'/g, "\\'").replace(/</g, "\\x3c");
  }
  function pctOrUnmeasured(v) {
    const n = Number(v);
    return !Number.isFinite(n) || n === 0 ? "未测" : `${v}%`;
  }
  function measuredClass(v, min, invert = false) {
    const n = Number(v);
    if (!Number.isFinite(n) || n === 0) return "";
    const bad = invert ? n > min : n < min;
    return bad ? "bad" : "ok";
  }

  async function readJsonOrToast(resp, actionLabel) {
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const detail = typeof data.detail === "string" ? data.detail : "";
      showToast(`${actionLabel}失败: ` + (data.error || detail || `HTTP ${resp.status}`));
      return null;
    }
    return data;
  }

  function showToast(msg) {
    const t = document.getElementById("toast");
    t.textContent = msg;
    t.classList.add("show");
    setTimeout(() => t.classList.remove("show"), 2400);
  }

  // ==================== LIGHT / MATTE DARK THEME ====================
  function setTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("ad_growth_theme", theme);
    document.getElementById("theme-light").classList.toggle("active", theme === "light");
    document.getElementById("theme-dark").classList.toggle("active", theme === "dark");
  }

  // ==================== VIEW ROUTER ====================
  function switchView(viewId) {
    activeView = viewId;
    document.querySelectorAll(".view-section").forEach(s => s.classList.remove("active"));
    document.getElementById(`view-${viewId}`)?.classList.add("active");
    document.querySelectorAll(".nav-link").forEach(b => b.classList.remove("active"));
    document.getElementById(`nav-${viewId}`)?.classList.add("active");
    window.scrollTo({ top: 0, behavior: "smooth" });

    if (viewId === "category" && Object.keys(tileCache).length === 0) {
      startCategoryStream("whole_category");
    }
    if (viewId === "category") loadCategoryIntel();
    updateDirtyDock(); if (viewId === "config") loadRuntimeConfig();
  }

  function setCaliber(mode) {
    caliberMode = mode;
    document.getElementById("cal-ceo").classList.toggle("active", mode === "ceo_rmb");
    document.getElementById("cal-exec").classList.toggle("active", mode === "exec_usd");
    renderBriefView();
    updateRollbackAlertPill();
  }

  function setChannel(ch, btn) {
    selectedChannel = ch;
    document.querySelectorAll("#channel-seg .seg-item").forEach(b => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    refreshLeftBrain();
  }

  function toggleP0Simulation() {
    simulateP0 = !simulateP0;
    const btn = document.getElementById("btn-p0-sim");
    btn.classList.toggle("outline-blue", simulateP0);
    btn.textContent = simulateP0 ? "退出 P0-HALT 演练" : "演练 L0 熔断";
    refreshLeftBrain();
  }

  // ==================== SLIDE-OVER FIELD NOTE DRAWER ====================
  function openDrawer(title, subtitle, kvPairs, rawContent, isMarkdown = false, options = {}) {
    document.getElementById("drawer-title").textContent = title;
    document.getElementById("drawer-sub").textContent = subtitle;
    drawerRawText = typeof rawContent === "string" ? rawContent : JSON.stringify(rawContent, null, 2);
    drawerCopyEnabled = options?.allowCopy !== false;
    const copyBtn = document.getElementById("drawer-copy-btn");
    if (copyBtn) copyBtn.style.display = drawerCopyEnabled ? "" : "none";
    const kvHtml = (kvPairs && kvPairs.length)
      ? `<div class="kv-grid">${kvPairs.map(([k, v]) => `<div class="kv-box"><div class="kpi-label">${escapeHtml(k)}</div><div style="font-size:13.5px;font-weight:600;margin-top:3px;word-break:break-word;">${escapeHtml(v)}</div></div>`).join("")}</div>`
      : "";
    document.getElementById("drawer-body").innerHTML = `
      ${kvHtml}
      <div class="tile-hd-mono" style="margin-top:8px;">${isMarkdown ? "MARKDOWN & ONTOLOGY OUTPUT" : "STRUCTURED PAYLOAD (JSON)"}</div>
      <div class="raw-block">${escapeHtml(drawerRawText)}</div>
    `;
    document.getElementById("drawer-bg").classList.add("open");
  }
  function closeDrawer() { document.getElementById("drawer-bg").classList.remove("open"); }
  function copyDrawerRaw() {
    if (!drawerCopyEnabled) { showToast("合规 veto：禁止复制该 BD Brief"); return; }
    navigator.clipboard?.writeText(drawerRawText); showToast("已复制到剪贴板");
  }

  // ==================== 01: MORNING DECISION BRIEF ====================
  function renderBriefView() {
    if (!latestDiag || !latestSlotPlan) return;
    const acc = latestDiag.account_summary;
    const l0 = latestDiag.l0_gate;
    const rec = latestDiag.l0_reconciliation;
    const econ = latestSlotPlan.economics_gate;
    const bs = latestSlotPlan.budget_split;
    const sm = latestSlotPlan.slot_math;
    const p0Cnt = latestDiag.tickets.filter(t => t.priority.includes("P0")).length;

    // L0 Pill
    const l0Pill = document.getElementById("brief-l0-pill");
    if (l0.p0_halt) {
      l0Pill.className = "pill err";
      l0Pill.textContent = `P0-HALT 熔断 · G2差异 ${l0.metrics.order_discrepancy_pct}%`;
    } else {
      l0Pill.className = "pill ok";
      l0Pill.textContent = rec ? `G2 真实对账正常 (${rec.order_discrepancy_pct}%)` : `L0 健康 · EQ ${l0.metrics.purchase_eq}`;
    }

    // Poster-Scale KPIs
    const kpiGrid = document.getElementById("brief-kpi-grid");
    if (caliberMode === "ceo_rmb") {
      const c = econ.caliber_ceo_rmb;
      kpiGrid.innerHTML = `
        <div class="kpi-tile">
          <div class="kpi-label">CEO 全域 Halo MER</div>
          <div class="kpi-big num" style="color:${acc.ceo_halo_mer >= c.ceo_mer_benchmark ? 'var(--ok-ink)' : 'var(--err-ink)'}">${acc.ceo_halo_mer}x</div>
          <div class="kpi-foot">${escapeHtml(acc.ceo_roas_band)} · 含 Amazon 外溢 ${c.amazon_halo_multiplier}x ${trendChip(latestBatchTrend?.delta_ceo_halo_mer, "x")}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">全口径新客 CAC (RMB)</div>
          <div class="kpi-big num" style="color:${acc.ceo_full_cac_rmb <= c.ceo_cac_ceiling_rmb ? 'var(--ink)' : 'var(--warn-ink)'}">¥${acc.ceo_full_cac_rmb}</div>
          <div class="kpi-foot">CEO 上限 ≤ ¥${c.ceo_cac_ceiling_rmb} · LTV/CAC ${c.ltv_to_cac_ratio}x ${trendChip(latestBatchTrend?.delta_ceo_full_cac_rmb, "", true, "¥")}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">今日 P0 必办告警</div>
          <div class="kpi-big num" style="color:${p0Cnt > 0 ? 'var(--err-ink)' : 'var(--ok-ink)'}">${p0Cnt}</div>
          <div class="kpi-foot">共诊断 ${acc.ads_evaluated} 条在投广告 · 落地页断层 ${latestMismatches.length} 条 ${trendChip(latestBatchTrend?.delta_lpv_rate_pct, "%", false, "", "LPV")}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">L0 G2 三方订单差异率</div>
          <div class="kpi-big num" style="color:${l0.p0_halt ? 'var(--err-ink)' : 'var(--ink)'}">${l0.metrics.order_discrepancy_pct}%</div>
          <div class="kpi-foot">${rec ? `实测 ${rec.platform.toUpperCase()} · ${rec.direction}` : "默认基线 · 可上传真实订单表"} ${trendChip(latestBatchTrend?.delta_lpv_rate_pct, "%", false, "", "LPV")}</div>
        </div>
      `;
    } else {
      const u = econ.caliber_exec_usd;
      kpiGrid.innerHTML = `
        <div class="kpi-tile">
          <div class="kpi-label">平台直接归因 ROAS (USD)</div>
          <div class="kpi-big num" style="color:var(--action)">${acc.exec_aggregate_roas}x</div>
          <div class="kpi-foot">花 $${acc.total_spend_usd} / 销 $${acc.total_revenue_usd} (SUM铁律) ${trendChip(latestBatchTrend?.delta_exec_roas, "x")}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">${econ.sku.sku_code} 考核锚点 TCPL</div>
          <div class="kpi-big num">$${u.tcpl_anchor_usd}</div>
          <div class="kpi-foot">保本 CPA $${u.breakeven_cpa_usd} · 止血 &lt; ${u.ad_stop_loss_roas_2d}x ${trendChip(latestBatchTrend?.delta_lpv_rate_pct, "%", false, "", "LPV")}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">${selectedChannel} 净毛利率</div>
          <div class="kpi-big num" style="color:${econ.margin_locked ? 'var(--err-ink)' : 'var(--ok-ink)'}">${u.effective_margin_pct}%</div>
          <div class="kpi-foot">渠道目标 ROAS ≥ ${u.target_roas}x ${trendChip(latestBatchTrend?.delta_exec_roas, "x", false, "", "ROAS")}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">Testing 池空余槽位</div>
          <div class="kpi-big num">${sm.open_slots_available} <span style="font-size:18px;color:var(--ink-muted)">/ ${sm.max_testing_slots}</span></div>
          <div class="kpi-foot">Day 7 Fair Share 淘汰线 $${sm.day7_fair_share_min_spend_usd} ${trendChip(latestBatchTrend?.delta_lpv_rate_pct, "%", false, "", "LPV")}</div>
        </div>
      `;
    }

    // Visual Ratio Strip
    document.getElementById("brief-ratio-label").textContent = `${bs.scaling_ratio_pct}% SCALING ($${bs.scaling_80_daily_usd}) · ${bs.testing_ratio_pct}% TESTING ($${bs.testing_20_daily_usd})`;
    document.getElementById("brief-ratio-strip").innerHTML = `
      <div class="ratio-seg" style="width:${bs.scaling_ratio_pct}%;background:var(--ink);"></div>
      <div class="ratio-seg" style="width:${bs.testing_ratio_pct}%;background:var(--action);"></div>
    `;
    document.getElementById("brief-ratio-legend").innerHTML = `
      <span><strong>● Scaling 放量池 (${bs.scaling_ratio_pct}%)</strong>：日预算 $${bs.scaling_80_daily_usd}，5 天安全放量上限 $${bs.safe_5d_scaling_plus20_usd} (+${bs.safe_5d_scale_step_pct}%)</span>
      <span><strong style="color:var(--action)">● Testing 测新池 (${bs.testing_ratio_pct}%)</strong>：日预算 $${bs.testing_20_daily_usd}，最大并发 ${sm.max_testing_slots} 条（当前空余 ${sm.open_slots_available} 槽）</span>
    `;

    // Today's Top 3 Decisions
    const topTicket = latestDiag.tickets[0];
    const topWs = latestWhitespace[0];
    const topCompetitor = topWs ? ((topWs.dominant_competitors || ["Eufy"])[0]) : "Eufy";
    const d1Cls = topTicket && topTicket.priority.includes("P0") ? "err" : "ok";
    const d2Cls = econ.gate_passed ? "ok" : "err";

    document.getElementById("brief-decisions-grid").innerHTML = `
      <div class="decision-card ${d1Cls}">
        <div>
          <div class="decision-tag">DECISION 01 · 账户最高优先止损</div>
          <div class="decision-title" style="margin:6px 0;">${escapeHtml(topTicket ? `${topTicket.ad_id} · ${topTicket.priority}` : "全部广告健康")}</div>
          <div class="decision-body">${escapeHtml(topTicket ? topTicket.five_part_contract["4_smallest_action"] : "当前无紧急止损工单。")}</div>
        </div>
        <div><button class="btn-pill outline-blue sm" onclick="switchView('tickets')">进入 G0–G8 工单台 →</button></div>
      </div>

      <div class="decision-card ${d2Cls}">
        <div>
          <div class="decision-tag">DECISION 02 · 货盘毛利与槽位排期</div>
          <div class="decision-title" style="margin:6px 0;">${econ.gate_passed ? `${econ.sku.sku_code} 放行 · 余 ${sm.open_slots_available} 测试槽位` : `${econ.sku.sku_code} 触发风控拦截`}</div>
          <div class="decision-body">${escapeHtml(econ.prescribed_pivot)}</div>
        </div>
        <div><button class="btn-pill outline-blue sm" onclick="switchView('planner')">查看 80/20 赛马排期 →</button></div>
      </div>

      <div class="decision-card">
        <div>
          <div class="decision-tag">DECISION 03 · 竞品第一心智空白</div>
          <div class="decision-title" style="margin:6px 0;">${escapeHtml(topWs ? `${topWs.pain_point_cluster} × ${topWs.maternal_persona}` : "点击扫描全品类")}</div>
          <div class="decision-body">${escapeHtml(topWs ? topWs.strategic_angle : "进入品类情报启动 144 Ads 实时矩阵分析。")}</div>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn-pill primary sm" onclick="switchView('category')">查看实时矩阵</button>
          ${topWs ? `<button class="btn-pill sm" onclick="openBrief('${jsStr(topCompetitor)}','${jsStr(topWs.pain_point_cluster)}')">生成脚本</button>` : ""}
        </div>
      </div>
    `;
  }

  // ==================== 02: TICKETS & L0 G2 RECONCILIATION ====================
  function filterTickets(f, btn) {
    activeTicketFilter = f;
    document.querySelectorAll("#ticket-filter-seg .seg-item").forEach(b => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    renderTicketsCards();
  }


  function renderTicketsCards() {
    if (!latestDiag) return;
    const p = runtimeConfigData ? runtimeConfigData.params : { g5_hook_3s_min_pct: 25, g5_link_ctr_min_pct: 0.8, g5_fatigue_frequency_max: 5, g6_lpv_rate_min_pct: 70, g6_atc_rate_min_pct: 3, g6_ic_to_atc_min_pct: 60 };
    const rows = latestDiag.tickets.filter(t => {
      if (activeTicketFilter === "ALL") return true;
      if (activeTicketFilter === "P0") return t.priority.includes("P0");
      if (activeTicketFilter === "P1") return t.priority.includes("P1");
      if (activeTicketFilter === "LOCKED") return t.priority.includes("LOCKED");
      return true;
    });

    document.getElementById("tickets-cards-container").innerHTML = rows.map(t => {
      const fp = t.five_part_contract;
      const fn = t.funnel_snapshot || {};
      const pCls = t.priority.includes("P0") ? "err" : (t.priority.includes("LOCKED") ? "warn" : (t.priority.includes("GRADUATE") || t.priority.includes("HEALTHY") ? "ok" : "blue"));
      const lockBadge = (t.gates_locked && t.gates_locked.length)
        ? t.gates_locked.map(g => `<span class="pill warn">锁 · ${escapeHtml(g)}</span>`).join(" ")
        : `<span class="pill ok">8 道安全闸全通</span>`;

      const funnelHtml = fn.spend_usd !== undefined ? `
        <div class="funnel-strip">
          <div class="f-cell ${measuredClass(fn.hook_3s_pct, p.g5_hook_3s_min_pct)}"><div class="f-lbl">3s Hook</div><div class="f-val">${pctOrUnmeasured(fn.hook_3s_pct)}</div></div>
          <div class="f-cell ${measuredClass(fn.link_ctr_pct, p.g5_link_ctr_min_pct)}"><div class="f-lbl">Link CTR</div><div class="f-val">${pctOrUnmeasured(fn.link_ctr_pct)}</div></div>
          <div class="f-cell ${measuredClass(fn.freq, p.g5_fatigue_frequency_max, true)}"><div class="f-lbl">Frequency</div><div class="f-val">${Number(fn.freq) === 0 ? '未测' : fn.freq}</div></div>
          <div class="f-cell ${measuredClass(fn.lpv_pct, p.g6_lpv_rate_min_pct)}"><div class="f-lbl">LPV 到达</div><div class="f-val">${pctOrUnmeasured(fn.lpv_pct)}</div></div>
          <div class="f-cell ${measuredClass(fn.atc_pct, p.g6_atc_rate_min_pct)}"><div class="f-lbl">ATC 加购</div><div class="f-val">${pctOrUnmeasured(fn.atc_pct)}</div></div>
          <div class="f-cell ${measuredClass(fn.ic_atc_pct, p.g6_ic_to_atc_min_pct)}"><div class="f-lbl">IC / ATC</div><div class="f-val">${pctOrUnmeasured(fn.ic_atc_pct)}</div></div>
          <div class="f-cell ${fn.roas < 3 ? 'bad' : 'ok'}"><div class="f-lbl">直接 ROAS</div><div class="f-val">${fn.roas}x</div></div>
        </div>` : "";

      return `<div class="ticket-card">
        <div class="ticket-top">
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong style="font-size:16px;">${escapeHtml(t.ad_id)}</strong>
              <span class="pill ${pCls}">${escapeHtml(t.priority)}</span>
              <span class="pill">${escapeHtml(t.sku_code)} · ${escapeHtml(t.channel)} · ${escapeHtml(t.campaign_role)}</span>
            </div>
            <div style="font-size:13.5px;color:var(--ink-secondary);margin-top:4px;">${escapeHtml(t.headline || "")}</div>
          </div>
          <div style="display:flex;flex-direction:column;align-items:flex-end;gap:5px;">
            <span class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(humanizeCode(t.automation_level))}</span>
            <div>${lockBadge}</div>
          </div>
        </div>
        ${funnelHtml}
        <div class="five-part-grid">
          <div style="display:flex;flex-direction:column;gap:8px;font-size:13.5px;">
            <div><strong>① 异常症状：</strong>${escapeHtml(fp["1_anomaly"])}</div>
            <div style="color:var(--ink-secondary);"><strong>② 双口径证据：</strong>${escapeHtml(fp["2_evidence"])}</div>
            <div style="color:var(--ink-secondary);"><strong>③ 漏斗根因：</strong>${escapeHtml(fp["3_root_cause"])}</div>
          </div>
          <div class="action-box ${pCls === 'err' ? 'err' : ''}">
            <div class="kpi-label" style="margin-bottom:5px;color:${pCls === 'err' ? 'var(--err-ink)' : 'var(--action)'};">④ 单变量最小执行动作</div>
            <div style="font-size:14px;font-weight:700;margin-bottom:8px;">${escapeHtml(fp["4_smallest_action"])}</div>
            <div style="font-size:12.5px;color:var(--ink-secondary);"><strong>⑤ 影响预估与 72h 回滚线：</strong>${escapeHtml(fp["5_impact_and_review"])}</div>
            ${currentUserRole !== "guest" ? `<div style="margin-top:10px;"><button class="btn-pill outline-blue sm" data-requires-write="operator" onclick="markTicketExecuted('${jsStr(t.ad_id)}')">标记已执行（写入21列留痕）</button></div>` : ""}
          </div>
        </div>
      </div>`;
    }).join("") || `<div class="tile-card" style="text-align:center;color:var(--ink-muted);">当前筛选条件下无工单。</div>`;
  }

  function renderUploadAuditHeaders(diagRes) {
    const ds = diagRes.data_source;
    const acc = diagRes.account_summary;
    const metaPill = document.getElementById("meta-source-pill");
    const metaSummary = document.getElementById("meta-audit-summary");
    if (!ds || ds.mode === "default_momcozy_snapshot") {
      metaPill.textContent = "默认基准快照";
      metaSummary.textContent = `当前评估 ${acc.ads_evaluated} 条默认广告 · 汇总花费 $${acc.total_spend_usd} · 可上传 Meta 中/英文 CSV 覆盖。`;
    } else {
      metaPill.textContent = `${ds.detected_currency} · ${ds.unique_ads_loaded} 条广告`;
      metaSummary.innerHTML = `已挂载 <strong>${escapeHtml(ds.source_filename)}</strong> (${ds.encoding_used}) · 剔除汇总 ${ds.summary_or_empty_rows_skipped} 行 · 合并按天 ${ds.daily_breakdown_rows_merged} 行。`;
    }

    const rec = diagRes.l0_reconciliation;
    const l0 = diagRes.l0_gate;
    const g2Pill = document.getElementById("g2-status-pill");
    const g2Sum = document.getElementById("g2-reconcile-summary");
    if (!rec) {
      g2Pill.className = l0.p0_halt ? "pill err" : "pill ok";
      g2Pill.textContent = l0.p0_halt ? "演练 P0-HALT" : `默认基线 ${l0.metrics.order_discrepancy_pct}%`;
      g2Sum.textContent = "上传 Shopify 订单明细/汇总或 Amazon 业务报告 CSV，自动实测三方差异率（超 30% 自动熔断）。";
    } else {
      g2Pill.className = rec.p0_halt_triggered ? "pill err" : (rec.g2_status === "G2_WARNING_WATCH" ? "pill warn" : "pill ok");
      g2Pill.textContent = `${rec.g2_status} · ${rec.order_discrepancy_pct}%`;
      g2Sum.innerHTML = `已对账 <strong>${escapeHtml(rec.source_filename)}</strong> (${rec.platform.toUpperCase()})：Meta ${rec.meta_orders_count} 单 vs 真实 ${rec.real_orders_count} 单 · <strong>${rec.direction}</strong> — ${escapeHtml(rec.diagnosis_note)}`;
    }
  }

  // ==================== 03: STEAL THE WHOLE CATEGORY CERAMIC MATRIX ====================
  function initMatrixTiles(count) {
    const grid = document.getElementById("tile-grid");
    tileCache = {};
    let html = "";
    for (let i = 0; i < count; i++) {
      html += `<div class="c-tile" id="tile-${i}" onclick="inspectTile(${i})" title="Slot #${i + 1}"></div>`;
    }
    grid.innerHTML = html;
  }

  function filterMatrixBrand(brand, btn) {
    activeMatrixBrand = brand;
    document.querySelectorAll("#matrix-brand-seg .seg-item").forEach(b => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    applyMatrixFilter();
  }

  function applyMatrixFilter() {
    Object.entries(tileCache).forEach(([slot, ad]) => {
      const el = document.getElementById(`tile-${slot}`);
      if (!el) return;
      let match = true;
      if (activeMatrixBrand === "LEAKS_ONLY") match = ad.tile_state === "leak";
      else if (activeMatrixBrand !== "ALL") match = ad.brand.toLowerCase() === activeMatrixBrand.toLowerCase();
      el.classList.toggle("dimmed", !match);
    });
  }

  function inspectTile(slotIdx) {
    const ad = tileCache[slotIdx];
    if (!ad) return;
    openDrawer(
      `${ad.brand} · ${ad.ad_id} (${ad.days_active}d)`,
      ad.headline,
      [
        ["痛点簇", ad.pain_point],
        ["目标孕产人群", ad.persona],
        ["钩子与形式", `${ad.hook} · ${ad.format}`],
        ["医保/信任杠杆", ad.insurance_lever],
        ["落地页匹配", ad.message_match],
        ["FDA 风险", ad.claim_risk],
        ["常青权重", ad.signal_weight],
        ["迎战产线", ad.counter_sku],
        ["行动指令", ad.action],
      ],
      ad
    );
  }

  function startCategoryStream(mode) {
    if (activeEventSource) { activeEventSource.close(); activeEventSource = null; }
    const pill = document.getElementById("stream-status-pill");
    pill.textContent = mode === "whole_category" ? "STREAMING 12 BRANDS..." : "STREAMING 5 BRANDS...";
    document.getElementById("live-tape").innerHTML = "";
    document.getElementById("stream-prog").style.width = "0%";

    const es = new EventSource(`/api/stream-category?mode=${encodeURIComponent(mode)}`);
    activeEventSource = es;

    es.onmessage = (ev) => {
      const pkt = JSON.parse(ev.data);
      if (pkt.type === "init") {
        initMatrixTiles(pkt.total_ads);
        for (let i = 0; i < Math.min(18, pkt.total_ads); i++) {
          document.getElementById(`tile-${i}`)?.classList.add("scanning");
        }
        document.getElementById("s-ads").textContent = `0/${pkt.total_ads}`;
      } else if (pkt.type === "ad_judged") {
        tileCache[pkt.slot] = pkt.ad;
        document.getElementById("stream-prog").style.width = `${Math.round((100 * pkt.completed) / pkt.total)}%`;
        document.getElementById("s-ads").textContent = `${pkt.completed}/${pkt.total}`;
        document.getElementById("s-judge").textContent = pkt.typed_judgements.toLocaleString();
        document.getElementById("s-speed").textContent = `${pkt.judgements_per_sec}/s`;
        document.getElementById("s-time").textContent = `${pkt.elapsed_sec}s`;
        document.getElementById("s-cost").textContent = `$${pkt.cum_cost_usd.toFixed(4)}`;
        document.getElementById("s-leaks").textContent = pkt.leak_count;

        const tile = document.getElementById(`tile-${pkt.slot}`);
        if (tile) {
          tile.className = `c-tile ${pkt.ad.tile_state}`;
          tile.title = `${pkt.ad.brand} (${pkt.ad.days_active}d) | ${pkt.ad.pain_point} | ${pkt.ad.message_match}`;
          if (activeMatrixBrand !== "ALL") applyMatrixFilter();
        }
        const nextT = document.getElementById(`tile-${pkt.slot + 18}`);
        if (nextT && nextT.className === "c-tile") nextT.classList.add("scanning");

        document.getElementById("live-pain-bars").innerHTML = pkt.live_bars.pain_points.map(b => `
          <div class="bar-row">
            <div class="bar-head"><span>${escapeHtml(b.label)}</span><strong class="mono">${b.pct}%</strong></div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, b.pct)}%"></div></div>
          </div>
        `).join("");

        const tape = document.getElementById("live-tape");
        const line = document.createElement("div");
        line.className = `tape-line ${pkt.ad.tile_state}`;
        line.textContent = `[${pkt.ad.brand} · ${pkt.ad.days_active}d] ${pkt.ad.pain_point} | ${pkt.ad.message_match} -> ${pkt.ad.counter_sku}`;
        tape.prepend(line);
        while (tape.children.length > 5) tape.removeChild(tape.lastChild);
      } else if (pkt.type === "complete") {
        pill.textContent = `COMPLETE · ${pkt.brands_count} BRANDS · ${pkt.evergreen_count} WINNERS`;
        es.close(); activeEventSource = null;
      }
    };
    es.onerror = () => { es.close(); activeEventSource = null; };
  }

  async function loadCategoryIntel() {
    await pickFingerprintBrand("Momcozy");
    document.getElementById("intel-ws-box").innerHTML = latestWhitespace.map(it => {
      const comp = (it.dominant_competitors && it.dominant_competitors[0]) || "Eufy";
      return `<div class="decision-card" style="padding:14px 16px;">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
            <strong>${escapeHtml(it.pain_point_cluster)} × ${escapeHtml(it.maternal_persona)}</strong>
            <span class="pill blue">Opp ${it.opportunity_score} · 本品 ${it.momcozy_share_pct}%</span>
          </div>
          <div style="font-size:13px;color:var(--ink-secondary);">${escapeHtml(it.strategic_angle)}</div>
        </div>
        <div><button class="btn-pill outline-blue sm" onclick="openBrief('${jsStr(comp)}', '${jsStr(it.pain_point_cluster)}')">生成针对 ${escapeHtml(comp)} 反击脚本</button></div>
      </div>`;
    }).join("");

    document.getElementById("mismatch-tbody").innerHTML = latestMismatches.map(r => `
      <tr>
        <td><strong>${escapeHtml(r.brand)}</strong><div class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(r.ad_id)} · ${r.days_active}d</div></td>
        <td><strong>${escapeHtml(r.headline)}</strong><div style="font-size:12px;color:var(--ink-secondary);">${escapeHtml(r.body_copy.slice(0, 78))}...</div></td>
        <td><div class="mono" style="font-size:12px;color:var(--action);">${escapeHtml(r.landing_page_url)}</div><div style="font-size:12.5px;">${escapeHtml(r.lp_hero_text)}</div></td>
        <td>${r.message_match !== 'MATCHES' ? `<span class="pill err">${escapeHtml(r.message_match)}</span>` : ''}${r.claim_risk === 'high_fda_medical_risk' ? `<div style="margin-top:4px;"><span class="pill err">HIGH_FDA_RISK</span></div>` : ''}</td>
        <td><strong>${escapeHtml(r.action_recommendation)}</strong>${r.brand !== 'Momcozy' ? `<div style="margin-top:6px;"><button class="btn-pill sm" onclick="openBrief('${jsStr(r.brand)}')">生成脚本</button></div>` : ''}</td>
      </tr>`).join("");
  }

  async function pickFingerprintBrand(brand, btn) {
    if (btn) {
      document.querySelectorAll("#fp-brand-seg .seg-item").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
    }
    const data = await (await fetch(`/api/fingerprint?brand=${encodeURIComponent(brand)}`)).json();
    document.getElementById("fp-tag").textContent = `${brand} (${data.ad_count} Ads) · LP闭环 ${data.lp_match_rate}%`;
    const names = { pain_point_cluster: "核心母婴痛点簇", hook_archetype: "前 3 秒钩子原型", trust_insurance_lever: "信任与医保杠杆" };
    let html = "";
    for (const k of ["pain_point_cluster", "hook_archetype", "trust_insurance_lever"]) {
      html += `<div style="margin-bottom:14px;"><div class="tile-hd-mono" style="margin-bottom:7px;">${names[k]}</div>`;
      for (const r of (data.distributions[k] || []).slice(0, 3)) {
        html += `<div class="bar-row"><div class="bar-head"><span>${escapeHtml(r.label)} (${r.count})</span><strong class="mono">${r.pct}%</strong></div><div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, r.pct)}%"></div></div></div>`;
      }
      html += `</div>`;
    }
    document.getElementById("fp-bars-box").innerHTML = html;
  }

  // ==================== 04: SKU PLANNER & 80/20 SLOTS ====================
  function renderPlannerView() {
    if (!latestSlotPlan) return;
    const econ = latestSlotPlan.economics_gate;
    const bs = latestSlotPlan.budget_split;
    const sm = latestSlotPlan.slot_math;

    const callout = document.getElementById("planner-gate-callout");
    callout.className = `decision-card ${econ.gate_passed ? 'ok' : 'err'}`;
    callout.innerHTML = `
      <div>
        <div class="decision-tag">${econ.gate_passed ? 'GATE PASSED · 货盘毛利与库存双闸放行' : 'GATE LOCKED · 货盘风控强制拦截'}</div>
        <div class="decision-title" style="margin:4px 0;">${escapeHtml(econ.sku.display_name)} · ${escapeHtml(econ.channel_label)}</div>
        <div class="decision-body">${econ.block_reasons.length ? escapeHtml(econ.block_reasons.join(" | ")) + " → " : ""}<strong>${escapeHtml(econ.prescribed_pivot)}</strong></div>
      </div>
    `;

    document.getElementById("slot-math-grid").innerHTML = `
      <div class="kpi-tile"><div class="kpi-label">${bs.scaling_ratio_pct}% / ${bs.testing_ratio_pct}% 日预算</div><div class="kpi-big num" style="font-size:26px;">$${bs.scaling_80_daily_usd} / $${bs.testing_20_daily_usd}</div><div class="kpi-foot">总预算 $${bs.total_daily_budget_usd}</div></div>
      <div class="kpi-tile"><div class="kpi-label">Testing 槽位上限 / 空余</div><div class="kpi-big num" style="font-size:26px;">${sm.max_testing_slots} 槽 · 余 ${sm.open_slots_available}</div><div class="kpi-foot">窗口 ${sm.window_days} 天 · 活跃 ${sm.active_testing_ads} 条</div></div>
      <div class="kpi-tile"><div class="kpi-label">Day 7 Fair Share 淘汰线</div><div class="kpi-big num" style="font-size:26px;">$${sm.day7_fair_share_min_spend_usd}</div><div class="kpi-foot">TCPL 锚点 $${sm.tcpl_anchor_usd}</div></div>
      <div class="kpi-tile"><div class="kpi-label">5天 +${bs.safe_5d_scale_step_pct}% 安全放量上限</div><div class="kpi-big num" style="font-size:26px;color:var(--ok-ink);">$${bs.safe_5d_scaling_plus20_usd}</div><div class="kpi-foot">严禁 ≥ +30% ($${bs.forbidden_reset_plus30_usd})</div></div>
    `;

    const qBox = document.getElementById("slot-queue-box");
    qBox.innerHTML = latestSlotPlan.recommended_slot_queue.length === 0
      ? `<div class="decision-card err"><div class="decision-body">当前无可用 Testing 上新槽位（触发 90% 库存防断货锁，或当前活跃测试广告 ${sm.active_testing_ads} 条已占满槽位上限 ${sm.max_testing_slots} 条）。</div></div>`
      : latestSlotPlan.recommended_slot_queue.map(q => `
        <div class="decision-card" style="padding:14px 18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
            <strong>槽位 #${q.slot_index} · ${escapeHtml(q.pain_point_cluster)} × ${escapeHtml(q.maternal_persona)}</strong>
            <span class="pill blue">Opp ${q.opportunity_score}</span>
          </div>
          <div style="font-size:13px;color:var(--ink-secondary);">迎战产线：<strong>${escapeHtml(q.assigned_sku)}</strong> ｜ 优惠护栏：${escapeHtml(q.offer_guardrail)}</div>
          <div class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(q.day7_kill_rule)}</div>
        </div>`).join("");

    if (runtimeConfigData) {
      const p = runtimeConfigData.params;
      document.getElementById("planner-sku-tbody").innerHTML = runtimeConfigData.skus.map(s => `
        <tr>
          <td><strong>${escapeHtml(s.sku_code)}</strong> · ${escapeHtml(s.display_name)}<div class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(s.tactical_role)} · ${escapeHtml(s.maternal_lifecycle)}</div></td>
          <td class="mono">$${s.aov_usd}</td>
          <td class="mono">${s.base_gross_margin_pct}%</td>
          <td class="mono" style="color:${s.tiktok_net_margin_pct < p.tiktok_min_margin_pct ? 'var(--err-ink)' : 'var(--ok-ink)'};font-weight:700;">${s.tiktok_net_margin_pct}%</td>
          <td class="mono" style="color:${s.inventory_rate_pct < p.min_inventory_safe_pct ? 'var(--err-ink)' : 'var(--ok-ink)'};font-weight:700;">${s.inventory_rate_pct}%</td>
          <td class="mono">¥${s.expected_180d_ltv_rmb}</td>
          <td>${s.insurance_eligible ? '<span class="pill ok">支持医保/FSA</span>' : '<span class="pill">非医保款</span>'}</td>
        </tr>`).join("");
    }
  }

  // ==================== 05: CONFIG, PRESETS & FORMULAS ====================
  async function loadRuntimeConfig() {
    runtimeConfigData = await (await fetch("/api/runtime-config")).json();
    draftParams = { ...runtimeConfigData.params };
    draftSkus = {};
    runtimeConfigData.skus.forEach(s => { draftSkus[s.sku_code] = { ...s }; });

    const sel = document.getElementById("sel-sku");
    const prev = sel.value || "M5";
    sel.innerHTML = runtimeConfigData.skus.map(s =>
      `<option value="${s.sku_code}">${s.sku_code} ($${s.aov_usd} · 库存 ${s.inventory_rate_pct}% · TT毛利 ${s.tiktok_net_margin_pct}%)</option>`
    ).join("");
    sel.value = prev;

    const evergreenLegend = document.getElementById("matrix-legend-copy");
    if (evergreenLegend) {
      const days = runtimeConfigData.params.evergreen_winner_min_days;
      evergreenLegend.textContent = `● 蓝=首屏闭环  ● 琥珀=常青赢家(≥${days}d)  ● 红=断层/FDA红警  ● 青金石=并发扫描中`;
    }

    renderPresetsDeck();
    renderConfigCards();
    renderSkuConfigTable();
    updateDirtyDock();
  }

  function renderPresetsDeck() {
    if (!runtimeConfigData) return;
    const activeName = runtimeConfigData.active_preset_name || "自定义微调中";
    document.getElementById("header-preset-btn").textContent = activeName;
    document.getElementById("cfg-active-preset-pill").textContent = `当前生效：${activeName}`;

    document.getElementById("presets-grid").innerHTML = runtimeConfigData.presets.map(p => `
      <div class="preset-card ${p.is_active ? 'active' : ''}">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
            <strong style="font-size:15px;">${escapeHtml(p.name)}</strong>
            ${p.is_active ? '<span class="pill blue">生效中</span>' : `<span class="pill">${escapeHtml(p.badge)}</span>`}
          </div>
          <p style="font-size:13px;color:var(--ink-secondary);margin-bottom:12px;">${escapeHtml(p.description)}</p>
          <div style="display:flex;flex-wrap:wrap;gap:6px;">
            ${(p.highlights || []).map(h => `<span class="pill">${escapeHtml(h)}</span>`).join("")}
          </div>
        </div>
        <div style="display:flex;gap:8px;margin-top:6px;">
          <button class="btn-pill ${p.is_active ? '' : 'primary'} sm" style="flex:1;" onclick="applyPresetUI('${jsStr(p.preset_id)}')">
            ${p.is_active ? '当前正在使用' : '切换至此模式'}
          </button>
          ${p.is_builtin ? '' : `<button class="btn-pill sm" style="color:var(--err-ink);" onclick="deleteCustomPresetUI('${jsStr(p.preset_id)}','${jsStr(p.name)}')">删除</button>`}
        </div>
      </div>`).join("");
  }

  function filterConfigGroup(grp, btn) {
    activeConfigGroup = grp;
    document.querySelectorAll("#cfg-group-seg .seg-item").forEach(b => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    renderConfigCards();
  }

  function renderConfigCards() {
    if (!runtimeConfigData) return;
    const q = (document.getElementById("cfg-search").value || "").trim().toLowerCase();
    const container = document.getElementById("cfg-groups-container");
    const skuSec = document.getElementById("cfg-sku-section");
    skuSec.style.display = (activeConfigGroup === "ALL" || activeConfigGroup === "sku_matrix") ? "block" : "none";
    if (activeConfigGroup === "sku_matrix") { container.innerHTML = ""; return; }

    const groups = new Map();
    for (const it of runtimeConfigData.schema) {
      if (activeConfigGroup !== "ALL" && it.group !== activeConfigGroup) continue;
      if (q && !`${it.label} ${it.key} ${it.caliber} ${it.formula} ${it.source} ${it.group_title}`.toLowerCase().includes(q)) continue;
      if (!groups.has(it.group)) groups.set(it.group, { title: it.group_title, items: [] });
      groups.get(it.group).items.push(it);
    }

    let html = "";
    for (const [, g] of groups.entries()) {
      html += `<div style="margin-bottom:26px;">
        <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:12px;">
          <h3 style="font-size:17px;font-weight:700;letter-spacing:-0.02em;">${escapeHtml(g.title)}</h3>
          <span class="tile-hd-mono">${g.items.length} TOKENS</span>
        </div>
        <div class="grid-2" style="margin-bottom:0;">
          ${g.items.map(it => {
            const val = draftParams[it.key];
            const isDirty = Number(val) !== Number(runtimeConfigData.params[it.key]);
            const isNonDef = Number(val) !== Number(it.default);
            return `<div class="spec-card ${isDirty ? 'dirty' : ''}">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
                <div>
                  <div style="font-size:14.5px;font-weight:700;">${escapeHtml(it.label)} ${isDirty ? '<span class="pill warn">待保存</span>' : (isNonDef ? '<span class="pill blue">已自定义</span>' : '')}</div>
                  <div class="mono" style="font-size:12px;color:var(--ink-muted);margin-top:2px;">${escapeHtml(it.key)} · 出厂默认 ${it.default} ${escapeHtml(it.unit)}</div>
                </div>
                <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
                  <input type="number" value="${val}" min="${it.min}" max="${it.max}" step="${it.step}" style="width:94px;text-align:right;font-family:var(--font-mono);font-weight:700;"
                         onchange="onParamChange('${it.key}', this.value, '${it.type}')" />
                  <span class="mono" style="font-size:12px;color:var(--ink-muted);min-width:44px;">${escapeHtml(it.unit)}</span>
                </div>
              </div>
              <div style="font-size:13px;color:var(--ink-secondary);"><span class="pill blue" style="margin-right:6px;">口径</span>${escapeHtml(it.caliber)}</div>
              <div class="spec-formula">${escapeHtml(it.formula)}</div>
              <div class="spec-file-bar">
                <span><span class="file-tag">SOURCE</span>${escapeHtml(it.source)}</span>
                <span>RANGE [${it.min}, ${it.max}]</span>
              </div>
            </div>`;
          }).join("")}
        </div>
      </div>`;
    }
    container.innerHTML = html || `<div class="tile-card" style="text-align:center;color:var(--ink-muted);">未匹配到相关参数。</div>`;
  }

  function renderSkuConfigTable() {
    if (!runtimeConfigData) return;
    document.getElementById("cfg-sku-tbody").innerHTML = Object.values(draftSkus).map(s => `
      <tr>
        <td><strong>${escapeHtml(s.sku_code)}</strong> · ${escapeHtml(s.display_name)}<div class="mono" style="font-size:12px;color:var(--ink-muted);">${escapeHtml(s.tactical_role)}</div></td>
        <td><input type="number" step="1" style="width:82px;" value="${s.aov_usd}" onchange="onSkuChange('${s.sku_code}','aov_usd',this.value)" /></td>
        <td><input type="number" step="0.5" style="width:74px;" value="${s.base_gross_margin_pct}" onchange="onSkuChange('${s.sku_code}','base_gross_margin_pct',this.value)" /></td>
        <td><input type="number" step="0.5" style="width:74px;" value="${s.tiktok_net_margin_pct}" onchange="onSkuChange('${s.sku_code}','tiktok_net_margin_pct',this.value)" /></td>
        <td><input type="number" step="0.5" style="width:74px;" value="${s.inventory_rate_pct}" onchange="onSkuChange('${s.sku_code}','inventory_rate_pct',this.value)" /></td>
        <td><input type="number" step="20" style="width:82px;" value="${s.expected_180d_ltv_rmb}" onchange="onSkuChange('${s.sku_code}','expected_180d_ltv_rmb',this.value)" /></td>
        <td><input type="number" step="0.02" style="width:72px;" value="${s.amazon_halo_multiplier}" onchange="onSkuChange('${s.sku_code}','amazon_halo_multiplier',this.value)" /></td>
        <td><input type="checkbox" ${s.insurance_eligible ? 'checked' : ''} onchange="onSkuBoolChange('${s.sku_code}','insurance_eligible',this.checked)" /></td>
      </tr>`).join("");
  }

  function onParamChange(k, v, t) { draftParams[k] = t === "int" ? parseInt(v, 10) : parseFloat(v); renderConfigCards(); updateDirtyDock(); }
  function onSkuChange(c, f, v) { draftSkus[c][f] = parseFloat(v); updateDirtyDock(); }
  function onSkuBoolChange(c, f, chk) { draftSkus[c][f] = chk; updateDirtyDock(); }

  function updateDirtyDock() {
    if (!runtimeConfigData) return;
    let n = 0;
    for (const [k, v] of Object.entries(draftParams)) if (Number(v) !== Number(runtimeConfigData.params[k])) n++;
    for (const orig of runtimeConfigData.skus) {
      const cur = draftSkus[orig.sku_code];
      if (!cur) continue;
      for (const f of ["aov_usd","base_gross_margin_pct","tiktok_net_margin_pct","inventory_rate_pct","expected_180d_ltv_rmb","amazon_halo_multiplier","insurance_eligible"]) {
        if (String(cur[f]) !== String(orig[f])) n++;
      }
    }
    document.getElementById("dirty-count").textContent = n;
    const dock = document.getElementById("save-dock"), show = n > 0 && activeView === "config"; if (dock) { dock.hidden = !show; dock.classList.toggle("visible", show); }
  }

  function discardConfigEdits() { loadRuntimeConfig(); showToast("已撤销未保存修改"); }

  async function saveRuntimeConfig() {
    const resp = await fetch("/api/runtime-config", {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params: draftParams, skus: Object.values(draftSkus) })
    });
    const data = await readJsonOrToast(resp, "参数保存");
    if (!data) return;
    await loadRuntimeConfig();
    await refreshLeftBrain();
    showToast("全部参数与 SKU 账本已保存并全局生效");
  }

  async function resetAllConfigDefaults() {
    const resp = await fetch("/api/runtime-config/reset", { method: "POST" });
    const data = await readJsonOrToast(resp, "恢复默认参数");
    if (!data) return;
    await loadRuntimeConfig();
    await refreshLeftBrain();
    showToast("已恢复全部出厂默认参数");
  }

  async function applyPresetUI(presetId) {
    const resp = await fetch("/api/runtime-config/presets/apply", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ preset_id: presetId, dry_run: false })
    });
    const res = await resp.json();
    if (!resp.ok) { showToast("切换失败: " + (res.error || "")); return; }
    await loadRuntimeConfig();
    await refreshLeftBrain();
    showToast(`已切换至「${res.preset_name}」`);
  }

  async function saveCurrentAsCustomPreset() {
    const name = (document.getElementById("new-preset-name").value || "").trim();
    if (!name) { showToast("请输入自定义预设名称"); return; }
    const resp = await fetch("/api/runtime-config/presets", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name, description: (document.getElementById("new-preset-desc").value || "").trim(),
        include_skus: document.getElementById("new-preset-skus").checked,
        params: draftParams, skus: Object.values(draftSkus)
      })
    });
    const res = await resp.json();
    if (!resp.ok) { showToast("保存失败: " + (res.error || "")); return; }
    document.getElementById("new-preset-name").value = "";
    document.getElementById("new-preset-desc").value = "";
    await loadRuntimeConfig();
    await refreshLeftBrain();
    showToast(`已保存并激活自定义预设「${res.name}」`);
  }

  async function deleteCustomPresetUI(pid, name) {
    if (!confirm(`确认删除自定义预设「${name}」？`)) return;
    const resp = await fetch(`/api/runtime-config/presets/${encodeURIComponent(pid)}`, { method: "DELETE" });
    const data = await readJsonOrToast(resp, "删除预设");
    if (!data) return;
    await loadRuntimeConfig();
    showToast(`已删除预设「${name}」`);
  }

  // ==================== DATA REFRESH & ACTIONS ====================
  async function refreshLeftBrain() {
    const sku = document.getElementById("sel-sku")?.value || "M5";
    const budget = parseFloat(document.getElementById("inp-budget")?.value || "1500");

    const [slotRes, diagRes, wsRes, mmRes, histRes, actionRes] = await Promise.all([
      fetch("/api/slot-scheduler", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ total_daily_budget_usd: budget, sku_code: sku, channel: selectedChannel, active_testing_ads: 2 })
      }).then(r => r.json()),
      fetch("/api/v3-diagnose", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ daily_budget_usd: budget, simulate_p0_halt: simulateP0 })
      }).then(r => r.json()),
      fetch("/api/whitespace").then(r => r.json()),
      fetch("/api/mismatches").then(r => r.json()),
      fetch("/api/v4/history-batches").then(r => r.json()).catch(err => { console.error("history batch load failed", err); return { trend: null }; }),
      fetch("/api/v4/action-logs").then(r => r.json()).catch(err => { console.error("action log load failed", err); return { rollback_required_count: 0, logs: [] }; })
    ]);

    latestSlotPlan = slotRes;
    latestDiag = diagRes;
    latestWhitespace = wsRes;
    latestMismatches = mmRes;
    latestBatchTrend = histRes.trend || diagRes.trend || null;
    latestActionSummary = actionRes;

    const p0Cnt = diagRes.tickets.filter(t => t.priority.includes("P0")).length;
    document.getElementById("nav-p0-badge").textContent = p0Cnt;

    renderBriefView();
    updateRollbackAlertPill();
    renderUploadAuditHeaders(diagRes);
    renderTicketsCards();
    renderPlannerView();
    if (activeView === "category") loadCategoryIntel();
  }

  async function uploadMetaFileObject(file) {
    const budget = parseFloat(document.getElementById("inp-budget")?.value || "1500");
    const fd = new FormData(); fd.append("file", file);
    const resp = await fetch(`/api/upload-meta-csv?daily_budget_usd=${budget}`, { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) { showToast("Meta CSV 拦截: " + (data.error || "")); return; }
    await refreshLeftBrain();
    switchView("tickets");
    showToast(`已导入 ${data.import_report.unique_ads_loaded} 条 Meta 广告 (${data.import_report.detected_currency})`);
  }
  async function uploadMetaPerformanceCSV(ev) { const f = ev.target.files[0]; ev.target.value = ""; if (f) await uploadMetaFileObject(f); }
  async function resetMetaSnapshot() {
    const resp = await fetch("/api/reset-meta-performance", { method: "POST" });
    const data = await readJsonOrToast(resp, "恢复默认账户快照");
    if (!data) return;
    await refreshLeftBrain();
    showToast("已恢复默认快照");
  }

  async function uploadOrdersFileObject(file) {
    const budget = parseFloat(document.getElementById("inp-budget")?.value || "1500");
    const fd = new FormData(); fd.append("file", file);
    const resp = await fetch(`/api/upload-orders-csv?daily_budget_usd=${budget}`, { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) { showToast("订单 CSV 失败: " + (data.error || "")); return; }
    simulateP0 = false;
    await refreshLeftBrain();
    switchView("tickets");
    showToast(data.reconciliation.p0_halt_triggered
      ? `实测差异 ${data.reconciliation.order_discrepancy_pct}% 超红线，已触发 P0-HALT 熔断`
      : `L0 G2 对账完成：差异 ${data.reconciliation.order_discrepancy_pct}%`);
  }
  async function uploadOrdersReconcileCSV(ev) { const f = ev.target.files[0]; ev.target.value = ""; if (f) await uploadOrdersFileObject(f); }
  async function resetOrdersReconciliation() {
    const resp = await fetch("/api/reset-orders-reconciliation", { method: "POST" });
    const data = await readJsonOrToast(resp, "清除真实订单对账");
    if (!data) return;
    await refreshLeftBrain();
    showToast("已清除真实订单对账");
  }

  async function uploadCompetitorCSV(ev) {
    const f = ev.target.files[0]; ev.target.value = ""; if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    const resp = await fetch("/api/upload-csv", { method: "POST", body: fd });
    const data = await readJsonOrToast(resp, "竞品 CSV 导入");
    if (!data) return;
    await refreshLeftBrain();
    startCategoryStream("seed");
    showToast("竞品 CSV 拆解完成");
  }

  function inspectImportReport() {
    if (!latestDiag) return;
    const ds = latestDiag.data_source || {};
    openDrawer("Meta Ads Manager CSV 字段对账单", ds.source_filename || "默认快照", [
      ["币种", `${ds.detected_currency || "USD"} (FX ${ds.fx_rate_to_usd || 1})`],
      ["编码", ds.encoding_used || "utf-8"],
      ["原始行 / 剔除汇总", `${ds.raw_rows_read || 5} / ${ds.summary_or_empty_rows_skipped || 0}`],
      ["净入库广告", ds.unique_ads_loaded || 5],
    ], ds);
  }

  async function openBrief(competitor, painPoint = "") {
    const url = `/api/generate-brief?competitor=${encodeURIComponent(competitor)}` + (painPoint ? `&pain_point=${encodeURIComponent(painPoint)}` : "");
    const res = await (await fetch(url)).json();
    openDrawer(`针对 ${competitor} 的 Momcozy 反击脚本`, `迎战产线：${res.momcozy_hero_sku || "Momcozy"}`, [
      ["对标竞品常青标题", res.competitor_reference_headline],
      ["存活天数", `${res.proven_days_active} 天`],
      ["前 3 秒视觉钩子", res.visual_hook_first_3s],
      ["核心口播台词", res.spoken_script_core],
      ["落地页闭环要求", res.landing_page_match_checklist],
      ["FDA 合规护栏", res.fda_compliance_guardrail],
    ], res);
  }

  async function proposeKBCard(competitor) {
    const res = await (await fetch(`/api/propose-kb-card?competitor=${encodeURIComponent(competitor)}&run_audit=true`, { method: "POST" })).json();
    const ext = res.external_kb_audit || {};
    openDrawer(
      res.ad_agent_connected ? "已直投本地 AD-Agent/staging/ 并完成审计" : "已投递至本地兜底 staging/",
      `模式：${res.bridge_mode} · 状态：${res.status}`,
      [
        ["跨仓直连", res.ad_agent_connected ? res.ad_agent_repo_path : "未配置本地路径"],
        ["kb_audit.py", ext.executed ? (ext.passed ? "通过" : `失败(${ext.returncode})`) : "本地 9 字段预检通过"],
        ["卡片路径", res.staging_markdown_path],
      ],
      res.card_markdown_preview + "\n\n=== External Audit ===\n" + JSON.stringify(ext, null, 2),
      true
    );
  }

  async function triggerWebhookAlert() {
    const res = await (await fetch("/api/push-alert?dry_run=true", { method: "POST" })).json();
    openDrawer("飞书 / 钉钉战报卡片预览", `推送模式：${res.status}`, [
      ["L0 P0-HALT", res.summary?.l0_p0_halt ? "已熔断" : "正常"],
      ["本品落地页漏损", `${res.summary?.momcozy_p0_leaks || 0} 条`],
    ], res);
  }

  function exportWeeklySnapshot(downloadOnly = false) {
    const sku = document.getElementById("sel-sku")?.value || "M5";
    const budget = parseFloat(document.getElementById("inp-budget")?.value || "1500");
    const url = `/api/export-weekly-report?daily_budget_usd=${encodeURIComponent(budget)}&sku_code=${encodeURIComponent(sku)}&channel=${encodeURIComponent(selectedChannel)}&simulate_p0_halt=${simulateP0}&download=${downloadOnly}&workspace=${encodeURIComponent(typeof workspaceSlot !== "undefined" ? workspaceSlot : "na_main")}`;
    window.open(url, "_blank");
    showToast("已在新标签页打开高管周报快照");
  }

  // Drag-and-Drop bindings
  [["meta-dropzone", "uploadMetaFileObject"], ["orders-dropzone", "uploadOrdersFileObject"]].forEach(([id, fnName]) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener("dragover", e => { e.preventDefault(); el.classList.add("dragover"); });
    el.addEventListener("dragleave", () => el.classList.remove("dragover"));
    el.addEventListener("drop", e => {
      e.preventDefault(); el.classList.remove("dragover");
      const f = e.dataTransfer.files[0]; const fn = window[fnName];
      if (f && typeof fn === "function") fn(f);
    });
  });

  // ---- v4.0-prod: role-aware session bootstrap (ADR-007) ----
  async function loadCurrentUser() {
    try {
      const resp = await fetch("/api/auth/me");
      if (!resp.ok) return null;
      const data = await resp.json();
      if (!data.auth_enabled || !data.user) return null;
      const user = data.user;
      currentUserRole = user.role;
      const badge = document.getElementById("nav-user-badge");
      if (badge) {
        const roleNames = { admin: "Admin", operator: "Operator", guest: "VIP Guest" };
        badge.textContent = `${roleNames[user.role] || user.role} · ${user.label || user.username}`;
        badge.style.display = ""; const acctBtn = document.getElementById("account-menu-btn"); if (acctBtn) acctBtn.textContent = `${roleNames[user.role] || user.role} ▾`;
      }
      const logoutBtn = document.getElementById("nav-logout-btn");
      if (logoutBtn) logoutBtn.style.display = "";
      if (user.role === "guest") {
        applyGuestWriteGuards();
        if (typeof applyBrandAffGuestGuards === "function") applyBrandAffGuestGuards();
      }
      renderTicketsCards();
      return user;
    } catch (_) {
      return null;
    }
  }

  function applyGuestWriteGuards() {
    // Cosmetic UX guard only — the server enforces 403 fail-closed regardless.
    const writeOnclickFns = [
      "saveRuntimeConfig", "saveCurrentAsCustomPreset", "resetAllConfigDefaults", "discardConfigEdits",
      "proposeKBCard", "triggerWebhookAlert", "resetMetaSnapshot", "resetOrdersReconciliation",
      "applyPresetUI", "deleteCustomPresetUI", "markTicketExecuted", "resolveRollback", "uploadT6Csv", "resetT6",
    ];
    writeOnclickFns.forEach(fn => {
      document.querySelectorAll(`button[onclick*="${fn}"], a[onclick*="${fn}"]`).forEach(el => {
        el.style.display = "none";
      });
    });
    document.querySelectorAll("label.file-pill").forEach(el => { el.style.display = "none"; });
    const t6Controls = document.getElementById("t6-write-controls");
    if (t6Controls) t6Controls.style.display = "none";
    ["cf-save-wrap", "cmp-save-wrap"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.style.display = "none";
    });
    const dock = document.getElementById("save-dock");
    if (dock) dock.style.display = "none";
    ["meta-dropzone", "orders-dropzone"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.style.display = "none";
    });
  }

  async function logout() {
    try { await fetch("/api/auth/logout", { method: "POST" }); } catch (_) { /* redirect anyway */ }
    window.location.href = "/login";
  }

  // Boot sequence
  (async function boot() {
    const savedTheme = localStorage.getItem("ad_growth_theme") || "light";
    setTheme(savedTheme);
    initMatrixTiles(144);
    await loadCurrentUser();
    await loadRuntimeConfig();
    await refreshLeftBrain();
  })();
