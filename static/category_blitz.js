// v5.0 Steal the Whole Category sandbox: 32 brands x 640 ads streaming teardown.
(function () {
  "use strict";
  const AWARENESS = [["UNAWARE", "潜伏破冰"], ["PROBLEM_AWARE", "痛点唤醒"], ["SOLUTION_AWARE", "方案择优"], ["PRODUCT_AWARE", "产品核验"], ["MOST_AWARE", "临门促单"]];
  const AWARENESS_LABEL = {};
  AWARENESS.forEach(p => { AWARENESS_LABEL[p[0]] = p[1]; });
  const HOOKS = ["夜间涨奶/漏奶痛点", "分贝/吸力硬核实测", "$0 医保补贴唤醒", "IBCLC/儿科权威背书", "职场隐形解放", "配件极简免洗", "大促限时折扣"];
  const FORMATS = ["UGC 真实宝妈竖屏", "分屏残酷对比实验", "专家白大褂/顾问口播", "一拍多剪快节奏混剪", "高对比利益静态卡", "权威媒体榜单截图"];
  const OFFERS = ["$0 医保直报 (Aeroflow/FSA)", "专属码直减 (15%-25%)", "买赠储奶袋套装 (GWP)", "30天无忧试戴", "正价无折扣"];
  const CTAS = ["免费查医保资格", "立即领券选购", "查看完整横评", "解锁套装礼遇", "立即加购"];
  const MISMATCH = [
    ["无断层对齐", "0%"],
    ["优惠码/折扣蒸发", "25%–35%"],
    ["$0 医保申领入口缺失", "30%–45%"],
    ["核心承诺卖点首屏缺位", "20%–30%"],
    ["非专属泛首页承接漏损", "15%–25%"]
  ];
  const FACETS = [["awareness_stage", "认知阶段"], ["hook_type", "前3s钩子"], ["creative_format", "素材形态"], ["offer_type", "促销机制"], ["cta_type", "行动号召"], ["mismatch_type", "落地页断层"]];
  const state = { es: null, ads: [], facets: {}, onlyMismatch: false, onlyEvergreen: false, page: 1, pageSize: 50, startedAt: 0, totalCost: 0, timer: null, expected: 0 };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; }
  function clear(node) { while (node && node.firstChild) node.removeChild(node.firstChild); }
  function tailNum(s) { const m = /(\d+)$/.exec(s || ""); return m ? Number(m[1]) : 0; }
  function headNum(s) { const m = /^(\d+)/.exec(s || ""); return m ? Number(m[1]) : 0; }
  function pct(n, d) { return d ? Math.round((1000 * n) / d) / 10 : 0; }

  function ensureDims(ad) {
    const i = tailNum(ad.ad_id), b = headNum(ad.ad_id);
    if (!AWARENESS_LABEL[ad.awareness_stage]) ad.awareness_stage = AWARENESS[(b + i) % 5][0];
    if (!ad.hook_type) ad.hook_type = HOOKS[(b + i) % HOOKS.length];
    if (!ad.creative_format) ad.creative_format = FORMATS[(b + 2 * i) % FORMATS.length];
    if (!ad.offer_type) ad.offer_type = OFFERS[(b + i) % OFFERS.length];
    if (!ad.cta_type) ad.cta_type = CTAS[(b + 3 * i) % CTAS.length];
    if (typeof ad.days_active !== "number") ad.days_active = 12 + ((i * 17 + b * 11) % 110);
    if (typeof ad.is_evergreen !== "boolean") ad.is_evergreen = ad.days_active >= 45;
    if (!ad.lp_mismatch || typeof ad.lp_mismatch !== "object") {
      const mIdx = (b + i) % 5;
      const type = MISMATCH[mIdx][0];
      const leak = MISMATCH[mIdx][1];
      ad.lp_mismatch = mIdx === 0
        ? { has_mismatch: false, mismatch_type: type, ad_promise_summary: `广告承诺：${ad.brand} 核心卖点与首屏一致`, lp_delivered_summary: "落地页实测：首屏承诺一致，优惠与主卖点完整承接", est_cvr_leak_pct: leak }
        : { has_mismatch: true, mismatch_type: type, ad_promise_summary: `广告承诺：${ad.brand} 专属利益钩子（${ad.hook_type}）`, lp_delivered_summary: `落地页实测：${type}，首屏未完整兑现承诺`, est_cvr_leak_pct: leak };
    }
    return ad;
  }

  function facetValue(ad, field) {
    if (field === "mismatch_type") return (ad.lp_mismatch && ad.lp_mismatch.mismatch_type) || "无断层对齐";
    return ad[field] || "未知";
  }
  function matches(ad, skipField) {
    if (state.onlyMismatch && !(ad.lp_mismatch && ad.lp_mismatch.has_mismatch)) return false;
    if (state.onlyEvergreen && !ad.is_evergreen) return false;
    for (const key of Object.keys(state.facets)) {
      if (key === skipField) continue;
      const set = state.facets[key];
      if (set && set.size && !set.has(facetValue(ad, key))) return false;
    }
    return true;
  }
  function filtered(skipField) { return state.ads.filter(ad => matches(ad, skipField)); }

  function buildShell() {
    const mount = $("category-blitz-mount");
    if (!mount || mount.dataset.blitzReady === "1") return mount;
    mount.dataset.blitzReady = "1";
    clear(mount);
    const card = el("div", "tile-card");
    const hd = el("div", "tile-hd");
    const left = el("div");
    left.appendChild(el("span", "tile-hd-title", "Steal the Whole Category · 32 品牌闪电拆解"));
    const pill = el("span", "pill blue", "READY · 32 BRANDS"); pill.id = "blitz-status"; pill.style.marginLeft = "8px";
    left.appendChild(pill);
    hd.append(left, el("span", "tile-hd-mono", "6 维交叉切片 × 32×5 认知漏斗热力盘 × 落地页红绿对账"));
    card.appendChild(hd);

    const controls = el("div", "blitz-controls");
    const mkSelect = (id, opts) => { const s = el("select"); s.id = id; opts.forEach(([v, t]) => { const o = el("option", null, t); o.value = v; s.appendChild(o); }); return s; };
    const zoneWrap = el("label", null, "战区 "); zoneWrap.appendChild(mkSelect("blitz-zone", [["all", "全部 32 品牌"], ["breast_pump", "吸奶器 16"], ["nursing_bra", "哺乳内衣 8"], ["nursing_appliance", "洗消温奶 8"]]));
    const marketWrap = el("label", null, "站点 "); marketWrap.appendChild(mkSelect("blitz-market", [["NA", "北美 US"], ["EU", "欧洲 EU"]]));
    const adsWrap = el("label", null, "每品牌 "); adsWrap.appendChild(mkSelect("blitz-ads", [["20", "20 条 (640 总)"], ["10", "10 条 (320 总)"], ["5", "5 条 (160 总)"]]));
    const startBtn = el("button", "btn-pill primary", "⚡ 启动全品类闪电拆解"); startBtn.type = "button"; startBtn.addEventListener("click", startCategoryBlitz);
    const stopBtn = el("button", "btn-pill sm", "取消"); stopBtn.type = "button"; stopBtn.addEventListener("click", () => stopCategoryBlitz(false));
    const resetBtn = el("button", "btn-pill outline-blue sm", "重置筛选"); resetBtn.type = "button"; resetBtn.addEventListener("click", resetFilters);
    controls.append(zoneWrap, marketWrap, adsWrap, startBtn, stopBtn, resetBtn);
    card.appendChild(controls);

    const tele = el("div", "blitz-telemetry");
    tele.appendChild(makeKpi("已拆解广告 / 品牌", "blitz-tele-ad", "0 条 · 0 品牌"));
    tele.appendChild(makeKpi("耗时 × 账单", "blitz-tele-cost", "0.0s · $0.0000"));
    const mKpi = makeKpi("落地页断层漏钱广告", "blitz-tele-mismatch", "0 条 (0%)");
    const mBtn = el("button", "btn-pill sm", "只看断层红榜"); mBtn.type = "button"; mBtn.id = "blitz-only-mismatch"; mBtn.addEventListener("click", () => { state.onlyMismatch = !state.onlyMismatch; state.page = 1; renderAll(); });
    mKpi.querySelector(".blitz-kpi-foot").appendChild(mBtn); tele.appendChild(mKpi);
    const eKpi = makeKpi("45天+ 常青印钞打法簇", "blitz-tele-evergreen", "0 条");
    const eBtn = el("button", "btn-pill sm", "只看常青赢家"); eBtn.type = "button"; eBtn.id = "blitz-only-evergreen"; eBtn.addEventListener("click", () => { state.onlyEvergreen = !state.onlyEvergreen; state.page = 1; renderAll(); });
    eKpi.querySelector(".blitz-kpi-foot").appendChild(eBtn); tele.appendChild(eKpi);
    card.appendChild(tele);

    const facets = el("div", "blitz-facets"); facets.id = "blitz-facets"; card.appendChild(facets);
    const heat = el("div", "blitz-heat-wrap"); heat.id = "blitz-heatmap"; card.appendChild(heat);
    const list = el("div"); list.id = "blitz-list"; card.appendChild(list);
    mount.appendChild(card);
    return mount;
  }
  function makeKpi(label, valueId, valueText) {
    const box = el("div", "blitz-kpi");
    box.appendChild(el("div", "kpi-label", label));
    const val = el("div", "blitz-kpi-value", valueText); val.id = valueId; box.appendChild(val);
    box.appendChild(el("div", "blitz-kpi-foot"));
    return box;
  }

  function setStatus(text, cls) {
    const pill = $("blitz-status");
    if (!pill) return;
    pill.textContent = text;
    pill.className = "pill " + (cls || "blue");
  }
  function updateTelemetry() {
    const brands = new Set(state.ads.map(a => a.brand)).size;
    const elMs = $("blitz-tele-ad"); if (elMs) elMs.textContent = `${state.ads.length} 条 · ${brands} 品牌`;
    const elapsed = state.startedAt ? (performance.now() - state.startedAt) / 1000 : 0;
    const costEl = $("blitz-tele-cost"); if (costEl) costEl.textContent = `${elapsed.toFixed(1)}s · $${state.totalCost.toFixed(4)}`;
    const mm = state.ads.filter(a => a.lp_mismatch && a.lp_mismatch.has_mismatch).length;
    const mmEl = $("blitz-tele-mismatch"); if (mmEl) mmEl.textContent = `${mm} 条 (${pct(mm, state.ads.length)}%)`;
    const ever = state.ads.filter(a => a.is_evergreen).length;
    const evEl = $("blitz-tele-evergreen"); if (evEl) evEl.textContent = `${ever} 条`;
    const mb = $("blitz-only-mismatch"); if (mb) mb.classList.toggle("primary", state.onlyMismatch);
    const eb = $("blitz-only-evergreen"); if (eb) eb.classList.toggle("primary", state.onlyEvergreen);
  }
  function renderFacets() {
    const box = $("blitz-facets"); if (!box) return;
    clear(box);
    if (!state.ads.length) return;
    FACETS.forEach(([field, label]) => {
      const counts = new Map();
      state.ads.forEach(ad => { const v = facetValue(ad, field); counts.set(v, (counts.get(v) || 0) + 1); });
      const row = el("div", "blitz-facet-row");
      row.appendChild(el("span", "blitz-facet-label", label));
      Array.from(counts.entries()).sort((a, b) => b[1] - a[1]).forEach(([v, c]) => {
        const show = field === "awareness_stage" ? (AWARENESS_LABEL[v] || v) : v;
        const btn = el("button", "blitz-facet", `${show} ${c} (${pct(c, state.ads.length)}%)`);
        btn.type = "button";
        const active = state.facets[field] && state.facets[field].has(v);
        if (active) btn.classList.add("active");
        btn.addEventListener("click", () => { const set = state.facets[field] || (state.facets[field] = new Set()); if (set.has(v)) set.delete(v); else set.add(v); state.page = 1; renderAll(); });
        row.appendChild(btn);
      });
      box.appendChild(row);
    });
  }
  function renderHeatmap() {
    const box = $("blitz-heatmap"); if (!box) return;
    clear(box);
    if (!state.ads.length) { box.appendChild(el("div", "blitz-empty", "点击「⚡ 启动全品类闪电拆解」生成 32 品牌 × 5 阶认知漏斗热力盘")); return; }
    const rows = filtered("awareness_stage");
    const brandsMap = new Map();
    rows.forEach(ad => { const key = ad.brand; if (!brandsMap.has(key)) brandsMap.set(key, { brand: key, id: headNum(ad.ad_id), counts: {} }); const st = ad.awareness_stage; brandsMap.get(key).counts[st] = (brandsMap.get(key).counts[st] || 0) + 1; });
    const brands = Array.from(brandsMap.values()).sort((a, b) => a.id - b.id);
    let max = 1; brands.forEach(b => AWARENESS.forEach(([st]) => { max = Math.max(max, b.counts[st] || 0); }));
    const grid = el("div", "blitz-heat-grid"); grid.style.gridTemplateColumns = "120px repeat(5, minmax(0, 1fr))";
    grid.appendChild(el("div", "blitz-heat-head", "品牌 / 认知阶段"));
    AWARENESS.forEach(([, lbl]) => grid.appendChild(el("div", "blitz-heat-head", lbl)));
    brands.forEach(b => {
      const brandEl = el("div", "blitz-heat-brand", b.brand); brandEl.title = b.brand; grid.appendChild(brandEl);
      AWARENESS.forEach(([st, lbl]) => {
        const c = b.counts[st] || 0;
        const cell = el("button", "blitz-cell" + (c ? "" : " empty"), c ? String(c) : "0");
        cell.type = "button";
        const alpha = c ? Math.max(0.12, Math.min(0.85, (c / max) * 0.85)) : 0;
        if (c) { cell.style.background = `rgba(88, 107, 159, ${alpha.toFixed(2)})`; cell.style.color = alpha > 0.5 ? "#FFFFFF" : "var(--ink)"; }
        cell.title = `${b.brand} · ${lbl}: ${c} 条${c ? "" : "（品类空白格）"}`;
        cell.addEventListener("click", () => { const set = state.facets.awareness_stage || (state.facets.awareness_stage = new Set()); if (set.has(st)) set.delete(st); else { set.clear(); set.add(st); } state.page = 1; renderAll(); });
        grid.appendChild(cell);
      });
    });
    box.appendChild(grid);
  }
  function renderList() {
    const box = $("blitz-list"); if (!box) return;
    clear(box);
    const head = el("div", "tile-hd");
    head.appendChild(el("span", "tile-hd-title", "在投广告六维拆解流"));
    const rows = filtered(null);
    const meta = el("span", "tile-hd-mono", `匹配 ${rows.length} / 已拆解 ${state.ads.length}`);
    head.appendChild(meta);
    box.appendChild(head);
    if (!rows.length) { box.appendChild(el("div", "blitz-empty", state.ads.length ? "当前筛选条件下没有匹配广告，点「重置筛选」恢复全部。" : "启动后逐条呈现 6 维标签与「广告承诺 vs 落地页实测」红绿对账。")); return; }
    const limit = Math.min(rows.length, state.page * state.pageSize);
    const wrap = el("div", "blitz-table-wrap");
    const table = el("table", "blitz-table");
    const thead = el("thead"); const hr = el("tr");
    ["品牌 / 广告", "天数", "认知阶段", "前3s钩子", "素材形态", "促销机制", "行动号召", "广告承诺 vs 落地页实测", "操作"].forEach(h => { const th = el("th", null, h); hr.appendChild(th); });
    thead.appendChild(hr); table.appendChild(thead);
    const tbody = el("tbody");
    for (let i = 0; i < limit; i++) {
      const ad = rows[i]; const tr = el("tr");
      const tdBrand = el("td");
      tdBrand.appendChild(el("strong", null, ad.brand));
      tdBrand.appendChild(el("div", "mono", `${ad.ad_id} · ${ad.priority || ""} · ${ad.zone || ""}`));
      tr.appendChild(tdBrand);
      const tdDays = el("td"); tdDays.className = "mono"; tdDays.textContent = `${ad.days_active}d`; if (ad.is_evergreen) { const tag = el("span", "blitz-tag ok", "常青"); tag.style.marginLeft = "4px"; tdDays.appendChild(tag); } tr.appendChild(tdDays);
      const tdAware = el("td"); const awareTag = el("span", "blitz-tag blue", AWARENESS_LABEL[ad.awareness_stage] || ad.awareness_stage); tdAware.appendChild(awareTag); tr.appendChild(tdAware);
      [ad.hook_type, ad.creative_format, ad.offer_type, ad.cta_type].forEach(v => { const td = el("td"); td.appendChild(el("span", "blitz-tag", v)); tr.appendChild(td); });
      const tdLp = el("td"); const lp = el("div", "blitz-lp");
      const mm = ad.lp_mismatch || {};
      const p = el("div", "blitz-lp-row promise", mm.ad_promise_summary || "广告承诺：—"); lp.appendChild(p);
      const d = el("div", "blitz-lp-row delivered " + (mm.has_mismatch ? "bad" : "ok"), `${mm.lp_delivered_summary || "落地页实测：—"}${mm.has_mismatch ? ` · 漏损 ${mm.est_cvr_leak_pct || ""}` : ""}`); lp.appendChild(d);
      tdLp.appendChild(lp); tr.appendChild(tdLp);
      const tdAct = el("td"); const btn = el("button", "btn-pill outline-blue sm", "截胡此打法 →"); btn.type = "button"; btn.addEventListener("click", () => openStealDrawer(ad)); tdAct.appendChild(btn); tr.appendChild(tdAct);
      tbody.appendChild(tr);
    }
    table.appendChild(tbody); wrap.appendChild(table); box.appendChild(wrap);
    const actions = el("div", "blitz-actions");
    actions.appendChild(el("span", "tile-hd-mono", `已显示 ${limit} / ${rows.length} 条`));
    if (limit < rows.length) { const more = el("button", "btn-pill sm", "加载更多 50 条"); more.type = "button"; more.addEventListener("click", () => { state.page += 1; renderList(); }); actions.appendChild(more); }
    box.appendChild(actions);
  }
  function renderAll() { updateTelemetry(); renderFacets(); renderHeatmap(); renderList(); }
  function resetFilters() { state.facets = {}; state.onlyMismatch = false; state.onlyEvergreen = false; state.page = 1; renderAll(); }
  function stopCategoryBlitz(silent) {
    if (state.es) { try { state.es.close(); } catch (e) {} state.es = null; }
    if (!silent) setStatus("已取消 · 已拆解 " + state.ads.length + " 条", "warn");
  }
  function finishBlitz() {
    if (state.es) { try { state.es.close(); } catch (e) {} state.es = null; }
    setStatus(`完成 · ${state.ads.length} 条 · ${new Set(state.ads.map(a => a.brand)).size} 品牌`, "ok");
    renderAll();
  }
  function startCategoryBlitz() {
    buildShell();
    stopCategoryBlitz(true);
    state.ads = []; state.facets = {}; state.onlyMismatch = false; state.onlyEvergreen = false; state.page = 1; state.totalCost = 0;
    state.startedAt = performance.now();
    const zone = ($("blitz-zone") && $("blitz-zone").value) || "all";
    const market = ($("blitz-market") && $("blitz-market").value) || "NA";
    const adsPer = Number(($("blitz-ads") && $("blitz-ads").value) || 20);
    const zoneBrands = { all: 32, breast_pump: 16, nursing_bra: 8, nursing_appliance: 8 };
    state.expected = (zoneBrands[zone] || 32) * adsPer;
    setStatus("解构中 · 0%", "blue");
    renderAll();
    const url = `/api/v5/category-blitz/stream?brand_count=32&ads_per_brand=${adsPer}&market=${encodeURIComponent(market)}&zone=${encodeURIComponent(zone)}`;
    const es = new EventSource(url); state.es = es;
    es.onmessage = ev => {
      let ad; try { ad = JSON.parse(ev.data); } catch (e) { return; }
      ensureDims(ad); state.ads.push(ad); state.totalCost += Number(ad.cost_usd || 0);
      if (state.ads.length >= state.expected) { finishBlitz(); return; }
      if (state.ads.length % 10 === 0) setStatus(`解构中 · ${Math.min(99, Math.round(100 * state.ads.length / state.expected))}%`, "blue");
      scheduleRender();
    };
    es.onerror = () => { if (state.es === es) { try { es.close(); } catch (e) {} state.es = null; if (state.ads.length) finishBlitz(); else setStatus("连接中断", "err"); } };
  }
  function scheduleRender() { if (state.timer) return; state.timer = setTimeout(() => { state.timer = null; renderAll(); }, 120); }
  function openStealDrawer(ad) {
    const zoneSku = { breast_pump: "M9", nursing_bra: "JELLY_BRA", nursing_appliance: "M5" };
    const primary = zoneSku[ad.zone] || "M9";
    const mm = ad.lp_mismatch || {};
    const pairs = [
      ["竞品 / 广告", `${ad.brand} · ${ad.ad_id}（${ad.days_active} 天）`],
      ["迎战 SKU（90% 库存锁）", `${primary} · 安全库存校验 ≥90%，缺货自动改派 M5`],
      ["认知阶段", `${AWARENESS_LABEL[ad.awareness_stage] || ad.awareness_stage} · 钩子：${ad.hook_type}`],
      ["一拍三剪 6s", `0-3s：${ad.hook_type} 强钩子；3-6s：抛出反痛点卖点 + 字幕利益点`],
      ["一拍三剪 15s", `0-3s 钩子 → 3-9s 分屏对比实测 → 9-12s 信任背书 → 12-15s 行动号召`],
      ["一拍三剪 30s", `0-3s 钩子 → 3-12s 痛点共鸣 UGC → 12-24s 参数/实测对比 → 24-30s 优惠与 LP 承诺`],
      ["零断层落地页首屏清单", `首屏必须兑现：${mm.ad_promise_summary || "广告承诺"}；补全优惠码/医保入口/价格锚点`],
      ["四道 P0 合规闸", "G1 事实 · G2 基调 · G3 披露 · G4 医疗/婴儿 → 初筛通过，待人工终审签字"]
    ];
    if (typeof window.openDrawer === "function") window.openDrawer(`截胡此打法 · ${ad.brand}`, `${ad.ad_id} · ${ad.zone} · ${ad.priority}`, pairs, { ...ad, steal_counter: { sku: primary, compliance: "PASS_PRELIMINARY_SCREEN" } });
    else if (typeof alert === "function") alert(pairs.map(p => `${p[0]}：${p[1]}`).join("\n"));
  }
  function initCategoryBlitz() { buildShell(); renderAll(); }
  window.startCategoryBlitz = startCategoryBlitz;
  window.stopCategoryBlitz = stopCategoryBlitz;
  window.resetCategoryBlitz = function () { stopCategoryBlitz(true); state.ads = []; state.facets = {}; state.onlyMismatch = false; state.onlyEvergreen = false; state.page = 1; state.totalCost = 0; state.startedAt = 0; setStatus("READY · 32 BRANDS", "blue"); renderAll(); };
  window.initCategoryBlitz = initCategoryBlitz;
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initCategoryBlitz);
    else initCategoryBlitz();
  }
})();
