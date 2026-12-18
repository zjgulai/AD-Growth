/* v6.0.0-alpha1: Global topbar category switcher + 05 Category Strategy & Official Payer Whitelist (Stitch 08.4) */
(function () {
  "use strict";
  const CAT_STORAGE_KEY = "adg_active_category";
  const FALLBACK_CATEGORIES = [
    { category_id: "pump_core", display_name: "穿戴吸奶器", total_rivals: 16, is_builtin: true },
    { category_id: "intimate_bra", display_name: "哺乳与吸奶内衣", total_rivals: 8, is_builtin: true },
    { category_id: "feeding_gear", display_name: "洗消与温奶周边", total_rivals: 8, is_builtin: true },
    { category_id: "baby_monitor_bm04", display_name: "BM04 婴儿监视器", total_rivals: 9, is_builtin: true },
  ];

  let categoriesCache = [...FALLBACK_CATEGORIES], payersCache = [], editingCategoryId = "baby_monitor_bm04", draftCategory = null, hydratedOnce = false;
  function readSavedCategory() { try { return sessionStorage.getItem(CAT_STORAGE_KEY) || "ALL"; } catch (_) { return "ALL"; } }
  window.activeCategoryId = readSavedCategory();
  function esc(v) { return String(v ?? "").replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])); }
  function canWrite() { return typeof currentUserRole !== "string" || currentUserRole !== "guest"; }

  function renderTopbarSwitcher() {
    const slotSeg = document.getElementById("workspace-slot-seg"); if (!slotSeg) return;
    let wrap = document.getElementById("category-switcher-wrap");
    if (!wrap) { wrap = document.createElement("div"); wrap.id = "category-switcher-wrap"; wrap.className = "cat-switcher-wrap"; slotSeg.insertAdjacentElement("afterend", wrap); }
    let sel = document.getElementById("global-category-select");
    if (!sel) {
      sel = document.createElement("select"); sel.id = "global-category-select"; sel.className = "cat-switcher-select"; sel.setAttribute("aria-label", "全局品类切换");
      sel.addEventListener("change", () => {
        if (sel.value === "__manage__") {
          sel.value = window.activeCategoryId || "ALL";
          if (typeof switchView === "function") switchView("config");
          if (typeof switchSub05 === "function") switchSub05("catstrategy", document.getElementById("sub05-tab-catstrategy"));
          return;
        }
        setActiveCategory(sel.value);
      });
      wrap.appendChild(sel);
    }
    const validIds = new Set(["ALL", ...categoriesCache.map(c => c.category_id)]);
    if (!validIds.has(window.activeCategoryId)) window.activeCategoryId = "ALL";
    sel.innerHTML = [`<option value="ALL">品类：全品类总览 (32)</option>`, ...categoriesCache.map(c => `<option value="${esc(c.category_id)}">品类：${esc(c.display_name)} (${Number(c.total_rivals || 0)})</option>`), `<option value="__manage__">管理品类与白名单...</option>`].join("");
    sel.value = window.activeCategoryId;
  }

  function setActiveCategory(categoryId, silent = false) {
    const next = categoryId && categoryId !== "ALL" ? String(categoryId) : "ALL";
    const prev = window.activeCategoryId;
    window.activeCategoryId = next;
    try { sessionStorage.setItem(CAT_STORAGE_KEY, next); } catch (_) { /* ignore */ }
    renderTopbarSwitcher();
    const found = categoriesCache.find(c => c.category_id === next);
    const label = next === "ALL" ? "全品类总览 (32)" : (found ? found.display_name : next);
    if (prev !== next) {
      document.dispatchEvent(new CustomEvent("adg:category-changed", { detail: { category_id: next, display_name: label } }));
      if (next !== "ALL") editingCategoryId = next;
      if (!silent && typeof showToast === "function") showToast(`已切换至品类：${label}`);
    }
  }

  async function hydrateCategories(force = false) {
    if (hydratedOnce && !force) return;
    try {
      const [catRes, payerRes] = await Promise.all([
        fetch("/api/v6/categories").then(r => r.ok ? r.json() : null),
        fetch("/api/v6/official-payers").then(r => r.ok ? r.json() : null),
      ]);
      if (catRes && Array.isArray(catRes.categories) && catRes.categories.length) {
        categoriesCache = catRes.categories;
        hydratedOnce = true;
      }
      if (payerRes && Array.isArray(payerRes.payers)) payersCache = payerRes.payers;
      renderTopbarSwitcher();
    } catch (_) { /* keep fallback list */ }
  }

  function cloneCategoryForDraft(cid) {
    const target = categoriesCache.find(c => c.category_id === cid) || categoriesCache[0]; if (!target) return null;
    editingCategoryId = target.category_id;
    return JSON.parse(JSON.stringify({ category_id: target.category_id, display_name: target.display_name, own_flagship_skus: target.own_flagship_skus || [], direct_rivals: target.direct_rivals || [], reference_rivals: target.reference_rivals || [], strategy_redlines: Object.assign({ core_advantages: [], avoid_weakness_locks: [], cross_sku_routing_rules: [], p0_veto_terms: [], keyword_entry_notes: "" }, target.strategy_redlines || {}), is_builtin: Boolean(target.is_builtin) }));
  }

  function renderRivalRows(list, campKey, writable) {
    if (!list.length) return `<tr><td colspan="6" style="color:var(--ink-muted);text-align:center;">暂无竞品条目</td></tr>`;
    return list.map((r, idx) => `<tr>
      <td><strong>${esc(r.brand_name)}</strong><div class="mono" style="font-size:12px;color:var(--ink-muted);">${esc(r.primary_domain)}</div></td>
      <td><span class="pill">${esc(r.site_type || "shopify")}</span></td>
      <td>${esc(r.flagship_models || "—")}<div class="mono" style="font-size:12px;color:var(--ink-muted);">${esc(r.price_band || "—")}</div></td>
      <td class="mono" style="font-size:12px;">${esc(r.search_anchor || "—")}</td>
      <td>${(r.negative_terms && r.negative_terms.length) ? r.negative_terms.map(t => `<span class="pill warn" style="margin:1px 2px;">-${esc(t)}</span>`).join("") : "—"}</td>
      <td>${writable ? `<button type="button" class="btn-pill sm" onclick="removeCategoryRival('${campKey}',${idx})">移除</button>` : "只读"}</td>
    </tr>`).join("");
  }

  function renderChipEditor(items, fieldKey, pillCls, writable, placeholder) {
    const chips = (items || []).map((item, idx) =>
      `<span class="pill ${pillCls}">${esc(item)}${writable ? ` <button type="button" style="border:0;background:transparent;color:inherit;cursor:pointer;font-size:12px;padding:0 2px;" aria-label="删除条目" onclick="removeRedlineItem('${fieldKey}',${idx})">×</button>` : ""}</span>`
    ).join("") || `<span style="font-size:12px;color:var(--ink-muted);">—</span>`;
    const adder = writable ? `<div class="cat-inline-row"><input type="text" id="add-${fieldKey}-inp" placeholder="${esc(placeholder)}" style="flex:1;min-width:200px;" /><button type="button" class="btn-pill sm" onclick="addRedlineItem('${fieldKey}')">添加</button></div>` : "";
    return `<div class="cat-chip-list">${chips}</div>${adder}`;
  }

  function paintStudio() {
    const mount = document.getElementById("sub05-panel-catstrategy");
    if (!mount) return;
    if (!draftCategory || draftCategory.category_id !== editingCategoryId) draftCategory = cloneCategoryForDraft(editingCategoryId);
    const writable = canWrite();
    const d = draftCategory || { category_id: "baby_monitor_bm04", display_name: "BM04 婴儿监视器", own_flagship_skus: [], direct_rivals: [], reference_rivals: [], strategy_redlines: {} };
    const rl = d.strategy_redlines || {};
    const routes = rl.cross_sku_routing_rules || [];

    mount.innerHTML = `<div class="cat-studio-grid">
      <aside class="cat-dir-card">
        <div class="tile-hd" style="margin-bottom:10px;padding-bottom:8px;">
          <h2 class="tile-hd-title">品类战略目录</h2>
          <span class="pill blue">${categoriesCache.length} 项</span>
        </div>
        <div class="cat-dir-list">
          ${categoriesCache.map(c => `<button type="button" class="cat-dir-item ${c.category_id === d.category_id ? "active" : ""}" onclick="selectStudioCategory('${esc(c.category_id)}')">
            <span>${esc(c.display_name)}</span>
            <span class="pill">${Number(c.total_rivals || ((c.direct_rivals?.length || 0) + (c.reference_rivals?.length || 0)))}</span>
          </button>`).join("")}
        </div>
        ${writable ? `<div class="cat-form-stack">
          <div class="kpi-label">新建拓展品类项目</div>
          <input type="text" id="new-cat-id" placeholder="英文标识 (如 baby_carrier)" />
          <input type="text" id="new-cat-name" placeholder="中文品类名 (如 婴儿背带)" />
          <input type="text" id="new-cat-sku" placeholder="主力 SKU 编码 (如 BC01)" />
          <button type="button" class="btn-pill outline-blue sm" onclick="createNewCategoryUI()">+ 新建品类</button>
        </div>` : `<div style="font-size:12px;color:var(--ink-muted);padding-top:10px;border-top:1px solid var(--hairline);">当前访客角色为只读预览</div>`}
      </aside>

      <div style="display:flex;flex-direction:column;gap:16px;min-width:0;">
        <div class="tile-card" style="margin-bottom:0;">
          <div class="tile-hd">
            <div>
              <h2 class="tile-hd-title">${esc(d.display_name)} · 双阵营竞品与自有产品红线锁</h2>
              <div class="tile-hd-mono" style="margin-top:2px;">标识：${esc(d.category_id)} · 自有主力：${(d.own_flagship_skus || []).map(s => `${esc(s.sku_code)} (${esc(s.price_band || "—")})`).join(" / ") || "—"}</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" class="btn-pill sm" onclick="setActiveCategory('${esc(d.category_id)}')">设为顶栏当前品类</button>
              ${writable ? `<button type="button" class="btn-pill primary sm" id="save-cat-profile-btn" onclick="saveCurrentCategoryProfileUI()">保存品类档案</button>` : ""}
            </div>
          </div>

          <div style="margin-bottom:14px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <h3 style="font-size:13.5px;font-weight:600;">一、直接抢量主力阵营 (${d.direct_rivals.length} 席)</h3>
              <span class="pill err">正面竞价与替代拦截</span>
            </div>
            <div class="table-scroll"><table><thead><tr><th>品牌 / 主域名</th><th>站点结构</th><th>主力型号 / 价带</th><th>搜索锚点</th><th>跨品类否定词</th><th>操作</th></tr></thead><tbody>${renderRivalRows(d.direct_rivals, "direct_rivals", writable)}</tbody></table></div>
          </div>

          <div style="margin-bottom:14px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <h3 style="font-size:13.5px;font-weight:600;">二、心智与功能对照阵营 (${d.reference_rivals.length} 席)</h3>
              <span class="pill blue">高溢价 / 差异功能参照</span>
            </div>
            <div class="table-scroll"><table><thead><tr><th>品牌 / 主域名</th><th>站点结构</th><th>主力型号 / 价带</th><th>搜索锚点</th><th>跨品类否定词</th><th>操作</th></tr></thead><tbody>${renderRivalRows(d.reference_rivals, "reference_rivals", writable)}</tbody></table></div>
          </div>

          ${writable ? `<div class="cat-inline-row" style="padding:10px 0;border-top:1px solid var(--hairline);">
            <select id="add-rival-camp"><option value="direct_rivals">加入直接抢量阵营</option><option value="reference_rivals">加入心智对照阵营</option></select>
            <input type="text" id="add-rival-brand" placeholder="竞品品牌名" style="width:120px;" />
            <input type="text" id="add-rival-domain" placeholder="主域名 (如 nanit.com)" style="width:150px;" />
            <select id="add-rival-type"><option value="shopify">shopify</option><option value="sitemap">sitemap</option></select>
            <input type="text" id="add-rival-models" placeholder="主力型号" style="width:140px;" />
            <input type="text" id="add-rival-price" placeholder="价带 ($99-$199)" style="width:120px;" />
            <input type="text" id="add-rival-neg" placeholder="否定词 (逗号分隔)" style="flex:1;min-width:140px;" />
            <button type="button" class="btn-pill outline-blue sm" onclick="addCategoryRivalUI()">+ 添加竞品</button>
          </div>` : ""}

          <div class="cat-redline-group">
            <div class="kpi-label">自有核心卖点锚点</div>
            ${renderChipEditor(rl.core_advantages, "core_advantages", "ok", writable, "新增自有核心卖点...")}
          </div>
          <div class="cat-redline-group">
            <div class="kpi-label">参数避短锁（投放与素材严禁正面硬拼项）</div>
            ${renderChipEditor(rl.avoid_weakness_locks, "avoid_weakness_locks", "warn", writable, "新增参数避短红线...")}
          </div>
          <div class="cat-redline-group">
            <div class="kpi-label">跨款导流锁（非本款能力定向分流至兄弟 SKU）</div>
            <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
              ${routes.map((rt, idx) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 10px;border:1px solid var(--hairline);border-radius:8px;">
                <div style="font-size:12.5px;">触发词 <strong>${esc((rt.trigger_terms || []).join(" / "))}</strong> → 导流 <span class="pill blue">${esc(rt.target_sku)}</span> · ${esc(rt.rule_note)}</div>
                ${writable ? `<button type="button" class="btn-pill sm" onclick="removeRoutingRuleUI(${idx})">移除</button>` : ""}
              </div>`).join("") || `<span style="font-size:12px;color:var(--ink-muted);">—</span>`}
            </div>
            ${writable ? `<div class="cat-inline-row"><input type="text" id="add-route-terms" placeholder="触发词 (逗号分隔，如 breathing,血氧)" style="flex:1;min-width:180px;" /><input type="text" id="add-route-sku" placeholder="目标 SKU (如 BM08)" style="width:130px;" /><input type="text" id="add-route-note" placeholder="导流说明" style="flex:1;min-width:160px;" /><button type="button" class="btn-pill sm" onclick="addRoutingRuleUI()">添加导流锁</button></div>` : ""}
          </div>
          <div class="cat-redline-group">
            <div class="kpi-label">品类专属 P0 合规否决词（命中即一票否决阻断）</div>
            ${renderChipEditor(rl.p0_veto_terms, "p0_veto_terms", "err", writable, "新增品类 P0 禁词 (如 prevent SIDS)...")}
          </div>
        </div>

        <div class="tile-card" style="margin-bottom:0;">
          <div class="tile-hd">
            <div>
              <h2 class="tile-hd-title">Momcozy 全球官方搜索广告认证付费主体白名单</h2>
              <div class="tile-hd-mono" style="margin-top:2px;">供品牌词防护零点击排己，非白名单实名付费主体（如 TIAN, YU）一律标记劫持嫌疑</div>
            </div>
            <span class="pill ok">${payersCache.length} 个认证主体</span>
          </div>
          <div class="cat-inline-row" style="margin-top:0;margin-bottom:12px;">
            <input type="text" id="verify-payer-inp" placeholder="输入广告中心实名付费方核验 (如 TIAN, YU 或 Momcozy Official)" style="flex:1;min-width:240px;" />
            <input type="text" id="verify-payer-dom" value="momcozy.com" placeholder="投放域名" style="width:150px;" />
            <button type="button" class="btn-pill outline-blue sm" onclick="verifyOfficialPayerUI()">核验付费方身份</button>
            <span id="verify-payer-out" style="font-size:12.5px;font-weight:600;"></span>
          </div>
          <div class="table-scroll"><table><thead><tr><th>认证付费主体名称</th><th>广告平台</th><th>授权类型</th><th>允许投放域名</th><th>备注</th><th>操作</th></tr></thead><tbody>
            ${payersCache.map(p => `<tr>
              <td><strong>${esc(p.payer_name)}</strong><div class="mono" style="font-size:12px;color:var(--ink-muted);">${esc(p.payer_id)}</div></td>
              <td><span class="pill">${esc(p.platform)}</span></td>
              <td><span class="pill blue">${esc(p.authorization_type === "OFFICIAL_SELF" ? "官方自投主体" : (p.authorization_type === "AUTHORIZED_AGENCY" ? "授权代投代理" : "授权零售商"))}</span></td>
              <td class="mono" style="font-size:12px;">${esc((p.allowed_domains || []).join(", "))}</td>
              <td style="font-size:12px;color:var(--ink-secondary);">${esc(p.notes || "—")}</td>
              <td>${writable ? `<button type="button" class="btn-pill sm" onclick="removeOfficialPayerUI('${esc(p.payer_id)}')">移除</button>` : "只读"}</td>
            </tr>`).join("")}
          </tbody></table></div>
          ${writable ? `<div class="cat-inline-row" style="padding-top:12px;border-top:1px solid var(--hairline);">
            <input type="text" id="new-payer-name" placeholder="实名认证公司/主体全称" style="flex:1;min-width:190px;" />
            <select id="new-payer-platform"><option value="ALL">全部平台</option><option value="GOOGLE_ADS">Google Ads</option><option value="BING_ADS">Bing Ads</option></select>
            <select id="new-payer-auth"><option value="OFFICIAL_SELF">官方自投主体</option><option value="AUTHORIZED_AGENCY">授权代投代理</option><option value="AUTHORIZED_RETAIL">授权零售商</option></select>
            <input type="text" id="new-payer-domains" value="momcozy.com, uk.momcozy.com, de.momcozy.com" placeholder="允许域名 (逗号分隔)" style="flex:1;min-width:180px;" />
            <button type="button" class="btn-pill primary sm" onclick="addOfficialPayerUI()">+ 添加白名单主体</button>
          </div>` : ""}
        </div>
      </div>
    </div>`;
  }

  window.refreshCategoryStrategyConsole = async function () {
    await hydrateCategories(true);
    draftCategory = cloneCategoryForDraft(editingCategoryId);
    paintStudio();
  };
  window.selectStudioCategory = function (cid) { editingCategoryId = cid; draftCategory = cloneCategoryForDraft(cid); paintStudio(); };
  window.removeCategoryRival = function (camp, idx) { if (!draftCategory) return; draftCategory[camp].splice(idx, 1); paintStudio(); };
  window.addCategoryRivalUI = function () {
    if (!draftCategory) return;
    const camp = document.getElementById("add-rival-camp").value;
    const brand = (document.getElementById("add-rival-brand").value || "").trim();
    const domain = (document.getElementById("add-rival-domain").value || "").trim().toLowerCase();
    if (!brand || !domain) { if (typeof showToast === "function") showToast("请填写竞品品牌名与主域名"); return; }
    const negs = (document.getElementById("add-rival-neg").value || "").split(",").map(s => s.trim()).filter(Boolean);
    draftCategory[camp].push({
      brand_name: brand, primary_domain: domain, site_type: document.getElementById("add-rival-type").value,
      flagship_models: (document.getElementById("add-rival-models").value || "").trim() || brand,
      price_band: (document.getElementById("add-rival-price").value || "").trim() || "$59-$199",
      search_anchor: `${brand.toLowerCase()} ${draftCategory.display_name}`, negative_terms: negs, eu_domains: [],
    });
    paintStudio();
  };
  window.removeRedlineItem = function (field, idx) { draftCategory.strategy_redlines[field].splice(idx, 1); paintStudio(); };
  window.addRedlineItem = function (field) {
    const val = (document.getElementById(`add-${field}-inp`)?.value || "").trim();
    if (!val) return;
    (draftCategory.strategy_redlines[field] ||= []).push(val);
    paintStudio();
  };
  window.removeRoutingRuleUI = function (idx) { draftCategory.strategy_redlines.cross_sku_routing_rules.splice(idx, 1); paintStudio(); };
  window.addRoutingRuleUI = function () {
    const terms = (document.getElementById("add-route-terms")?.value || "").split(",").map(s => s.trim()).filter(Boolean);
    const sku = (document.getElementById("add-route-sku")?.value || "").trim().toUpperCase();
    const note = (document.getElementById("add-route-note")?.value || "").trim();
    if (!terms.length || !sku) { if (typeof showToast === "function") showToast("请填写触发词与导流目标 SKU"); return; }
    (draftCategory.strategy_redlines.cross_sku_routing_rules ||= []).push({ trigger_terms: terms, target_sku: sku, rule_note: note || `定向导流至 ${sku}` });
    paintStudio();
  };
  window.saveCurrentCategoryProfileUI = async function () {
    if (!draftCategory) return;
    const resp = await fetch(`/api/v6/categories/${encodeURIComponent(draftCategory.category_id)}`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(draftCategory),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { if (typeof showToast === "function") showToast(`保存失败：${data.detail || resp.status}`); return; }
    await window.refreshCategoryStrategyConsole();
    if (typeof showToast === "function") showToast(`已保存「${draftCategory.display_name}」战略档案`);
  };
  window.createNewCategoryUI = async function () {
    const cid = (document.getElementById("new-cat-id")?.value || "").trim().toLowerCase();
    const name = (document.getElementById("new-cat-name")?.value || "").trim();
    const sku = (document.getElementById("new-cat-sku")?.value || "").trim().toUpperCase() || "NEW_SKU";
    if (!cid || !name) { if (typeof showToast === "function") showToast("请填写品类英文标识与中文名称"); return; }
    const resp = await fetch("/api/v6/categories", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category_id: cid, display_name: name, own_flagship_skus: [{ sku_code: sku, model_name: name, price_band: "$59-$199", stock_anchor_sku: sku }], direct_rivals: [], reference_rivals: [] }),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { if (typeof showToast === "function") showToast(`新建失败：${data.detail || resp.status}`); return; }
    editingCategoryId = cid;
    await window.refreshCategoryStrategyConsole();
    if (typeof showToast === "function") showToast(`已新建品类：${name}`);
  };
  window.addOfficialPayerUI = async function () {
    const payer_name = (document.getElementById("new-payer-name")?.value || "").trim();
    if (!payer_name) { if (typeof showToast === "function") showToast("请填写认证付费主体名称"); return; }
    const allowed_domains = (document.getElementById("new-payer-domains")?.value || "momcozy.com").split(",").map(s => s.trim()).filter(Boolean);
    const resp = await fetch("/api/v6/official-payers", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ payer_name, platform: document.getElementById("new-payer-platform").value, authorization_type: document.getElementById("new-payer-auth").value, allowed_domains }),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) { if (typeof showToast === "function") showToast(`添加失败：${data.detail || resp.status}`); return; }
    await window.refreshCategoryStrategyConsole();
    if (typeof showToast === "function") showToast(`已加入官方白名单：${payer_name}`);
  };
  window.removeOfficialPayerUI = async function (payerId) {
    const resp = await fetch(`/api/v6/official-payers/${encodeURIComponent(payerId)}`, { method: "DELETE" });
    if (!resp.ok) { if (typeof showToast === "function") showToast("移除白名单失败"); return; }
    await window.refreshCategoryStrategyConsole();
    if (typeof showToast === "function") showToast("已移除付费主体白名单条目");
  };
  window.verifyOfficialPayerUI = async function () {
    const name = (document.getElementById("verify-payer-inp")?.value || "").trim();
    const dom = (document.getElementById("verify-payer-dom")?.value || "momcozy.com").trim();
    const out = document.getElementById("verify-payer-out");
    if (!name || !out) return;
    const resp = await fetch(`/api/v6/official-payers?check_payer=${encodeURIComponent(name)}&domain=${encodeURIComponent(dom)}`);
    const data = await resp.json().catch(() => ({}));
    const ok = Boolean(data.verification?.is_verified_official);
    out.innerHTML = ok ? `<span class="pill ok">官方/授权白名单认证通过</span>` : `<span class="pill err">非官方主体 · 疑似品牌词劫持</span>`;
  };
  window.setActiveCategory = setActiveCategory;

  function bootCategoryStrategy() { renderTopbarSwitcher(); hydrateCategories(false); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootCategoryStrategy); else bootCategoryStrategy();
})();
