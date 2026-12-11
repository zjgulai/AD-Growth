let caliberMode = "ceo_rmb";
  let simulateP0 = false;
  let activeEventSource = null;
  let tileCache = {};
  let activeMatrixBrand = "ALL";
  let activeTicketFilter = "ALL";
  let activeConfigGroup = "ALL";

  let latestDiag = null;
  let latestSlotPlan = null;
  let runtimeConfigData = null;
  let draftParams = {};
  let draftSkus = {};
  let drawerRawText = "";

  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 2600);
  }

  function switchView(viewId, navBtn) {
    document.querySelectorAll(".view-pane").forEach(v => v.classList.remove("active"));
    document.getElementById(`view-${viewId}`).classList.add("active");
    document.querySelectorAll(".sidebar .nav-btn").forEach(b => b.classList.remove("active"));
    if (navBtn) navBtn.classList.add("active");

    const headings = {
      warroom: ["⚡ 实时作战总览：全品类窃取 × AD-Agent 决策舱", "左屏实时流式透视 12 大母婴品牌，右屏按配置中心公式实时演算槽位与风控闸"],
      tickets: ["🛡️ Meta Ads Manager 真实报表 → G0–G8 五段式工单台", "自动兼容中英文表头与币种汇率，严格执行 8 道写操作安全闸与 72h 回滚线"],
      intel: ["🔥 五大母婴品牌攻防指纹与落地页断层审计", "常青赢家非线性加权 + 医保/折扣断层诊断 + 一键反击脚本生成"],
      config: ["⚙️ 全局参数变量、业务口径与计算公式配置中心", "所有默认值即为当前运行值，附带口径说明与计算公式，保存后全局毫秒级生效"],
    };
    const [h, sub] = headings[viewId] || headings.warroom;
    document.getElementById("page-heading").textContent = h;
    document.getElementById("page-subheading").textContent = sub;

    if (viewId === "config") loadRuntimeConfig();
    if (viewId === "intel") loadIntelView();
  }

  function setCaliber(mode) {
    caliberMode = mode;
    document.getElementById("seg-ceo").classList.toggle("active", mode === "ceo_rmb");
    document.getElementById("seg-exec").classList.toggle("active", mode === "exec_usd");
    renderCaliberStrip();
  }

  function toggleP0Simulation() {
    simulateP0 = !simulateP0;
    const btn = document.getElementById("btn-p0");
    btn.classList.toggle("danger-active", simulateP0);
    btn.textContent = simulateP0 ? "🚨 P0-HALT 熔断已激活 (点击恢复)" : "🛡️ 模拟 L0 追踪熔断";
    refreshLeftBrain();
  }

  // ==================== SLIDE-OVER DRAWER ====================
  function openDrawer(title, subtitle, kvPairs, rawContent, isMarkdown = false) {
    document.getElementById("drawer-title").textContent = title;
    document.getElementById("drawer-sub").textContent = subtitle;
    drawerRawText = typeof rawContent === "string" ? rawContent : JSON.stringify(rawContent, null, 2);

    const kvHtml = (kvPairs && kvPairs.length)
      ? `<div class="kv-grid">${kvPairs.map(([k, v]) => `<div class="kv-item"><div class="kv-k">${escapeHtml(k)}</div><div class="kv-v">${escapeHtml(v)}</div></div>`).join("")}</div>`
      : "";
    const preLabel = isMarkdown ? "标准 Markdown 卡片与本体图谱源码" : "完整结构化数据 (JSON)";
    document.getElementById("drawer-body").innerHTML = `
      ${kvHtml}
      <div class="sub-hd" style="margin-top:8px;">${preLabel}</div>
      <div class="raw-pre">${escapeHtml(drawerRawText)}</div>
    `;
    document.getElementById("drawer-bg").classList.add("open");
  }

  function closeDrawer() { document.getElementById("drawer-bg").classList.remove("open"); }
  function copyDrawerRaw() {
    navigator.clipboard?.writeText(drawerRawText);
    showToast("✅ 已复制到剪贴板");
  }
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
    return n === 0 ? "未测" : `${v}%`;
  }
  function measuredClass(v, min, invert = false) {
    const n = Number(v);
    if (n === 0) return "";
    const bad = invert ? n > min : n < min;
    return bad ? "bad" : "ok";
  }

  // ==================== STEAL THE WHOLE CATEGORY STREAM ====================
  function initMatrixTiles(count) {
    const grid = document.getElementById("tile-grid");
    tileCache = {};
    let html = "";
    for (let i = 0; i < count; i++) {
      html += `<div class="tile" id="tile-${i}" onclick="inspectTile(${i})" title="Slot #${i + 1}"></div>`;
    }
    grid.innerHTML = html;
  }

  function filterMatrixBrand(brand, btn) {
    activeMatrixBrand = brand;
    document.querySelectorAll("#matrix-brand-bar .b-chip").forEach(b => b.classList.remove("active"));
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
      `${ad.brand} · ${ad.ad_id} (${ad.days_active} 天存活)`,
      ad.headline,
      [
        ["核心痛点簇", ad.pain_point],
        ["目标母婴人群", ad.persona],
        ["前3秒钩子 / 形式", `${ad.hook} · ${ad.format}`],
        ["医保与信任杠杆", ad.insurance_lever],
        ["落地页一致性", ad.message_match],
        ["FDA 合规风险", ad.claim_risk],
        ["常青权重 Signal Weight", ad.signal_weight],
        ["Momcozy 迎战产线", ad.counter_sku],
        ["AI 实战行动指令", ad.action],
      ],
      ad
    );
  }

  function startCategoryStream(mode) {
    if (activeEventSource) { activeEventSource.close(); activeEventSource = null; }
    const badge = document.getElementById("stream-badge");
    badge.textContent = mode === "whole_category" ? "STREAMING 12 BRANDS..." : "STREAMING 5 BRANDS...";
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
          tile.className = `tile ${pkt.ad.tile_state}`;
          tile.title = `${pkt.ad.brand} (${pkt.ad.days_active}d) | ${pkt.ad.pain_point} | ${pkt.ad.message_match}`;
          if (activeMatrixBrand !== "ALL") applyMatrixFilter();
        }
        const nextT = document.getElementById(`tile-${pkt.slot + 18}`);
        if (nextT && nextT.className === "tile") nextT.classList.add("scanning");

        document.getElementById("live-pain-bars").innerHTML = pkt.live_bars.pain_points.map(b => `
          <div class="mbar">
            <div class="mbar-top"><span>${escapeHtml(b.label)}</span><strong class="num">${b.pct}%</strong></div>
            <div class="mbar-bg"><div class="mbar-fg" style="width:${Math.min(100, b.pct)}%"></div></div>
          </div>
        `).join("");

        const tape = document.getElementById("live-tape");
        const row = document.createElement("div");
        row.className = `tape-row ${pkt.ad.tile_state}`;
        const icon = pkt.ad.tile_state === "leak" ? "🚨" : (pkt.ad.tile_state === "evergreen" ? "👑" : "✓");
        row.textContent = `${icon} [${pkt.ad.brand} ${pkt.ad.days_active}d] ${pkt.ad.pain_point} | ${pkt.ad.message_match} -> ${pkt.ad.counter_sku}`;
        tape.prepend(row);
        while (tape.children.length > 6) tape.removeChild(tape.lastChild);
      } else if (pkt.type === "complete") {
        badge.textContent = `DONE · ${pkt.brands_count} BRANDS · ${pkt.evergreen_count} WINNERS`;
        es.close(); activeEventSource = null;
      }
    };
    es.onerror = () => { es.close(); activeEventSource = null; };
  }

  // ==================== LEFT BRAIN & TICKETS ====================
  function populateSkuDropdown(skus) {
    const sel = document.getElementById("sel-sku");
    const prev = sel.value || "M5";
    sel.innerHTML = skus.map(s =>
      `<option value="${escapeHtml(s.sku_code)}">${escapeHtml(s.sku_code)} ($${s.aov_usd} · 库存${s.inventory_rate_pct}% · TT毛利${s.tiktok_net_margin_pct}%)</option>`
    ).join("");
    sel.value = prev;
  }

  function renderCaliberStrip() {
    if (!latestDiag || !latestSlotPlan) return;
    const acc = latestDiag.account_summary;
    const econ = latestSlotPlan.economics_gate;
    const strip = document.getElementById("caliber-strip");

    if (caliberMode === "ceo_rmb") {
      const c = econ.caliber_ceo_rmb;
      strip.innerHTML = `
        <div class="kpi-card"><div class="kpi-k">全域 Halo MER (SUM铁律)</div><div class="kpi-v num" style="color:var(--green)">${acc.ceo_halo_mer}x</div><div class="kpi-s">${acc.ceo_roas_band}</div></div>
        <div class="kpi-card"><div class="kpi-k">全口径新客 CAC (RMB)</div><div class="kpi-v num" style="color:${acc.ceo_full_cac_rmb <= c.ceo_cac_ceiling_rmb ? 'var(--green)' : 'var(--amber)'}">¥${acc.ceo_full_cac_rmb}</div><div class="kpi-s">红线 &le; ¥${c.ceo_cac_ceiling_rmb} · 总单 ${acc.total_conversions}</div></div>
        <div class="kpi-card"><div class="kpi-k">LTV / CAC 倍数</div><div class="kpi-v num" style="color:var(--cyan)">${c.ltv_to_cac_ratio}x</div><div class="kpi-s">LTV ¥${c.expected_180d_ltv_rmb} · 外溢 ${c.amazon_halo_multiplier}x</div></div>
      `;
    } else {
      const u = econ.caliber_exec_usd;
      strip.innerHTML = `
        <div class="kpi-card"><div class="kpi-k">直接归因 ROAS (USD)</div><div class="kpi-v num" style="color:var(--cyan)">${acc.exec_aggregate_roas}x</div><div class="kpi-s">花费 $${acc.total_spend_usd} / 营收 $${acc.total_revenue_usd}</div></div>
        <div class="kpi-card"><div class="kpi-k">产线锚点 TCPL</div><div class="kpi-v num" style="color:var(--green)">$${u.tcpl_anchor_usd}</div><div class="kpi-s">保本 CPA $${u.breakeven_cpa_usd} · 止血 &lt;${u.ad_stop_loss_roas_2d}x</div></div>
        <div class="kpi-card"><div class="kpi-k">当前渠道净毛利率</div><div class="kpi-v num" style="color:${econ.margin_locked ? 'var(--red)' : 'var(--green)'}">${u.effective_margin_pct}%</div><div class="kpi-s">渠道目标 ROAS &ge; ${u.target_roas}x</div></div>
      `;
    }
  }

  function filterTickets(f, btn) {
    activeTicketFilter = f;
    document.querySelectorAll("#ticket-filter-bar .b-chip").forEach(b => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    renderTicketsTable();
  }

  function renderTicketsTable() {
    if (!latestDiag) return;
    const rows = latestDiag.tickets.filter(t => {
      if (activeTicketFilter === "ALL") return true;
      if (activeTicketFilter === "P0") return t.priority.includes("P0");
      if (activeTicketFilter === "P1") return t.priority.includes("P1");
      if (activeTicketFilter === "LOCKED") return t.priority.includes("LOCKED");
      return true;
    });
    const p = runtimeConfigData ? runtimeConfigData.params : { g5_hook_3s_min_pct: 25, g5_link_ctr_min_pct: 0.8, g5_fatigue_frequency_max: 5, g6_lpv_rate_min_pct: 70, g6_atc_rate_min_pct: 3, g6_ic_to_atc_min_pct: 60 };

    document.getElementById("five-part-tbody").innerHTML = rows.map(t => {
      const fp = t.five_part_contract;
      const fn = t.funnel_snapshot || {};
      const bCls = t.priority.includes("P0") ? "b-red" : (t.priority.includes("LOCKED") ? "b-amber" : (t.priority.includes("GRADUATE") || t.priority.includes("HEALTHY") ? "b-green" : "b-cyan"));
      const lockHtml = (t.gates_locked && t.gates_locked.length)
        ? t.gates_locked.map(g => `<div style="color:#fcd34d;font-size:11px;margin-top:4px;">🔒 ${escapeHtml(g)}</div>`).join("")
        : `<div style="color:#6ee7b7;font-size:11px;margin-top:4px;">✅ 8 道安全闸全通</div>`;
      const chainHtml = fn.spend_usd !== undefined ? `
        <div class="funnel-row">
          <span class="f-pill ${measuredClass(fn.hook_3s_pct, p.g5_hook_3s_min_pct)}">3s:${pctOrUnmeasured(fn.hook_3s_pct)}</span>
          <span class="f-pill ${measuredClass(fn.link_ctr_pct, p.g5_link_ctr_min_pct)}">CTR:${pctOrUnmeasured(fn.link_ctr_pct)}</span>
          <span class="f-pill ${measuredClass(fn.freq, p.g5_fatigue_frequency_max, true)}">Freq:${Number(fn.freq) === 0 ? '未测' : fn.freq}</span>
          <span class="f-pill ${measuredClass(fn.lpv_pct, p.g6_lpv_rate_min_pct)}">LPV:${pctOrUnmeasured(fn.lpv_pct)}</span>
          <span class="f-pill ${measuredClass(fn.atc_pct, p.g6_atc_rate_min_pct)}">ATC:${pctOrUnmeasured(fn.atc_pct)}</span>
          <span class="f-pill ${measuredClass(fn.ic_atc_pct, p.g6_ic_to_atc_min_pct)}">IC/ATC:${pctOrUnmeasured(fn.ic_atc_pct)}</span>
          <span class="f-pill ${fn.roas < 3 ? 'bad' : 'ok'}">ROAS:${fn.roas}x</span>
        </div>` : "";
      return `<tr>
        <td><strong>${escapeHtml(t.ad_id)}</strong><div style="font-size:11.5px;color:#cbd5e1;margin:2px 0;">${escapeHtml((t.headline || '').slice(0, 38))}</div><span class="tag">${escapeHtml(t.sku_code)} · ${escapeHtml(t.channel)}</span><div style="font-size:11px;color:var(--text-muted);margin-top:2px;">${escapeHtml(t.campaign_role)}</div></td>
        <td><span class="badge ${bCls}">${escapeHtml(t.priority)}</span><div style="font-family:var(--mono);font-size:10.5px;margin-top:4px;color:var(--text-dim);">${escapeHtml(t.automation_level)}</div>${lockHtml}</td>
        <td><strong>${escapeHtml(fp["1_anomaly"])}</strong>${chainHtml}<div style="font-size:11px;color:var(--text-dim);margin-top:5px;">${escapeHtml(fp["2_evidence"])}</div></td>
        <td style="color:var(--text-dim);">${escapeHtml(fp["3_root_cause"])}</td>
        <td><strong style="color:#fff;">${escapeHtml(fp["4_smallest_action"])}</strong><div style="font-size:11px;color:var(--cyan);margin-top:4px;">复核/回滚: ${escapeHtml(fp["5_impact_and_review"])}</div></td>
      </tr>`;
    }).join("");
  }

  async function refreshLeftBrain() {
    const sku = document.getElementById("sel-sku").value || "M5";
    const channel = document.getElementById("sel-channel").value || "tiktok_shop";
    const budget = parseFloat(document.getElementById("inp-budget").value || "1500");

    const [slotRes, diagRes, mmRes] = await Promise.all([
      fetch("/api/slot-scheduler", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ total_daily_budget_usd: budget, sku_code: sku, channel: channel, active_testing_ads: 2 })
      }).then(r => r.json()),
      fetch("/api/v3-diagnose", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ daily_budget_usd: budget, simulate_p0_halt: simulateP0 })
      }).then(r => r.json()),
      fetch("/api/mismatches").then(r => r.json())
    ]);

    latestSlotPlan = slotRes;
    latestDiag = diagRes;
    renderCaliberStrip();
    renderTicketsTable();
    renderL0ReconciliationUI(diagRes);

    const p0Cnt = diagRes.tickets.filter(t => t.priority.includes("P0")).length;
    document.getElementById("nav-p0-count").textContent = p0Cnt ? `${p0Cnt} P0` : `${diagRes.tickets.length}`;
    document.getElementById("nav-mm-count").textContent = `${mmRes.length}`;

    // Meta Audit Summary inside Dropzone
    const ds = diagRes.data_source;
    const acc = diagRes.account_summary;
    const auditWarnings = (ds && ds.warnings && ds.warnings.length)
      ? `<div style="color:var(--amber);font-size:11px;margin-top:4px;">⚠️ ${ds.warnings.map(escapeHtml).join(" | ")}</div>`
      : "";
    document.getElementById("meta-audit-summary").innerHTML = ((!ds || ds.mode === "default_momcozy_snapshot")
      ? `当前数据源：内置 Momcozy 基准快照（${acc.ads_evaluated} 条广告 · 汇总花费 $${acc.total_spend_usd}）`
      : `✅ 已挂载真实 Meta 报表 <strong>${escapeHtml(ds.source_filename)}</strong> · 币种 <span class="badge b-green">${escapeHtml(ds.detected_currency)} (FX ${escapeHtml(ds.fx_rate_to_usd)})</span> · 编码 ${escapeHtml(ds.encoding_used)} · 剥离汇总 ${escapeHtml(ds.summary_or_empty_rows_skipped)} 行 · 合并按天 ${escapeHtml(ds.daily_breakdown_rows_merged)} 行 &rarr; <strong>${escapeHtml(ds.unique_ads_loaded)} 条广告</strong>`) + auditWarnings;

    // Economics Gate Banner
    const econ = slotRes.economics_gate;
    const banner = document.getElementById("econ-gate-banner");
    banner.className = `gate-alert ${econ.gate_passed ? '' : 'blocked'}`;
    banner.innerHTML = econ.gate_passed
      ? `<strong>✅ 货盘毛利与库存双闸放行 (${escapeHtml(econ.sku.sku_code)} · 库存 ${escapeHtml(econ.sku.inventory_rate_pct)}%)</strong>：${escapeHtml(econ.prescribed_pivot)}`
      : `<strong>🚨 货盘风控硬拦截 (${econ.block_reasons.map(escapeHtml).join(" | ")})</strong><br/>👉 <strong>纠偏策略</strong>：${escapeHtml(econ.prescribed_pivot)}`;

    const sm = slotRes.slot_math;
    const bs = slotRes.budget_split;
    document.getElementById("slot-math-grid").innerHTML = `
      <div class="slot-mini"><div class="k">${bs.scaling_ratio_pct}%/${bs.testing_ratio_pct}% 切分</div><div class="v num">$${bs.scaling_80_daily_usd} / $${bs.testing_20_daily_usd}</div></div>
      <div class="slot-mini"><div class="k">Testing 槽位 / 空余</div><div class="v num">${sm.max_testing_slots} 槽 (余 ${sm.open_slots_available})</div></div>
      <div class="slot-mini"><div class="k">Day 7 Fair Share</div><div class="v num">$${sm.day7_fair_share_min_spend_usd}</div></div>
      <div class="slot-mini"><div class="k">5天 +${bs.safe_5d_scale_step_pct}% 上限</div><div class="v num" style="color:var(--green)">$${bs.safe_5d_scaling_plus20_usd}</div></div>
    `;

    const qBox = document.getElementById("slot-queue-box");
    qBox.innerHTML = slotRes.recommended_slot_queue.length === 0
      ? `<div class="sub-box" style="color:#fda4af;border-color:rgba(244,63,94,0.35);">🔒 无可用上新槽位（库存触发防断货锁，或当前活跃测试广告已达上限 ${sm.max_testing_slots} 条，严禁超发稀释学习期预算！）</div>`
      : slotRes.recommended_slot_queue.map(q => `
        <div class="sub-box" style="border-left:3px solid var(--brand);">
          <div style="display:flex;justify-content:space-between;font-size:12px;">
            <strong>槽位 #${escapeHtml(q.slot_index)} · ${escapeHtml(q.pain_point_cluster)} × ${escapeHtml(q.maternal_persona)}</strong>
            <span class="badge b-cyan">Opp ${escapeHtml(q.opportunity_score)}</span>
          </div>
          <div style="font-size:11.5px;color:var(--text-dim);margin-top:3px;">
            产线: <strong>${escapeHtml(q.assigned_sku)}</strong> · 护栏: <span style="color:#fcd34d">${escapeHtml(q.offer_guardrail)}</span><br/>
            <span style="color:var(--text-muted)">${escapeHtml(q.day7_kill_rule)}</span>
          </div>
        </div>`).join("");

    document.getElementById("mismatch-tbody").innerHTML = mmRes.map(r => `
      <tr>
        <td><strong>${escapeHtml(r.brand)}</strong><div class="num" style="font-size:11px;color:var(--text-muted);">${escapeHtml(r.ad_id)} · ${escapeHtml(r.days_active)}d</div></td>
        <td><strong>${escapeHtml(r.headline)}</strong><div style="font-size:11.5px;color:var(--text-dim);">${escapeHtml(r.body_copy.slice(0, 82))}...</div></td>
        <td><div class="num" style="font-size:10.5px;color:var(--cyan);">${escapeHtml(r.landing_page_url)}</div><div style="font-size:12px;">${escapeHtml(r.lp_hero_text)}</div></td>
        <td>${r.message_match !== 'MATCHES' ? `<span class="badge b-red">${escapeHtml(r.message_match)}</span>` : ''}${r.claim_risk === 'high_fda_medical_risk' ? `<div style="margin-top:4px;"><span class="badge b-red">HIGH_FDA_RISK</span></div>` : ''}</td>
        <td><strong>${escapeHtml(r.action_recommendation)}</strong>${r.brand !== 'Momcozy' ? `<div style="margin-top:6px;"><button class="btn" style="padding:4px 9px;font-size:11px;" onclick="openBrief('${jsStr(r.brand)}')">🎬 反击脚本</button></div>` : ''}</td>
      </tr>`).join("");
  }

  // ==================== COMPETITOR INTEL VIEW ====================
  async function loadIntelView() {
    await pickFingerprintBrand("Momcozy");
    const ws = await (await fetch("/api/whitespace")).json();
    document.getElementById("intel-ws-box").innerHTML = ws.map(it => {
      const comp = (it.dominant_competitors && it.dominant_competitors[0]) || "Eufy";
      return `<div class="sub-box" style="border-left:3px solid var(--brand);">
        <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;">
          <strong>${escapeHtml(it.pain_point_cluster)} × ${escapeHtml(it.maternal_persona)}</strong>
          <span class="badge b-cyan">Opp ${escapeHtml(it.opportunity_score)} · Momcozy ${escapeHtml(it.momcozy_share_pct)}%</span>
        </div>
        <div style="font-size:12px;color:var(--text-dim);margin-bottom:8px;">${escapeHtml(it.strategic_angle)}</div>
        <button class="btn" style="padding:5px 10px;font-size:11px;" onclick="openBrief('${jsStr(comp)}', '${jsStr(it.pain_point_cluster)}')">🎬 生成针对 ${escapeHtml(comp)} 的 Momcozy 反击脚本</button>
      </div>`;
    }).join("");
  }

  async function pickFingerprintBrand(brand, btn) {
    if (btn) {
      document.querySelectorAll("#fp-brand-chips .b-chip").forEach(c => c.classList.remove("active"));
      btn.classList.add("active");
    }
    const data = await (await fetch(`/api/fingerprint?brand=${encodeURIComponent(brand)}`)).json();
    document.getElementById("fp-tag").textContent = `${brand} (${data.ad_count} Ads) · LP Match ${data.lp_match_rate}%`;
    const names = { pain_point_cluster: "核心母婴痛点簇", hook_archetype: "前 3 秒钩子原型", trust_insurance_lever: "信任与医保杠杆" };
    let html = "";
    for (const k of ["pain_point_cluster", "hook_archetype", "trust_insurance_lever"]) {
      html += `<div style="margin-bottom:12px;"><div class="sub-hd">${names[k]}</div>`;
      for (const r of (data.distributions[k] || []).slice(0, 3)) {
        html += `<div class="mbar"><div class="mbar-top"><span>${escapeHtml(r.label)} (${r.count})</span><strong class="num">${r.pct}%</strong></div><div class="mbar-bg"><div class="mbar-fg" style="width:${Math.min(100, r.pct)}%"></div></div></div>`;
      }
      html += `</div>`;
    }
    document.getElementById("fp-bars-box").innerHTML = html;
  }

  // ==================== UNIFIED PARAMETER & CALIBER CONFIG PAGE ====================
  async function loadRuntimeConfig() {
    runtimeConfigData = await (await fetch("/api/runtime-config")).json();
    draftParams = { ...runtimeConfigData.params };
    draftSkus = {};
    runtimeConfigData.skus.forEach(s => { draftSkus[s.sku_code] = { ...s }; });
    populateSkuDropdown(runtimeConfigData.skus);
    document.getElementById("nav-cfg-badge").textContent = `${runtimeConfigData.schema.length} 项`;
    renderPresetsDeck();
    renderConfigCards();
    renderSkuConfigTable();
    updateDirtyDock();
  }

  function filterConfigGroup(group, btn) {
    activeConfigGroup = group;
    document.querySelectorAll("#cfg-group-nav .b-chip").forEach(b => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    renderConfigCards();
  }

  function renderConfigCards() {
    if (!runtimeConfigData) return;
    const q = (document.getElementById("cfg-search").value || "").trim().toLowerCase();
    const container = document.getElementById("cfg-groups-container");
    const skuSec = document.getElementById("cfg-sku-section");

    skuSec.style.display = (activeConfigGroup === "ALL" || activeConfigGroup === "sku_matrix") ? "block" : "none";
    if (activeConfigGroup === "sku_matrix") {
      container.innerHTML = "";
      return;
    }

    const groupsMap = new Map();
    for (const item of runtimeConfigData.schema) {
      if (activeConfigGroup !== "ALL" && item.group !== activeConfigGroup) continue;
      if (q) {
        const hay = `${item.label} ${item.key} ${item.caliber} ${item.formula} ${item.source} ${item.group_title}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }
      if (!groupsMap.has(item.group)) groupsMap.set(item.group, { title: item.group_title, items: [] });
      groupsMap.get(item.group).items.push(item);
    }

    let html = "";
    for (const [gKey, gObj] of groupsMap.entries()) {
      html += `<div style="margin-bottom:22px;">
        <div class="card-hd" style="margin-bottom:12px;"><h3>${gObj.title}</h3><span class="tag">${gObj.items.length} 项参数</span></div>
        <div class="cfg-grid">
          ${gObj.items.map(it => {
            const val = draftParams[it.key];
            const isDirty = Number(val) !== Number(runtimeConfigData.params[it.key]);
            const isNonDefault = Number(val) !== Number(it.default);
            return `<div class="param-card ${isDirty ? 'dirty' : ''}" id="pcard-${it.key}">
              <div class="param-top">
                <div>
                  <div class="param-title">${it.label} ${isDirty ? '<span class="badge b-amber">待保存</span>' : (isNonDefault ? '<span class="badge b-cyan">自定义生效中</span>' : '')}</div>
                  <div class="param-key">${it.key} · 出厂默认: ${it.default} ${it.unit}</div>
                </div>
                <div class="param-input-wrap">
                  <input type="number" value="${val}" min="${it.min}" max="${it.max}" step="${it.step}"
                         onchange="onParamChange('${it.key}', this.value, '${it.type}')" />
                  <span class="param-unit">${it.unit}</span>
                </div>
              </div>
              <div class="param-caliber"><strong style="color:#e2e8f0;">业务口径：</strong>${it.caliber}</div>
              <div class="param-formula">公式: ${escapeHtml(it.formula)}</div>
              <div class="param-meta">
                <span>规则出处：<code>${it.source}</code></span>
                <span>允许范围：[${it.min}, ${it.max}]</span>
              </div>
            </div>`;
          }).join("")}
        </div>
      </div>`;
    }
    container.innerHTML = html || `<div class="sub-box" style="text-align:center;color:var(--text-muted);padding:24px;">未匹配到相关参数，请尝试其他关键词。</div>`;
  }

  function renderSkuConfigTable() {
    if (!runtimeConfigData) return;
    const skus = Object.values(draftSkus);
    document.getElementById("cfg-sku-tbody").innerHTML = skus.map(s => `
      <tr>
        <td>
          <strong>${s.sku_code}</strong> · ${s.display_name}
          <div style="font-family:var(--mono);font-size:10.5px;color:var(--cyan);">${s.tactical_role} · ${s.maternal_lifecycle}</div>
        </td>
        <td><input type="number" step="1" style="width:82px;" value="${s.aov_usd}" onchange="onSkuChange('${s.sku_code}','aov_usd',this.value)" /></td>
        <td><input type="number" step="0.5" style="width:74px;" value="${s.base_gross_margin_pct}" onchange="onSkuChange('${s.sku_code}','base_gross_margin_pct',this.value)" /></td>
        <td><input type="number" step="0.5" style="width:74px;" value="${s.tiktok_net_margin_pct}" onchange="onSkuChange('${s.sku_code}','tiktok_net_margin_pct',this.value)" /></td>
        <td><input type="number" step="0.5" style="width:74px;" value="${s.inventory_rate_pct}" onchange="onSkuChange('${s.sku_code}','inventory_rate_pct',this.value)" /></td>
        <td><input type="number" step="20" style="width:82px;" value="${s.expected_180d_ltv_rmb}" onchange="onSkuChange('${s.sku_code}','expected_180d_ltv_rmb',this.value)" /></td>
        <td><input type="number" step="0.02" style="width:72px;" value="${s.amazon_halo_multiplier}" onchange="onSkuChange('${s.sku_code}','amazon_halo_multiplier',this.value)" /></td>
        <td><input type="checkbox" ${s.insurance_eligible ? 'checked' : ''} onchange="onSkuBoolChange('${s.sku_code}','insurance_eligible',this.checked)" style="width:16px;height:16px;cursor:pointer;" /></td>
      </tr>
    `).join("");
  }

  function onParamChange(key, rawVal, type) {
    draftParams[key] = type === "int" ? parseInt(rawVal, 10) : parseFloat(rawVal);
    renderConfigCards();
    updateDirtyDock();
  }
  function onSkuChange(code, field, rawVal) {
    draftSkus[code][field] = parseFloat(rawVal);
    updateDirtyDock();
  }
  function onSkuBoolChange(code, field, checked) {
    draftSkus[code][field] = checked;
    updateDirtyDock();
  }

  function countDirtyFields() {
    if (!runtimeConfigData) return 0;
    let n = 0;
    for (const [k, v] of Object.entries(draftParams)) {
      if (Number(v) !== Number(runtimeConfigData.params[k])) n++;
    }
    for (const orig of runtimeConfigData.skus) {
      const cur = draftSkus[orig.sku_code];
      if (!cur) continue;
      for (const f of ["aov_usd","base_gross_margin_pct","tiktok_net_margin_pct","inventory_rate_pct","expected_180d_ltv_rmb","amazon_halo_multiplier","insurance_eligible"]) {
        if (String(cur[f]) !== String(orig[f])) n++;
      }
    }
    return n;
  }

  function updateDirtyDock() {
    const n = countDirtyFields();
    document.getElementById("dirty-count").textContent = n;
    document.getElementById("save-dock").classList.toggle("visible", n > 0);
  }

  function discardConfigEdits() {
    loadRuntimeConfig();
    showToast("已撤销未保存修改");
  }

  async function saveRuntimeConfig() {
    const resp = await fetch("/api/runtime-config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params: draftParams, skus: Object.values(draftSkus) })
    });
    const payload = await resp.json();
    if (!resp.ok) {
      showToast("❌ 参数保存被拦截: " + (payload.error || "校验失败"));
      return;
    }
    runtimeConfigData = payload;
    draftParams = { ...runtimeConfigData.params };
    draftSkus = {};
    runtimeConfigData.skus.forEach(s => { draftSkus[s.sku_code] = { ...s }; });
    populateSkuDropdown(runtimeConfigData.skus);
    renderPresetsDeck();
    renderConfigCards();
    renderSkuConfigTable();
    updateDirtyDock();
    await refreshLeftBrain();
    showToast("✅ 全部参数与 SKU 账本已持久化并全局实时生效！");
  }

  async function resetAllConfigDefaults() {
    runtimeConfigData = await (await fetch("/api/runtime-config/reset", { method: "POST" })).json();
    draftParams = { ...runtimeConfigData.params };
    draftSkus = {};
    runtimeConfigData.skus.forEach(s => { draftSkus[s.sku_code] = { ...s }; });
    populateSkuDropdown(runtimeConfigData.skus);
    renderConfigCards();
    renderSkuConfigTable();
    updateDirtyDock();
    await refreshLeftBrain();
    showToast("↺ 已恢复全部出厂默认参数并全局重算");
  }

  // ==================== UPLOADS & ACTIONS ====================
  async function uploadMetaFileObject(file) {
    const budget = parseFloat(document.getElementById("inp-budget").value || "1500");
    const fd = new FormData();
    fd.append("file", file);
    const resp = await fetch(`/api/upload-meta-csv?daily_budget_usd=${budget}`, { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) {
      showToast("❌ Meta CSV 拦截: " + (data.error || "格式错误"));
      return;
    }
    await refreshLeftBrain();
    switchView("tickets", document.getElementById("nav-tickets"));
    showToast(`✅ 成功导入 ${data.import_report.unique_ads_loaded} 条 Meta 广告（${data.import_report.detected_currency}）`);
  }

  async function uploadMetaPerformanceCSV(ev) {
    const file = ev.target.files[0];
    if (!file) return;
    ev.target.value = "";
    await uploadMetaFileObject(file);
  }

  async function resetMetaSnapshot() {
    await fetch("/api/reset-meta-performance", { method: "POST" });
    await refreshLeftBrain();
    showToast("↺ 已恢复内置 Momcozy 基准快照");
  }

  async function uploadCompetitorCSV(ev) {
    const file = ev.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    await fetch("/api/upload-csv", { method: "POST", body: fd });
    ev.target.value = "";
    await refreshLeftBrain();
    await loadIntelView();
    showToast("✅ 竞品情报 CSV 拆解完成");
  }

  function inspectImportReport() {
    if (!latestDiag) return;
    const ds = latestDiag.data_source || {};
    openDrawer(
      "Meta Ads Manager CSV 口径与表头对账单",
      ds.source_filename || "默认内置快照",
      [
        ["识别币种", `${ds.detected_currency || "USD"} (FX ${ds.fx_rate_to_usd || 1})`],
        ["文件编码", ds.encoding_used || "utf-8"],
        ["读取原始行数", ds.raw_rows_read || 5],
        ["剥离汇总/空行", ds.summary_or_empty_rows_skipped || 0],
        ["合并按天细分行", ds.daily_breakdown_rows_merged || 0],
        ["净入库广告数", ds.unique_ads_loaded || 5],
      ],
      ds
    );
  }

  async function openBrief(competitor, painPoint = "") {
    const url = `/api/generate-brief?competitor=${encodeURIComponent(competitor)}` + (painPoint ? `&pain_point=${encodeURIComponent(painPoint)}` : "");
    const res = await (await fetch(url)).json();
    openDrawer(
      `Momcozy 针对 ${competitor} 的反击拍摄脚本`,
      `迎战产线：${res.momcozy_hero_sku || "Momcozy"}`,
      [
        ["对标竞品常青标题", res.competitor_reference_headline],
        ["已验证存活天数", `${res.proven_days_active} 天`],
        ["前 3 秒视觉钩子", res.visual_hook_first_3s],
        ["核心口播台词", res.spoken_script_core],
        ["落地页首屏闭环要求", res.landing_page_match_checklist],
        ["FDA 医疗合规护栏", res.fda_compliance_guardrail],
      ],
      res
    );
  }

  async function proposeKBCard(competitor) {
    const res = await (await fetch(`/api/propose-kb-card?competitor=${encodeURIComponent(competitor)}&run_audit=true`, { method: "POST" })).json();
    const ext = res.external_kb_audit || {};
    const auditLabel = ext.executed
      ? (ext.passed ? `✅ kb_audit.py 验收通过 (${ext.duration_ms || "?"}ms)` : `❌ kb_audit.py 报错 (code ${ext.returncode})`)
      : `ℹ️ 本地 9 字段预检${res.kb_audit_passed ? "通过" : "失败"} (${ext.reason || "未配置本地 AD-Agent 路径"})`;
    const bodyText =
      (res.card_markdown_preview || "") +
      "\n\n=== External AD-Agent kb_audit.py Output ===\n" +
      JSON.stringify(ext, null, 2) +
      "\n\n=== Ontology Graph ===\n" +
      JSON.stringify(res.ontology_preview, null, 2);
    openDrawer(
      res.ad_agent_connected ? "📚 已直投本地 AD-Agent/staging/ 并完成审计" : "📚 已投递至本地兜底 staging/ 目录",
      `模式：${res.bridge_mode || "legacy"} · 状态：${res.status}`,
      [
        ["跨仓直连状态", res.ad_agent_connected ? `已连接 (${res.ad_agent_repo_path})` : "未检测到本地 AD-Agent（使用兜底目录）"],
        ["kb_audit.py 验收结果", auditLabel],
        ["Markdown 卡片路径", res.staging_markdown_path || res.planned_markdown_path],
        ["Staging 清单路径", res.staging_manifest_path || res.staging_ontology_path],
      ],
      bodyText,
      true
    );
  }

  function exportWeeklySnapshot(downloadOnly = false) {
    const sku = document.getElementById("sel-sku")?.value || "M5";
    const channel = document.getElementById("sel-channel")?.value || "tiktok_shop";
    const budget = parseFloat(document.getElementById("inp-budget")?.value || "1500");
    const url = `/api/export-weekly-report?daily_budget_usd=${encodeURIComponent(budget)}&sku_code=${encodeURIComponent(sku)}&channel=${encodeURIComponent(channel)}&simulate_p0_halt=${simulateP0}&download=${downloadOnly}`;
    window.open(url, "_blank");
    showToast(downloadOnly ? "⬇ 正在下载本周战报 HTML 快照..." : "📄 已在新标签页打开高管战报（点击右上角可一键另存 PDF）");
  }

  async function triggerWebhookAlert() {
    const res = await (await fetch("/api/push-alert", { method: "POST" })).json();
    openDrawer(
      "飞书 / 钉钉加签交互式战报预览",
      `推送模式：${res.status}`,
      [
        ["Momcozy P0 漏损单", `${res.summary?.momcozy_p0_leaks || 0} 条`],
        ["竞品常青威胁雷达", `${res.summary?.competitor_evergreen_tracked || 0} 条`],
      ],
      res
    );
  }

  // Drag & Drop Wiring for Meta CSV Dropzone
  const dz = document.getElementById("meta-dropzone");
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault(); dz.classList.remove("dragover");
    const f = e.dataTransfer.files[0];
    if (f) uploadMetaFileObject(f);
  });

// ==================== v3.3 SCENARIO PRESETS LOGIC ====================
  function renderPresetsDeck() {
    if (!runtimeConfigData || !runtimeConfigData.presets) return;
    const activeName = runtimeConfigData.active_preset_name || "自定义微调中";
    const pill = document.getElementById("cfg-active-preset-pill");
    if (pill) pill.textContent = `当前生效：${activeName}`;
    const hdrPill = document.getElementById("header-preset-pill");
    if (hdrPill) hdrPill.textContent = `🎛️ ${activeName}`;

    const grid = document.getElementById("presets-grid");
    if (!grid) return;
    grid.innerHTML = runtimeConfigData.presets.map(p => {
      const activeBadge = p.is_active ? `<span class="badge b-green">● 生效中</span>` : `<span class="badge b-cyan">${escapeHtml(p.badge)}</span>`;
      const delBtn = p.is_builtin
        ? ""
        : `<button class="btn" style="padding:5px 9px;font-size:11px;color:#fda4af;" onclick="deleteCustomPresetUI('${jsStr(p.preset_id)}','${jsStr(p.name)}')">🗑️ 删除</button>`;
      return `<div class="preset-card ${p.is_active ? 'active' : ''}">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
            <strong style="font-size:13.5px;color:#fff;">${escapeHtml(p.name)}</strong>
            ${activeBadge}
          </div>
          <div style="font-size:11.5px;color:var(--text-dim);line-height:1.5;margin-bottom:9px;">${escapeHtml(p.description)}</div>
          <div class="preset-pills">
            ${(p.highlights || []).map(h => `<span class="preset-pill">${escapeHtml(h)}</span>`).join("")}
          </div>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:4px;">
          <button class="btn ${p.is_active ? '' : 'primary'}" style="flex:1;justify-content:center;padding:6px 10px;font-size:11.5px;"
                  onclick="applyPresetUI('${jsStr(p.preset_id)}')">
            ${p.is_active ? '✓ 当前正在使用' : '⚡ 一键切换至此模式'}
          </button>
          ${delBtn}
        </div>
      </div>`;
    }).join("");
  }

  async function applyPresetUI(presetId) {
    const resp = await fetch("/api/runtime-config/presets/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ preset_id: presetId, dry_run: false })
    });
    const res = await resp.json();
    if (!resp.ok) {
      showToast("❌ 切换失败: " + (res.error || "未知错误"));
      return;
    }
    runtimeConfigData = res.payload;
    draftParams = { ...runtimeConfigData.params };
    draftSkus = {};
    runtimeConfigData.skus.forEach(s => { draftSkus[s.sku_code] = { ...s }; });
    populateSkuDropdown(runtimeConfigData.skus);
    renderPresetsDeck();
    renderConfigCards();
    renderSkuConfigTable();
    updateDirtyDock();
    await refreshLeftBrain();
    showToast(`⚡ 已切换至「${res.preset_name}」（变更 ${res.changes_applied.length} 项参数并全局生效）`);
  }

  async function saveCurrentAsCustomPreset() {
    const nameEl = document.getElementById("new-preset-name");
    const descEl = document.getElementById("new-preset-desc");
    const skuChk = document.getElementById("new-preset-skus");
    const name = (nameEl.value || "").trim();
    if (!name) {
      showToast("⚠️ 请先输入自定义预设名称");
      nameEl.focus();
      return;
    }
    const resp = await fetch("/api/runtime-config/presets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: name,
        description: (descEl.value || "").trim(),
        include_skus: !!skuChk.checked,
        params: draftParams,
        skus: Object.values(draftSkus)
      })
    });
    const res = await resp.json();
    if (!resp.ok) {
      showToast("❌ 保存失败: " + (res.error || "未知错误"));
      return;
    }
    nameEl.value = "";
    descEl.value = "";
    runtimeConfigData = res.payload;
    draftParams = { ...runtimeConfigData.params };
    draftSkus = {};
    runtimeConfigData.skus.forEach(s => { draftSkus[s.sku_code] = { ...s }; });
    populateSkuDropdown(runtimeConfigData.skus);
    renderPresetsDeck();
    renderConfigCards();
    renderSkuConfigTable();
    updateDirtyDock();
    await refreshLeftBrain();
    showToast(`⭐ 已保存并激活自定义预设「${res.name}」`);
  }

  async function deleteCustomPresetUI(presetId, presetName) {
    if (!confirm(`确认删除自定义预设「${presetName}」吗？`)) return;
    const resp = await fetch(`/api/runtime-config/presets/${encodeURIComponent(presetId)}`, { method: "DELETE" });
    const res = await resp.json();
    if (!resp.ok) {
      showToast("❌ 删除失败: " + (res.error || "内置预设不可删除"));
      return;
    }
    runtimeConfigData = res.payload;
    renderPresetsDeck();
    showToast(`🗑️ 已删除自定义预设「${presetName}」`);
  }

  // ==================== v3.6 REAL L0 G2 ORDER RECONCILIATION ====================
  function renderL0ReconciliationUI(diagRes) {
    const l0 = diagRes.l0_gate || {};
    const rec = diagRes.l0_reconciliation;
    const badge = document.getElementById("g2-status-badge");
    const summary = document.getElementById("g2-reconcile-summary");
    const warPill = document.getElementById("war-l0-pill");
    if (warPill) {
      if (l0.p0_halt) {
        warPill.className = "badge b-red";
        warPill.textContent = `🚨 P0-HALT 熔断中 (G2差异 ${l0.metrics?.order_discrepancy_pct}%)`;
      } else if (rec && rec.g2_status === "G2_WARNING_WATCH") {
        warPill.className = "badge b-amber";
        warPill.textContent = `⚠️ G2 观察 (差异 ${rec.order_discrepancy_pct}%)`;
      } else {
        warPill.className = "badge b-green";
        warPill.textContent = rec ? `✅ G2 真实对账正常 (${rec.order_discrepancy_pct}%)` : "✅ L0 默认正常 (7.5%)";
      }
    }
    if (!badge || !summary) return;
    if (!rec) {
      badge.className = l0.p0_halt ? "badge b-red" : "badge b-green";
      badge.textContent = l0.p0_halt ? "🚨 手工模拟 P0-HALT" : "默认基线 7.5% (未上传真实订单表)";
      summary.textContent = "上传 Shopify 订单明细/汇总或 Amazon 业务报告 CSV，自动计算 Meta 归因单与真实订单差异率。";
      return;
    }
    badge.className = rec.p0_halt_triggered ? "badge b-red" : (rec.g2_status === "G2_WARNING_WATCH" ? "badge b-amber" : "badge b-green");
    badge.textContent = rec.p0_halt_triggered ? `🚨 ${rec.g2_status} · 差异 ${rec.order_discrepancy_pct}% > ${rec.halt_threshold_pct}%` : `✅ ${rec.g2_status} · 差异 ${rec.order_discrepancy_pct}%`;
    summary.innerHTML =
      `已对账 <strong>${escapeHtml(rec.source_filename)}</strong> (${escapeHtml(rec.platform).toUpperCase()} · ${escapeHtml(rec.effective_scope)})：` +
      `Meta 归因 <strong>${rec.meta_orders_count} 单</strong> ($${rec.meta_revenue_usd}) vs 后台真实 <strong>${rec.real_orders_count} 单</strong> ($${rec.real_revenue_usd})` +
      ` · 剔除退款/取消 ${rec.cancelled_or_refunded_excluded} 单 · 合并多商品拆单 ${rec.multi_line_items_deduped} 行` +
      `<div style="margin-top:4px;color:${rec.p0_halt_triggered ? '#fda4af' : '#7dd3fc'};"><strong>${escapeHtml(rec.direction)}：</strong>${escapeHtml(rec.diagnosis_note)}</div>`;
  }

  async function uploadOrdersFileObject(file) {
    const budget = parseFloat(document.getElementById("inp-budget")?.value || "1500");
    const fd = new FormData();
    fd.append("file", file);
    const resp = await fetch(`/api/upload-orders-csv?daily_budget_usd=${budget}`, { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) { showToast("❌ 订单 CSV 解析失败: " + (data.error || "格式错误")); return; }
    simulateP0 = false;
    await refreshLeftBrain();
    switchView("tickets", document.getElementById("nav-tickets"));
    const rec = data.reconciliation;
    showToast(rec.p0_halt_triggered ? `🚨 实测三方差异 ${rec.order_discrepancy_pct}% 超红线，已触发 G2 P0-HALT！` : `✅ G2 对账完成：差异率 ${rec.order_discrepancy_pct}%`);
  }
  async function uploadOrdersReconcileCSV(ev) {
    const file = ev.target.files[0]; if (!file) return; ev.target.value = ""; await uploadOrdersFileObject(file);
  }
  async function resetOrdersReconciliation() {
    await fetch("/api/reset-orders-reconciliation", { method: "POST" });
    await refreshLeftBrain();
    showToast("↺ 已清除真实订单对账，恢复默认 L0 状态");
  }

  const odz = document.getElementById("orders-dropzone");
  if (odz) {
    odz.addEventListener("dragover", (e) => { e.preventDefault(); odz.classList.add("dragover"); });
    odz.addEventListener("dragleave", () => odz.classList.remove("dragover"));
    odz.addEventListener("drop", (e) => { e.preventDefault(); odz.classList.remove("dragover"); const f = e.dataTransfer.files[0]; if (f) uploadOrdersFileObject(f); });
  }

  // Boot sequence: load live config first so all dropdowns & formulas mirror active runtime state
  (async function boot() {
    initMatrixTiles(144);
    await loadRuntimeConfig();
    await refreshLeftBrain();
    setTimeout(() => startCategoryStream("whole_category"), 300);
  })();
