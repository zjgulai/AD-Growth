// Category Blitz renders only server-labelled synthetic corpus data.
(function () {
  "use strict";
  const AWARENESS = [["UNAWARE", "潜伏破冰"], ["PROBLEM_AWARE", "痛点唤醒"], ["SOLUTION_AWARE", "方案择优"], ["PRODUCT_AWARE", "产品核验"], ["MOST_AWARE", "临门促单"]];
  const LABELS = Object.fromEntries(AWARENESS);
  Object.assign(LABELS, { breast_pump: "吸奶器", nursing_bra: "哺乳内衣", nursing_appliance: "洗消温奶", US: "美国", UK: "英国", DE: "德国", FR: "法国", P0: "核心竞品", P1: "重点竞品", P2: "观察竞品", synthetic_corpus: "合成语料", turbo_corpus: "语料演练" });
  Object.assign(LABELS, { NA: "北美", EU: "欧洲", blocked: "已阻断", manual_review: "等待人工审核", NOT_RUN: "未执行合规审计", duration_sec: "时长（秒）" });
  const FACETS = [["awareness_stage", "认知阶段"], ["hook_type", "前 3 秒钩子"], ["creative_format", "素材形态"], ["offer_type", "促销机制"], ["cta_type", "行动号召"], ["mismatch_type", "示例落地页断层"]];
  const state = { es: null, ads: [], brands: [], facets: {}, brand: "", onlyMismatch: false, onlyEvergreen: false, page: 1, generation: 0, renderTimer: null, clock: null, counter: null, startedAt: 0, elapsed: 0, receipt: null, speed: null, workspace: "" };
  const $ = id => document.getElementById(id);
  const slot = () => typeof workspaceSlot === "string" ? workspaceSlot : "na_main";
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = String(text);
    return node;
  }
  function label(value) {
    if (value == null || value === "") return "未提供";
    if (typeof value === "boolean") return value ? "是" : "否";
    if (Array.isArray(value)) return value.map(label).join("\n");
    if (typeof value === "object") return Object.entries(value).map(([key, item]) => `${label(key)}：${label(item)}`).join("\n");
    return LABELS[value] || (typeof humanizeCode === "function" ? humanizeCode(value) : String(value));
  }
  function button(text, fn, id, cls = "btn-pill sm") {
    const node = el("button", cls, text); node.type = "button";
    if (id) node.id = id;
    node.addEventListener("click", fn); return node;
  }
  function select(id, title, options) {
    const wrap = el("label", "", title), node = el("select"); node.id = id;
    options.forEach(([value, text]) => { const opt = el("option", "", text); opt.value = value; node.append(opt); });
    wrap.append(node); return wrap;
  }
  function setStatus(text, kind = "blue") {
    $("blitz-status").textContent = text; $("blitz-status").className = `pill ${kind}`;
  }
  function buildShell() {
    const mount = $("category-blitz-mount");
    if (!mount || mount.dataset.blitzReady) return false;
    mount.dataset.blitzReady = "1";
    const card = el("div", "tile-card"), heading = el("div", "tile-hd");
    const status = el("span", "pill blue", "待启动"); status.id = "blitz-status"; status.setAttribute("role", "status");
    heading.append(el("h2", "tile-hd-title", "32 品牌 · 六维样本拆解"), status);
    const banner = el("p", "blitz-disclosure", "合成语料演练 · 非实时在投数据 · $0"); banner.id = "blitz-disclosure";
    const controls = el("div", "blitz-controls");
    controls.append(select("blitz-zone", "品类", [["all", "全部品牌"], ["breast_pump", "吸奶器"], ["nursing_bra", "哺乳内衣"], ["nursing_appliance", "洗消温奶"]]),
      select("blitz-market", "站点", [["US", "美国"], ["UK", "英国"], ["DE", "德国"], ["FR", "法国"]]),
      button("启动语料演练", startCategoryBlitz, "blitz-start", "btn-pill primary"),
      button("取消", cancel, "blitz-cancel"), button("重置筛选", resetFilters, "blitz-reset-filters"));
    const live = el("div", "blitz-actions");
    live.append(el("span", "tile-hd-mono", "实时采集请使用已有工具；此沙盘不提供实时模式。"),
      button("打开 Entry-C 雷达", () => activateSub03("radar")), button("打开竞对联盟工具", () => activateSub04("competitorAff")));
    const tele = el("div", "blitz-telemetry");
    [["已接收样本 / 品牌", "ad"], ["耗时 / 账单 / 服务端速度", "cost"], ["示例承诺断层", "mismatch"], ["样本中 45 天以上广告", "evergreen"]].forEach(([text, id]) => {
      const box = el("div", "blitz-kpi"), value = el("div", "blitz-kpi-value", "—"); value.id = `blitz-tele-${id}`;
      box.append(el("div", "kpi-label", text), value);
      if (["mismatch", "evergreen"].includes(id)) box.append(button(id === "mismatch" ? "只看断层" : "只看常青", () => {
        const key = id === "mismatch" ? "onlyMismatch" : "onlyEvergreen"; state[key] = !state[key]; state.page = 1; renderAll();
      }, `blitz-only-${id}`));
      tele.append(box);
    });
    card.append(heading, banner, controls, live, tele);
    [["facets", "blitz-facets"], ["heatmap", "blitz-heat-wrap"], ["list", ""]].forEach(([id, cls]) => {
      const node = el("div", cls); node.id = `blitz-${id}`; card.append(node);
    });
    mount.replaceChildren(card); return true;
  }
  async function loadRegistry() {
    const response = await fetch("/api/v5/category-blitz/registry");
    if (!response.ok) throw new Error(`品牌目录请求失败（HTTP ${response.status}）`);
    const data = await response.json();
    if (data.data_source_mode !== "synthetic_corpus" || !data.supported_modes?.includes("turbo_corpus") || !Array.isArray(data.brands) || !data.brands.length) throw new Error("品牌目录格式异常，请刷新重试");
    state.brands = data.brands;
  }
  function facetValue(ad, field) { return field === "mismatch_type" ? ad.lp_mismatch?.mismatch_type : ad[field]; }
  function matches(ad, skipField, skipBrand = false) {
    if (!skipBrand && state.brand && ad.brand !== state.brand) return false;
    if (state.onlyMismatch && ad.lp_mismatch?.has_mismatch !== true) return false;
    if (state.onlyEvergreen && ad.is_evergreen !== true) return false;
    return Object.entries(state.facets).every(([key, values]) => key === skipField || !values.size || values.has(facetValue(ad, key)));
  }
  function telemetry() {
    const count = state.ads.length, brands = new Set(state.ads.map(ad => ad.brand)).size;
    $("blitz-tele-ad").textContent = `${count} 条 · ${brands} 品牌`;
    const seconds = state.es ? (performance.now() - state.startedAt) / 1000 : state.elapsed;
    const bill = state.receipt ? `$${state.receipt.total_cost_usd.toFixed(4)}` : "账单待回执";
    const speed = state.speed === null ? "速度待回执" : `${state.speed.toFixed(1)} 条/秒`;
    $("blitz-tele-cost").textContent = `${seconds.toFixed(1)} 秒 · ${bill} · ${speed}`;
    $("blitz-tele-cost").title = state.receipt ? `数据 API $${state.receipt.data_api_cost_usd} · 模型 $${state.receipt.llm_cost_usd}` : "仅在收到完成回执后展示实际账单";
    $("blitz-tele-mismatch").textContent = `${state.ads.filter(ad => ad.lp_mismatch?.has_mismatch === true).length} 条`;
    $("blitz-tele-evergreen").textContent = `${state.ads.filter(ad => ad.is_evergreen === true).length} 条`;
    ["Mismatch", "Evergreen"].forEach(key => { const node = $(`blitz-only-${key.toLowerCase()}`); node.classList.toggle("primary", state[`only${key}`]); node.setAttribute("aria-pressed", String(state[`only${key}`])); });
    $("blitz-cancel").disabled = !state.es;
  }
  function renderFacets() {
    const box = $("blitz-facets"); box.replaceChildren();
    if (state.brand) box.append(button(`品牌：${state.brand} · 清除`, () => { state.brand = ""; state.page = 1; renderAll(); }));
    FACETS.forEach(([field, name]) => {
      const row = el("div", "blitz-facet-row"), counts = new Map(), selected = state.facets[field] || new Set();
      state.ads.forEach(ad => counts.set(facetValue(ad, field), 0));
      state.ads.filter(ad => matches(ad, field)).forEach(ad => { const value = facetValue(ad, field); counts.set(value, counts.get(value) + 1); });
      row.append(el("span", "blitz-facet-label", name));
      counts.forEach((count, value) => {
        const node = button(`${label(value)} ${count}`, () => {
          if (selected.has(value)) selected.delete(value); else selected.add(value);
          state.facets[field] = selected; state.page = 1; renderAll();
        }, "", `blitz-facet${selected.has(value) ? " active" : ""}`);
        node.dataset.field = field; node.dataset.value = value ?? ""; node.setAttribute("aria-pressed", String(selected.has(value))); row.append(node);
      });
      if (!counts.size) row.append(el("span", "tile-hd-mono", "等待样本"));
      box.append(row);
    });
  }
  function renderHeatmap() {
    const box = $("blitz-heatmap"); box.replaceChildren();
    box.append(el("p", "tile-hd-mono", "品牌 × 认知阶段 · 颜色由浅到深表示样本数增加；0 仅代表当前样本 0 条。点击同时筛选品牌与阶段。"));
    if (!state.brands.length) { box.append(el("p", "blitz-empty", "等待品牌目录")); return; }
    const rows = state.ads.filter(ad => matches(ad, "awareness_stage", true));
    const counts = new Map(); rows.forEach(ad => { const key = `${ad.brand}|${ad.awareness_stage}`; counts.set(key, (counts.get(key) || 0) + 1); });
    const max = Math.max(1, ...counts.values()), table = el("table", "blitz-heat-table"), header = el("tr");
    ["品牌 / 阶段", ...AWARENESS.map(([, name]) => name)].forEach(text => { const th = el("th", "", text); th.scope = "col"; header.append(th); });
    const thead = el("thead"), tbody = el("tbody"); thead.append(header);
    state.brands.forEach(brand => {
      const row = el("tr"), name = el("th", "blitz-heat-brand", brand.name); name.scope = "row"; row.append(name);
      AWARENESS.forEach(([stage, title]) => {
        const count = counts.get(`${brand.name}|${stage}`) || 0, active = state.brand === brand.name && state.facets.awareness_stage?.has(stage);
        const cell = button(String(count), () => { state.brand = brand.name; state.facets.awareness_stage = new Set([stage]); state.page = 1; renderAll(); }, "", "blitz-cell");
        cell.dataset.level = count ? String(Math.ceil(count / max * 4)) : "0";
        cell.title = `${brand.name} · ${title}：${count ? `${count} 条样本` : "当前样本0条"}`;
        cell.setAttribute("aria-label", cell.title); cell.setAttribute("aria-pressed", String(Boolean(active)));
        const td = el("td"); td.append(cell); row.append(td);
      });
      tbody.append(row);
    });
    table.append(thead, tbody); box.append(table);
  }
  function renderList() {
    const box = $("blitz-list"), rows = state.ads.filter(ad => matches(ad)); box.replaceChildren();
    const pages = Math.max(1, Math.ceil(rows.length / 50)); state.page = Math.min(state.page, pages);
    const heading = el("div", "tile-hd"); heading.append(el("h3", "tile-hd-title", "合成样本六维拆解"), el("span", "tile-hd-mono", `匹配 ${rows.length} / 已接收 ${state.ads.length} 条`)); box.append(heading);
    if (!rows.length) { box.append(el("p", "blitz-empty", state.ads.length ? "当前条件没有匹配样本。重置筛选后重试。" : "点击启动语料演练后显示样本；本页不会自动采集。")); return; }
    const wrap = el("div", "blitz-table-wrap"), table = el("table", "blitz-table"), header = el("tr"), tbody = el("tbody");
    ["品牌 / 样本", "样本天数", "认知阶段", "前 3 秒钩子", "素材形态", "促销机制", "行动号召", "广告承诺 / 示例落地页", "操作"].forEach(text => { const th = el("th", "", text); th.scope = "col"; header.append(th); });
    const thead = el("thead"); thead.append(header); table.append(thead);
    rows.slice((state.page - 1) * 50, state.page * 50).forEach(ad => {
      const row = el("tr"), brand = el("td"); row.dataset.adId = ad.ad_id;
      brand.append(el("strong", "", ad.brand), el("div", "mono", ad.ad_id), el("div", "", `${label(ad.zone)} · ${label(ad.market)} · ${label(ad.priority)}`)); row.append(brand);
      row.append(el("td", "num", typeof ad.days_active === "number" ? `${ad.days_active} 天${ad.is_evergreen === true ? " · 常青样本" : ""}` : "未提供"));
      FACETS.slice(0, 5).forEach(([field]) => row.append(el("td", "", label(ad[field]))));
      const lp = el("td"), mm = ad.lp_mismatch;
      lp.append(el("div", "blitz-lp-row promise", mm?.ad_promise_summary || "广告承诺未提供"), el("div", `blitz-lp-row delivered ${mm?.has_mismatch ? "bad" : ""}`, mm?.lp_delivered_summary || "示例落地页未提供"));
      const action = el("td"); action.append(button("请求反击草案", () => openStealDrawer(ad))); row.append(lp, action); tbody.append(row);
    });
    table.append(tbody); wrap.append(table); box.append(wrap);
    const actions = el("div", "blitz-actions"), prev = button("上一页", () => { state.page--; renderList(); }), next = button("下一页", () => { state.page++; renderList(); });
    prev.disabled = state.page === 1; next.disabled = state.page === pages;
    actions.append(prev, el("span", "tile-hd-mono", `第 ${state.page} / ${pages} 页 · 每页至多 50 条`), next); box.append(actions);
  }
  function renderAll() { telemetry(); renderFacets(); renderHeatmap(); renderList(); }
  function resetFilters() { state.facets = {}; state.brand = ""; state.onlyMismatch = false; state.onlyEvergreen = false; state.page = 1; renderAll(); }
  function stop() {
    state.generation++;
    if (state.es) { state.elapsed = (performance.now() - state.startedAt) / 1000; state.es.close(); state.es = null; }
    clearTimeout(state.renderTimer); clearInterval(state.clock); state.renderTimer = null; state.clock = null;
    state.counter?.abort(); state.counter = null;
  }
  function cancel() { stop(); setStatus(`已取消 · 保留 ${state.ads.length} 条样本`, "warn"); renderAll(); }
  function reset() {
    stop(); state.ads = []; state.elapsed = 0; state.receipt = null; state.speed = null; state.workspace = slot();
    setStatus("待启动"); resetFilters();
  }
  function fail(message) { stop(); setStatus(`未完成：${label(message)} · 请重试`, "err"); renderAll(); }
  function scheduleRender(generation) {
    if (state.renderTimer) return;
    state.renderTimer = setTimeout(() => { state.renderTimer = null; if (generation === state.generation) renderAll(); }, 120);
  }
  async function startCategoryBlitz() {
    reset(); const generation = state.generation, workspace = state.workspace;
    setStatus("准备语料目录…");
    try {
      if (!state.brands.length) await loadRegistry();
      if (generation !== state.generation || workspace !== slot()) return;
      const params = new URLSearchParams({ mode: "turbo_corpus", max_ads: "640", brand_count: "32", ads_per_brand: "20", zone: $("blitz-zone").value, locale: $("blitz-market").value, workspace });
      const es = new EventSource(`/api/v5/category-blitz/stream?${params}`); state.es = es; state.startedAt = performance.now();
      state.clock = setInterval(telemetry, 250); setStatus("接收语料中 · 0 条"); renderAll();
      es.onmessage = event => {
        if (generation !== state.generation || state.es !== es || workspace !== slot()) return;
        try {
          const frame = JSON.parse(event.data);
          if (frame.type === "error") throw new Error(frame.message || frame.detail || frame.error || "服务端终止了演练");
          if (frame.type === "init") {
            if (frame.data_source_mode !== "synthetic_corpus") throw new Error("数据来源标签不匹配");
          } else if (frame.type === "batch") {
            if (!Array.isArray(frame.batch_items)) throw new Error("样本批次格式异常");
            const ids = new Set(state.ads.map(ad => ad.ad_id));
            frame.batch_items.forEach(ad => {
              if (!ad || typeof ad.ad_id !== "string" || typeof ad.brand !== "string" || ad.data_source_mode !== "synthetic_corpus" || ids.has(ad.ad_id)) throw new Error("样本来源或编号异常");
              ids.add(ad.ad_id);
            });
            state.ads.push(...frame.batch_items); setStatus(`接收语料中 · ${state.ads.length} 条`); scheduleRender(generation);
          } else if (frame.type === "complete") {
            const receipt = frame.cost_receipt;
            if (![frame.elapsed_sec, frame.ads_per_sec, receipt?.data_api_cost_usd, receipt?.llm_cost_usd, receipt?.total_cost_usd].every(value => typeof value === "number" && Number.isFinite(value) && value >= 0) || frame.processed_ads !== state.ads.length || frame.covered_brands !== new Set(state.ads.map(ad => ad.brand)).size) throw new Error("完成回执与接收样本不一致");
            stop(); state.elapsed = frame.elapsed_sec; state.speed = frame.ads_per_sec; state.receipt = receipt;
            setStatus(`演练完成 · ${frame.processed_ads} 条 · ${frame.covered_brands} 品牌`, "ok"); renderAll();
          } else throw new Error("收到未知事件类型");
        } catch (error) { fail(error instanceof SyntaxError ? "服务端数据解析失败" : error.message); }
      };
      es.onerror = () => { if (generation === state.generation && state.es === es) fail("连接中断，未收到完成回执"); };
    } catch (error) { if (generation === state.generation) fail(error.message); }
  }
  async function openStealDrawer(ad) {
    state.counter?.abort(); const controller = new AbortController(); state.counter = controller;
    const generation = state.generation, workspace = state.workspace, trigger = document.activeElement;
    openDrawer(`反击草案 · ${ad.brand}`, "正在请求服务端校验", [], null, false, { allowCopy: false, showRaw: false });
    try {
      const response = await fetch("/api/v5/category-blitz/steal-counter", { method: "POST", signal: controller.signal, headers: { "Content-Type": "application/json", "X-ADG-Workspace": workspace }, body: JSON.stringify({ brand: ad.brand, market: ad.market, awareness_stage: ad.awareness_stage }) });
      const result = await response.json();
      if (controller.signal.aborted || generation !== state.generation || workspace !== slot()) return;
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : result.message || `服务端拒绝请求（HTTP ${response.status}）`);
      if (!result.status || !Array.isArray(result.cuts) || !Array.isArray(result.lp_checklist)) throw new Error("反击回执格式异常");
      const inventory = result.inventory_rate_pct == null ? "未提供" : `${result.inventory_rate_pct}%`;
      const pairs = [["服务端状态", label(result.status)], ["处理说明", result.business_label ?? "未提供"], ["请求 / 选中 SKU", `${result.requested_sku ?? "未提供"} / ${result.selected_sku ?? "未选中"}`],
        ["产品线", result.display_product_line ?? "未提供"], ["库存率 / 证据", `${inventory} · ${result.inventory_verified === true ? "运行时配置已核对" : "未经库存核验"}`],
        ["库存来源说明", result.inventory_note ?? "未提供库存数据来源，不能视为实仓证明"],
        ["改派", result.rerouted === true ? "已改派" : result.rerouted === false ? "未改派" : "未提供"], ["合规回执", label(result.compliance_verdict?.verdict ?? result.compliance_verdict)],
        ["执行边界", "草案必须人工复核；禁止自动写入或发布"], ["示例落地页检查清单", result.lp_checklist.join("\n") || "未提供"]];
      result.cuts.forEach((cut, i) => {
        const text = typeof cut === "string" ? cut : [cut.example_label, `时长：${label(cut.duration_sec)} 秒`, `钩子（原文）：${label(cut.hook_en)}`,
          `口播（原文）：${label(cut.voiceover_en)}`, `行动号召（原文）：${label(cut.cta_en)}`, `该剪辑合规：${label(cut.compliance_audit?.verdict)}`,
          ...(cut.timeline || []).map(scene => `镜头（原文）：${label(scene.visual)}`)].filter(Boolean).join("\n");
        pairs.push([`剪辑草案 ${i + 1}`, text]);
      });
      openDrawer(`反击草案 · ${ad.brand}`, label(result.status), pairs, result, false, { allowCopy: false, showRaw: false, returnFocus: trigger });
    } catch (error) {
      if (!controller.signal.aborted && error.name !== "AbortError" && generation === state.generation) openDrawer("反击草案未生成", "服务端请求失败", [["错误", error instanceof SyntaxError ? "服务端回执解析失败，请重试" : label(error.message)]], null, false, { allowCopy: false, showRaw: false, returnFocus: trigger });
    } finally { if (state.counter === controller) state.counter = null; }
  }
  async function init() {
    if (!buildShell()) return;
    state.workspace = slot(); renderAll(); const generation = state.generation;
    document.addEventListener("workspace-slot-change", () => { reset(); closeDrawer(); });
    document.addEventListener("drawer-close", () => state.counter?.abort());
    try { await loadRegistry(); if (generation === state.generation) renderHeatmap(); }
    catch (error) { if (generation === state.generation) setStatus(`品牌目录未加载：${error.message}`, "err"); }
  }
  window.startCategoryBlitz = startCategoryBlitz;
  window.stopCategoryBlitz = cancel;
  window.resetCategoryBlitz = reset;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
