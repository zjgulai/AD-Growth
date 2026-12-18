// Synthetic demos and explicitly requested live evidence keep separate provenance.
(function () {
  "use strict";
  const AWARENESS = [["UNAWARE", "潜伏破冰"], ["PROBLEM_AWARE", "痛点唤醒"], ["SOLUTION_AWARE", "方案择优"], ["PRODUCT_AWARE", "产品核验"], ["MOST_AWARE", "临门促单"]];
  const LABELS = Object.fromEntries(AWARENESS);
  Object.assign(LABELS, { breast_pump: "吸奶器", nursing_bra: "哺乳内衣", nursing_appliance: "洗消温奶", baby_monitor: "婴儿监视器", custom_category: "拓展品类", US: "美国", UK: "英国", DE: "德国", FR: "法国", P0: "核心竞品", P1: "重点竞品", P2: "观察竞品", synthetic_corpus: "内置全量演练语料", turbo_corpus: "内置全量演练语料" });
  Object.assign(LABELS, { NA: "北美", EU: "欧洲", blocked: "已阻断", manual_review: "等待人工审核", NOT_RUN: "未执行合规审计", duration_sec: "时长（秒）" });
  Object.assign(LABELS, { UNKNOWN: "未核实", unknown: "未核实", live_tri_key: "三键实时采集", live_provider: "实时来源证据", brand_page: "品牌网页", editorial_page: "第三方网页", paid_search_ad: "付费搜索广告", creative_center_ad: "创意中心广告", review_video: "公开评测视频", verified_active: "已核验在投", gemini_json: "Gemini 证据分类", rules_no_key: "Gemini 未启用 · 分类未知", rules_provider_error: "Gemini 失败 · 分类未知", mixed: "分类部分降级", complete: "完成", partial: "部分完成", empty: "无结果", missing_key: "缺少密钥", budget_blocked: "预算阻断", failed: "失败", not_fetched: "未抓取", ok: "成功", collection: "采集中", LLM_KEY_MISSING: "缺少模型密钥", INVALID_MODEL_RESPONSE: "模型回执不合规", aligned: "证据一致", offer_missing: "促销断层", claim_missing: "主张断层" });
  Object.assign(LABELS, { cache_hit: "缓存命中", BUDGET_BLOCKED: "预算阻断", LLM_PROVIDER_ERROR: "模型供应商失败", INVALID_GEMINI_MODEL: "Gemini 模型配置无效", TOKEN_USAGE_UNCONFIRMED: "Token 用量未核实", COLLECTION_STOPPED_TO_PRESERVE_MODEL_BUDGET: "已停止扩采以保留模型预算", LLM_KEY_UNAVAILABLE: "模型密钥不可用", INVALID_PROXY_CONFIG: "模型代理配置无效", INVALID_MODEL_PRICING: "模型价格配置无效" });
  Object.assign(LABELS, { paid_wallet_disabled_or_zero_lock: "付费钱包关闭或零成本锁开启", per_run_cap_usd: "超过单次预算上限", daily_workspace_cap_usd: "当日预算已耗尽", max_cost_usd: "本次预算不足" });
  const FACETS = [["awareness_stage", "认知阶段"], ["hook_type", "前 3 秒钩子"], ["creative_format", "素材形态"], ["offer_type", "促销机制"], ["cta_type", "行动号召"], ["mismatch_type", "落地页断层"]];
  const state = { es: null, ads: [], brands: [], facets: {}, brand: "", onlyMismatch: false, onlyEvergreen: false, page: 1, generation: 0, renderTimer: null, clock: null, counter: null, startedAt: 0, elapsed: 0, receipt: null, speed: null, workspace: "", supportedModes: [], readiness: null, readinessError: "", providers: new Map(), classification: null, warnings: [], cached: false };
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
  const isLive = () => $("blitz-mode")?.value === "live_tri_key";
  function input(id, title, value, max, step) {
    const wrap = el("label", "", title), node = el("input"); Object.assign(node, { id, type: "number", value, min: step, max, step }); wrap.append(node); return wrap;
  }
  function modeUI() {
    const live = isLive(); $("blitz-start").textContent = live ? "启动三键实时采集" : "启动语料演练";
    const value = $("blitz-tele-mismatch"); if (value) value.previousElementSibling.textContent = live ? "有证据的主张差异" : "示例承诺断层";
    const days = $("blitz-tele-evergreen"); if (days) days.previousElementSibling.textContent = live ? "已核实45天以上在投" : "样本中45天以上广告";
    ["blitz-budget", "blitz-brand-count"].forEach(id => { $(id).disabled = !live; });
    $("blitz-disclosure").textContent = live ? "实时来源证据 · 广告/网页/公开视频分开统计；非全量在投证明" : "合成语料演练 · 非实时在投数据 · $0";
  }
  function renderEvidence() {
    const box = $("blitz-provider-status"), ready = state.readiness; box.replaceChildren();
    box.append(el("li", "", ready ? `配置（非调用成功证明）：${Object.entries(ready.providers).map(([name, configured]) => `${name} ${configured ? "已配置" : "缺少密钥"}`).join(" · ")}` : state.readinessError || "配置状态待回执"));
    box.append(el("li", "", ready ? `${ready.gemini_configured ? `Gemini 已配置 · ${ready.model}` : "Gemini 未启用 · 来源可采集，六维分类未知"}；仅按钮触发` : "Gemini 状态未核实"));
    state.providers.forEach(item => box.append(el("li", "", `${item.provider} · ${item.brand || ""}：${label(item.status)}${item.error ? ` · ${label(item.error)}` : ""}`)));
    if (state.classification) box.append(el("li", "", `分类回执：${label(state.classification.engine_mode)} · ${label(state.classification.model)}`));
    if (isLive()) box.append(el("li", "", `广告 ${state.ads.filter(ad => ["paid_search_ad", "creative_center_ad"].includes(ad.source_type)).length} · 网页 ${state.ads.filter(ad => ["brand_page", "editorial_page"].includes(ad.source_type)).length} · 公开视频 ${state.ads.filter(ad => ad.source_type === "review_video").length} · 认知阶段未核实 ${state.ads.filter(ad => !AWARENESS.some(([key]) => key === ad.awareness_stage)).length}${state.cached ? " · 缓存命中（非本次联网）" : ""}`));
    state.warnings.forEach(warning => box.append(el("li", "", `注意：${label(warning)}`)));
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
    heading.append(el("h2", "tile-hd-title", "品类证据 · 六维样本拆解"), status);
    const banner = el("p", "blitz-disclosure", "合成语料演练 · 非实时在投数据 · $0"); banner.id = "blitz-disclosure";
    const controls = el("div", "blitz-controls");
    controls.append(select("blitz-mode", "模式", [["turbo_corpus", "语料演练"], ["live_tri_key", "三键实时采集"]]), input("blitz-budget", "实时预算上限（USD）", "0.05", "5", "0.001"), input("blitz-brand-count", "实时品牌数", "1", "32", "1"),
      select("blitz-zone", "品类", [["all", "全部品牌"], ["breast_pump", "吸奶器"], ["nursing_bra", "哺乳内衣"], ["nursing_appliance", "洗消温奶"]]),
      select("blitz-market", "站点", [["US", "美国"], ["UK", "英国"], ["DE", "德国"], ["FR", "法国"]]),
      button("启动语料演练", startCategoryBlitz, "blitz-start", "btn-pill primary"),
      button("取消", cancel, "blitz-cancel"), button("重置筛选", resetFilters, "blitz-reset-filters"));
    const live = el("div", "blitz-actions");
    live.append(el("span", "tile-hd-mono", "实时采集仅手动启动；失败不自动重试，取消后已发出调用仍可能计费。"),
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
    const evidence = el("ul", "tile-hd-mono"); evidence.id = "blitz-provider-status";
    card.append(heading, banner, controls, live, evidence, tele);
    [["facets", "blitz-facets"], ["heatmap", "blitz-heat-wrap"], ["list", ""]].forEach(([id, cls]) => {
      const node = el("div", cls); node.id = `blitz-${id}`; card.append(node);
    });
    mount.replaceChildren(card); $("blitz-mode").addEventListener("change", () => { reset(); modeUI(); }); modeUI(); return true;
  }
  async function loadRegistry(generation = state.generation) {
    const cat = typeof window !== "undefined" && window.activeCategoryId && window.activeCategoryId !== "ALL" ? window.activeCategoryId : "";
    const response = await fetch(cat ? `/api/v5/category-blitz/registry?category_id=${encodeURIComponent(cat)}` : "/api/v5/category-blitz/registry");
    if (!response.ok) throw new Error(`品牌目录请求失败（HTTP ${response.status}）`);
    const data = await response.json();
    if (data.data_source_mode !== "synthetic_corpus" || !Array.isArray(data.supported_modes) || !data.supported_modes.includes("turbo_corpus") || !Array.isArray(data.brands) || !data.brands.length) throw new Error("品牌目录格式异常，请刷新重试");
    if (generation === state.generation) { state.brands = data.brands; state.supportedModes = data.supported_modes; }
  }
  async function loadReadiness() {
    const generation = state.generation, workspace = slot();
    try {
      const response = await fetch("/api/v5/category-blitz/readiness", { credentials: "same-origin", headers: { "X-ADG-Workspace": workspace } });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (data.button_triggered_only !== true || typeof data.gemini_configured !== "boolean" || !["exa", "monid", "tikhub"].every(key => typeof data.providers?.[key] === "boolean")) throw new Error("配置回执格式异常");
      if (generation === state.generation && workspace === slot()) state.readiness = data;
    } catch (error) { if (generation === state.generation && workspace === slot()) state.readinessError = `配置未核实：${error.message}`; }
    if (generation === state.generation && workspace === slot()) renderEvidence();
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
    const bill = state.receipt ? `${state.receipt.has_estimates ? "含估算 " : ""}$${state.receipt.total_cost_usd.toFixed(4)}${state.receipt.has_estimates ? ` · 待核对 $${state.receipt.unconfirmed_cost_usd.toFixed(4)}` : ""}` : "账单待回执";
    const speed = state.speed === null ? "速度待回执" : `${state.speed.toFixed(1)} 条/秒`;
    $("blitz-tele-cost").textContent = `${seconds.toFixed(1)} 秒 · ${bill} · ${speed}`;
    $("blitz-tele-cost").title = state.receipt ? `最近回执：数据 API $${state.receipt.data_api_cost_usd} · 模型 $${state.receipt.llm_cost_usd}\n${(state.receipt.breakdown || []).map(row => `${row.label} $${row.cost_usd} · ${row.cost_basis}`).join("\n")}` : "尚未收到费用回执，不代表零成本";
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
    const heading = el("div", "tile-hd"); heading.append(el("h3", "tile-hd-title", isLive() ? "实时来源六维证据" : "合成样本六维拆解"), el("span", "tile-hd-mono", `匹配 ${rows.length} / 已接收 ${state.ads.length} 条`)); box.append(heading);
    if (!rows.length) { box.append(el("p", "blitz-empty", state.ads.length ? "当前条件没有匹配样本。重置筛选后重试。" : "点击启动后显示样本；本页不会自动采集。")); return; }
    const wrap = el("div", "blitz-table-wrap"), table = el("table", "blitz-table"), header = el("tr"), tbody = el("tbody");
      const mode = isLive(); ["品牌 / 来源", mode ? "在投天数（未核实不填）" : "样本天数", "认知阶段", "前 3 秒钩子", "素材形态", "促销机制", "行动号召", mode ? "文案主张 / 抓取证据" : "广告承诺 / 示例落地页", "操作"].forEach(text => { const th = el("th", "", text); th.scope = "col"; header.append(th); });
    const thead = el("thead"); thead.append(header); table.append(thead);
    rows.slice((state.page - 1) * 50, state.page * 50).forEach(ad => {
      const row = el("tr"), brand = el("td"); row.dataset.adId = ad.ad_id;
      brand.append(el("strong", "", ad.brand), el("div", "mono", ad.ad_id), el("div", "", `${label(ad.zone)} · ${label(ad.market)} · ${label(ad.priority)}`)); row.append(brand);
      if (isLive()) {
        brand.append(el("div", "", `查询目标：${ad.brand}（不代表广告主已核实） · ${label(ad.source_type)} · 在投状态：${label(ad.active_status)} · ${label(ad.classifier_mode)}${ad.classification_error ? ` · ${label(ad.classification_error)}` : ""}`), el("div", "", ad.headline || ""), el("div", "", ad.body || ""));
        let url; try { url = new URL(ad.source_url); } catch { url = null; }
        if (url && ["https:", "http:"].includes(url.protocol)) { const link = el("a", "", "查看原始来源"); link.href = url.href; link.target = "_blank"; link.rel = "noopener noreferrer"; brand.append(link); }
      }
      row.append(el("td", "num", typeof ad.days_active === "number" ? `${ad.days_active} 天${ad.is_evergreen === true ? " · 常青样本" : ""}` : "未核实"));
      FACETS.slice(0, 5).forEach(([field]) => row.append(el("td", "", label(ad[field]))));
      const lp = el("td"), mm = ad.lp_mismatch;
      lp.append(el("div", "blitz-lp-row promise", label(mm?.ad_promise_summary)), el("div", `blitz-lp-row delivered ${mm?.has_mismatch === true ? "bad" : ""}`, mm?.has_mismatch == null || mm?.mismatch_type === "unknown" ? "未核实" : label(mm?.lp_delivered_summary)));
      if (isLive()) { lp.append(el("div", "", `落地页抓取：${label(ad.lp_fetch_status)}`)); [ad.lp_text, mm?.ad_evidence_quote, mm?.lp_evidence_quote].filter(Boolean).forEach(text => lp.append(el("blockquote", "", text))); }
      const action = el("td"), counter = button("请求反击草案", () => openStealDrawer(ad)); counter.disabled = !AWARENESS.some(([key]) => key === ad.awareness_stage);
      if (counter.disabled) { counter.title = "认知阶段未核实，不能作为反击生成输入"; action.append(el("small", "", counter.title)); }
      action.append(counter); row.append(lp, action); tbody.append(row);
    });
    table.append(tbody); wrap.append(table); box.append(wrap);
    const actions = el("div", "blitz-actions"), prev = button("上一页", () => { state.page--; renderList(); }), next = button("下一页", () => { state.page++; renderList(); });
    prev.disabled = state.page === 1; next.disabled = state.page === pages;
    actions.append(prev, el("span", "tile-hd-mono", `第 ${state.page} / ${pages} 页 · 每页至多 50 条`), next); box.append(actions);
  }
  function renderAll() { telemetry(); renderEvidence(); renderFacets(); renderHeatmap(); renderList(); }
  function resetFilters() { state.facets = {}; state.brand = ""; state.onlyMismatch = false; state.onlyEvergreen = false; state.page = 1; renderAll(); }
  function stop() {
    state.generation++;
    if (state.es) { state.elapsed = (performance.now() - state.startedAt) / 1000; state.es.close(); state.es = null; }
    clearTimeout(state.renderTimer); clearInterval(state.clock); state.renderTimer = null; state.clock = null;
    state.counter?.abort(); state.counter = null;
  }
  function cancel() { stop(); setStatus(`已取消 · 保留 ${state.ads.length} 条样本${isLive() ? " · 已发出调用仍可能计费，以最近回执为准" : ""}`, "warn"); renderAll(); }
  function reset() {
    stop(); state.ads = []; state.elapsed = 0; state.receipt = null; state.speed = null; state.workspace = slot();
    state.providers.clear(); state.classification = null; state.warnings = []; state.cached = false;
    setStatus("待启动"); resetFilters();
  }
  function fail(message) { stop(); setStatus(`未完成：${label(message)}${isLive() ? " · 未自动重试，费用以最近回执为准" : " · 请重试"}`, "err"); renderAll(); }
  function scheduleRender(generation) {
    if (state.renderTimer) return;
    state.renderTimer = setTimeout(() => { state.renderTimer = null; if (generation === state.generation) renderAll(); }, 120);
  }
  function liveStream(body, workspace) {
    const controller = new AbortController(); let reader, closing;
    const cleanupError = error => { if (error.name !== "AbortError") console.warn("实时流清理失败", error.name); };
    const stream = { closed: false, close() { this.closed = true; controller.abort(); if (reader) closing = reader.cancel().catch(cleanupError); } };
    (async () => {
      try {
        const response = await fetch("/api/v5/category-blitz/live", { method: "POST", credentials: "same-origin", signal: controller.signal, headers: { "Content-Type": "application/json", "X-ADG-Workspace": workspace }, body: JSON.stringify(body) });
        if (stream.closed) { await response.body?.cancel(); return; }
        if (!response.ok) { const result = await response.json(); throw new Error(typeof result.detail === "string" ? result.detail : `实时请求被拒绝（HTTP ${response.status}）`); }
        if (!response.body || !response.headers.get("content-type")?.includes("text/event-stream")) throw new Error("实时流响应格式异常");
        reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
        while (!stream.closed) {
          const { value, done } = await reader.read(); if (stream.closed) break;
          if (done) throw new Error("连接结束，未收到完成回执");
          buffer += decoder.decode(value, { stream: true }); let boundary;
          while (!stream.closed && (boundary = /\r?\n\r?\n/.exec(buffer))) {
            const event = buffer.slice(0, boundary.index); buffer = buffer.slice(boundary.index + boundary[0].length);
            const data = event.split(/\r?\n/).filter(line => line.startsWith("data:")).map(line => line.slice(5).replace(/^ /, "")).join("\n");
            if (data) stream.onmessage?.({ data });
          }
        }
      } catch (error) { if (!stream.closed) stream.onerror?.(error); }
      finally { if (reader) { await (closing || reader.cancel().catch(cleanupError)); reader.releaseLock(); } }
    })();
    return stream;
  }
  function applyReceipt(frame) {
    if (Array.isArray(frame.provider_statuses)) frame.provider_statuses.forEach(item => state.providers.set(`${item.provider}|${item.brand || ""}`, item));
    if (frame.classification) state.classification = frame.classification;
    if (Array.isArray(frame.warnings)) state.warnings = frame.warnings;
    const receipt = frame.cost_receipt; if (!receipt) return;
    const money = value => typeof value === "number" && Number.isFinite(value) && value >= 0;
    if (![receipt.data_api_cost_usd, receipt.llm_cost_usd, receipt.total_cost_usd].every(money)) throw new Error("费用回执格式异常");
    if (isLive() && (typeof receipt.has_estimates !== "boolean" || !money(receipt.unconfirmed_cost_usd) || !Array.isArray(receipt.breakdown)
      || receipt.breakdown.some(row => !row || !["reported", "estimated"].includes(row.cost_basis) || !money(row.cost_usd))
      || (!receipt.has_estimates && (receipt.unconfirmed_cost_usd > 0 || receipt.breakdown.some(row => row.cost_basis === "estimated"))))) throw new Error("费用估算回执格式异常");
    state.receipt = receipt;
  }
  async function startCategoryBlitz() {
    if (state.es) return;
    reset(); const generation = state.generation, workspace = state.workspace, live = isLive(), source = live ? "live_provider" : "synthetic_corpus";
    setStatus("准备品牌目录…"); loadReadiness();
    try {
      if (!state.brands.length) await loadRegistry(generation);
      if (generation !== state.generation || workspace !== slot()) return;
      if (!state.supportedModes.includes($("blitz-mode").value)) throw new Error("服务端不支持所选模式");
      if (live && (typeof currentUserRole !== "string" || !["operator", "admin"].includes(currentUserRole))) throw new Error("实时采集仅 operator/admin 可执行；请确认登录角色");
      const budget = Number($("blitz-budget").value), brands = Number($("blitz-brand-count").value);
      if (live && (!(budget > 0 && budget <= 5) || !Number.isInteger(brands) || brands < 1 || brands > 32)) throw new Error("实时预算须大于 0 且不超过 5 USD，品牌数须为 1–32 的整数");
      const params = new URLSearchParams({ mode: "turbo_corpus", max_ads: "640", brand_count: "32", ads_per_brand: "20", zone: $("blitz-zone").value, locale: $("blitz-market").value, workspace });
      if (typeof window !== "undefined" && window.activeCategoryId && window.activeCategoryId !== "ALL") params.set("category_id", window.activeCategoryId);
      const es = live ? liveStream({ mode: "live_tri_key", brand_count: brands, max_ads: 60, max_cost_usd: budget, zone: $("blitz-zone").value, locale: $("blitz-market").value, classifier: "auto" }, workspace) : new EventSource(`/api/v5/category-blitz/stream?${params}`);
      state.es = es; state.startedAt = performance.now(); let initialized = false;
      state.clock = setInterval(telemetry, 250); setStatus("接收样本中 · 0 条"); renderAll();
      es.onmessage = event => {
        if (generation !== state.generation || state.es !== es || workspace !== slot()) return;
        try {
          const frame = JSON.parse(event.data); applyReceipt(frame);
          if (frame.type === "error") throw new Error(frame.message || frame.detail || frame.error || "服务端终止了采集");
          if (frame.type === "init") {
            if (frame.data_source_mode !== source) throw new Error("数据来源标签不匹配");
            initialized = true; state.cached = frame.cached === true;
          } else if (!initialized) throw new Error("缺少来源初始化回执");
          else if (frame.type === "progress" && live) {
            setStatus(`${label(frame.phase)} · ${frame.collected_items ?? 0} 条`); renderAll();
          } else if (frame.type === "batch") {
            if (!Array.isArray(frame.batch_items)) throw new Error("样本批次格式异常");
            const ids = new Set(state.ads.map(ad => ad.ad_id));
            frame.batch_items.forEach(ad => {
              if (!ad || typeof ad.ad_id !== "string" || !ad.ad_id.trim() || typeof ad.brand !== "string" || ad.data_source_mode !== source || ids.has(ad.ad_id)) throw new Error("样本来源或编号异常");
              ids.add(ad.ad_id);
            });
            state.ads.push(...frame.batch_items); setStatus(`接收样本中 · ${state.ads.length} 条`); scheduleRender(generation);
          } else if (frame.type === "complete") {
            if (![frame.elapsed_sec, frame.ads_per_sec].every(value => typeof value === "number" && Number.isFinite(value) && value >= 0) || !frame.cost_receipt || frame.processed_ads !== state.ads.length || frame.covered_brands !== new Set(state.ads.map(ad => ad.brand)).size || (live && !["partial", "complete"].includes(frame.status))) throw new Error("完成回执与接收样本不一致");
            stop(); state.elapsed = frame.elapsed_sec; state.speed = frame.ads_per_sec; state.cached = frame.cached === true;
            const partial = live && frame.status === "partial";
            setStatus(`${live ? (partial ? "实时采集部分完成" : "实时采集完成") : "演练完成"} · ${frame.processed_ads} 条 · ${frame.covered_brands} 品牌`, partial ? "warn" : "ok"); renderAll();
          } else if (frame.type !== "init") throw new Error("收到未知事件类型");
        } catch (error) { fail(error instanceof SyntaxError ? "服务端数据解析失败" : error.message); }
      };
      es.onerror = error => { if (generation === state.generation && state.es === es) fail(error?.message || "连接中断，未收到完成回执"); };
    } catch (error) { if (generation === state.generation) fail(error.message); }
  }
  async function openStealDrawer(ad) {
    if (!AWARENESS.some(([key]) => key === ad.awareness_stage)) return;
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
    document.addEventListener("workspace-slot-change", () => { state.readiness = null; state.readinessError = ""; reset(); closeDrawer(); loadReadiness(); });
    document.addEventListener("adg:category-changed", async () => { state.brands = []; reset(); try { await loadRegistry(); renderHeatmap(); } catch (_) { /* ignore */ } });
    document.addEventListener("drawer-close", () => state.counter?.abort());
    loadReadiness();
    try { await loadRegistry(); if (generation === state.generation) renderHeatmap(); }
    catch (error) { if (generation === state.generation) setStatus(`品牌目录未加载：${error.message}`, "err"); }
  }
  window.startCategoryBlitz = startCategoryBlitz;
  window.stopCategoryBlitz = cancel;
  window.resetCategoryBlitz = reset;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
