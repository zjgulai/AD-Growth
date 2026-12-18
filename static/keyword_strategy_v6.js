/* AD-Growth v6.0.0-rc1 Stitch 08.3: Category Search Keyword Pool Dislocation & 12-Group Strategy Delivery Cabin */
(function () {
  "use strict";
  const state = { data: null };
  const esc = v => (typeof escapeHtml === "function" ? escapeHtml(v) : String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const activeSlot = () => (typeof workspaceSlot !== "undefined" && workspaceSlot ? workspaceSlot : "na_main");
  const activeCategory = () => {
    const raw = typeof window.activeCategoryId === "string" && window.activeCategoryId ? window.activeCategoryId : "baby_monitor_bm04";
    return raw === "ALL" ? "baby_monitor_bm04" : raw;
  };
  const isWriter = () => (typeof currentUserRole === "string" ? currentUserRole : "admin") !== "guest";
  const isPoolVisible = () => {
    const view = document.getElementById("view-category"), sub = document.getElementById("sub-03-pool");
    return Boolean(view && view.classList.contains("active") && sub && sub.style.display !== "none");
  };

  function installSub03PoolBridge() {
    window.switchSub03 = function (tab, btn) {
      ["matrix", "velocity", "pool", "content", "compliance", "radar", "voc"].forEach(name => {
        const el = document.getElementById(`sub-03-${name}`);
        if (el) el.style.display = name === tab ? "" : "none";
      });
      document.querySelectorAll("#sub-03-seg .seg-item").forEach(b => b.classList.remove("active"));
      const targetBtn = btn || document.querySelector(`#sub-03-seg .seg-item[data-sub03="${tab}"]`);
      if (targetBtn) targetBtn.classList.add("active");
      if (tab === "velocity" && typeof window.refreshVelocityLaunchV6 === "function") window.refreshVelocityLaunchV6();
      if (tab === "pool") window.refreshKeywordStrategyV6();
      if (tab === "compliance" && typeof refreshComplianceLogs === "function") refreshComplianceLogs();
      if (tab === "radar" && typeof refreshRadarSummary === "function") refreshRadarSummary();
      if (tab === "voc" && typeof refreshVocSummary === "function") refreshVocSummary();
    };
  }

  function renderShell() {
    const mount = document.getElementById("keyword-strategy-v6-mount");
    if (!mount || mount.dataset.rendered) return;
    mount.dataset.rendered = "1";
    mount.innerHTML = `
      <div class="vl6-wrap">
        <div class="vl6-header-bar">
          <div class="vl6-title-group">
            <h2 class="vl6-page-title">搜索词池格局与策略交付</h2>
            <span class="vl6-meta-note mono" id="ks6-word-meta">当前词表：Google 规划师 1,887 词 · 自有搜索词 1,359 词</span>
          </div>
          <div class="vl6-controls">
            <label class="vl6-btn vl6-btn-strong vl6-writer-only" id="ks6-upload-lbl" title="支持直接上传 Google Keyword Planner (UTF-16LE Tab / UTF-8 CSV) 及自有搜索词报告">
              导入词表 CSV
              <input type="file" accept=".csv,.tsv,.txt" multiple style="display:none" onchange="uploadKeywordPoolCsvUI(event)" />
            </label>
            <button type="button" class="vl6-btn vl6-btn-primary" id="ks6-export-12g-btn" onclick="download12GroupsWordlistCsv()">导出 12 组投放词单 CSV</button>
          </div>
        </div>

        <section class="ks6-grid-3">
          <article class="vl6-panel ks6-between">
            <div class="vl6-panel-hd">
              <h3 class="vl6-sec-title">12 个月搜索季节曲线</h3>
              <div class="ks6-tag-pair">
                <span class="vl6-tag vl6-tag-info mono" id="ks6-peak-ratio">峰谷比 1.68x</span>
                <span class="vl6-tag vl6-tag-neutral mono" id="ks6-brand-share">品牌词 58.4%</span>
              </div>
            </div>
            <div class="vl6-chart-box" id="ks6-season-box"></div>
            <div class="vl6-meta-note mono" id="ks6-own-migration">momcozy camera (+81%) 强于纯型号词 bm04</div>
          </article>

          <article class="vl6-panel vl6-table-panel">
            <div class="vl6-table-hd">
              <h3 class="vl6-sec-title">Google 月搜词池 vs Meta 在投量错位表</h3>
            </div>
            <div class="table-scroll">
              <table class="vl6-table ks6-compact-table">
                <thead>
                  <tr><th>品牌/池</th><th>月搜词池</th><th>Meta 在投</th><th style="text-align:right;">格局判定</th></tr>
                </thead>
                <tbody id="ks6-dislocation-tbody"></tbody>
              </table>
            </div>
          </article>

          <article class="vl6-panel ks6-between">
            <div>
              <div class="vl6-panel-hd">
                <h3 class="vl6-sec-title">竞品承接漏斗分布与自家素材缺口</h3>
                <span class="vl6-tag vl6-tag-neutral mono" id="ks6-dedup-tag">LP 去重省 80.8%</span>
              </div>
              <div class="vl6-bars" id="ks6-funnel-bars"></div>
            </div>
            <div class="ks6-gap-foot">
              <div class="ks6-gap-alert" id="ks6-gap-note">自有在投素材漏讲卖点：20人共享、智能安全区检测</div>
              <div class="vl6-meta-note mono" id="ks6-routing-note">DTC 独立站承接 68% · Amazon 站内承接 32%</div>
            </div>
          </article>
        </section>

        <section class="vl6-panel vl6-table-panel">
          <div class="vl6-table-hd">
            <div class="vl6-title-group">
              <h3 class="vl6-sec-title">分价位段应对策略与词单预览</h3>
              <span class="vl6-tag vl6-tag-ok" id="ks6-compliance-banner">已拦截防猝死与医疗词 · 呼吸需求自动导流 BM08</span>
            </div>
            <div class="vl6-controls">
              <button type="button" class="vl6-btn" onclick="open12GroupsPreviewDrawer()">预览 12 组词单与分镜</button>
              <button type="button" class="vl6-btn vl6-btn-primary vl6-writer-only" id="ks6-push-kb-btn" onclick="pushStrategyToAdAgentUI()">推送策略草稿至 AD-Agent 知识库</button>
            </div>
          </div>
          <div class="ks6-dual-routes" id="ks6-dual-routes"></div>
        </section>
      </div>`;
  }

  function renderSeasonalitySvg(season) {
    const box = document.getElementById("ks6-season-box");
    if (!box) return;
    const vals = (season?.monthly_searches && season.monthly_searches.length === 12)
      ? season.monthly_searches.map(v => Number(v || 0))
      : [148000, 108000, 102000, 106000, 110000, 92000, 98000, 108000, 114000, 124000, 154560, 128000];
    const maxV = Math.max(10, ...vals), minV = Math.min(...vals);
    const span = Math.max(1, maxV - minV);
    const pts = vals.map((v, idx) => [Math.round(20 + (idx * 295) / 11), Math.round(92 - ((v - minV) / span) * 72)]);
    const ranked = vals.map((v, i) => [v, i]).sort((a, b) => b[0] - a[0]);
    const topIdx = ranked[0]?.[1] ?? 10, secIdx = ranked[1]?.[1] ?? 0;
    const leftIdx = Math.min(topIdx, secIdx), rightIdx = Math.max(topIdx, secIdx);
    const peaks = season?.peaks || ["1月装机峰", "11月礼赠峰"];

    box.innerHTML = `
      <svg viewBox="0 0 340 115" class="ks6-season-svg" role="img" aria-label="12个月搜索季节双波峰折线">
        <line x1="15" y1="25" x2="325" y2="25" class="vl6-grid-line" />
        <line x1="15" y1="60" x2="325" y2="60" class="vl6-grid-line" />
        <line x1="15" y1="95" x2="325" y2="95" class="vl6-grid-line" />
        <polyline fill="none" class="vl6-line-own" points="${pts.map(([x, y]) => `${x},${y}`).join(" ")}" />
        <circle cx="${pts[leftIdx][0]}" cy="${pts[leftIdx][1]}" r="4" class="vl6-dot-own" />
        <circle cx="${pts[rightIdx][0]}" cy="${pts[rightIdx][1]}" r="4" class="vl6-dot-danger" />
      </svg>
      <div class="ks6-peak-row">
        <span class="vl6-leg-own">${esc(peaks[0] || "1月装机峰")}</span>
        <span class="vl6-leg-danger">${esc(peaks[1] || "11月礼赠峰")}</span>
      </div>`;
  }

  function postureTagClass(label) {
    if (label.includes("强攻")) return "vl6-tag-danger";
    if (label.includes("纯搜索")) return "vl6-tag-info";
    return "vl6-tag-neutral";
  }

  function renderView(data) {
    renderShell();
    document.querySelectorAll("#sub-03-pool .vl6-writer-only").forEach(el => { el.style.display = isWriter() ? "" : "none"; });
    const strat = data.strategy_delivery || {}, funnel = strat.funnel_audit || {};
    const wordMeta = document.getElementById("ks6-word-meta");
    if (wordMeta) wordMeta.textContent = `当前词表：Google 规划师 ${Number(data.kp_word_count || 0).toLocaleString()} 词 · 自有搜索词 ${Number(data.own_search_term_count || 0).toLocaleString()} 词`;

    const ratioEl = document.getElementById("ks6-peak-ratio");
    if (ratioEl) ratioEl.textContent = `峰谷比 ${Number(data.seasonality?.peak_trough_ratio || 1.68).toFixed(2)}x`;
    const brandEl = document.getElementById("ks6-brand-share");
    if (brandEl) brandEl.textContent = `品牌词 ${Number(data.brand_keyword_share_pct || 0).toFixed(1)}%`;
    renderSeasonalitySvg(data.seasonality || {});
    const ownMig = document.getElementById("ks6-own-migration");
    if (ownMig) ownMig.textContent = data.own_term_migration?.note || "";

    const tbody = document.getElementById("ks6-dislocation-tbody");
    if (tbody) {
      const rows = (data.dislocation_matrix || []).map(r => `
        <tr>
          <td class="vl6-td-strong">${esc(r.brand_name)}</td>
          <td class="mono">${esc(r.monthly_searches_display || r.monthly_searches)}</td>
          <td class="mono ${Number(r.meta_active_ads || 0) >= 40 ? "ks6-text-danger" : "vl6-td-note"}">${Number(r.meta_active_ads || 0)}条</td>
          <td style="text-align:right;"><span class="vl6-tag ${postureTagClass(String(r.posture_label || ""))}">${esc(r.posture_label)}</span></td>
        </tr>`).join("");
      const leg = data.legacy_collapse_pool || [];
      const legSummary = leg.length
        ? leg.slice(0, 2).map(x => `${x.model} (${Number(x.yoy_change_pct || 0) > 0 ? "+" : ""}${Number(x.yoy_change_pct || 0).toFixed(0)}%)`).join(" & ")
        : "暂无显著塌方老机";
      const legRow = `
        <tr>
          <td class="vl6-td-strong">老机换购池</td>
          <td class="mono ks6-text-warn" colspan="2">${esc(legSummary)}</td>
          <td style="text-align:right;"><span class="vl6-tag vl6-tag-warn">高意图替换</span></td>
        </tr>`;
      tbody.innerHTML = rows + legRow;
    }

    const dedupTag = document.getElementById("ks6-dedup-tag");
    if (dedupTag) dedupTag.textContent = `LP 去重省 ${Number(funnel.dedup_cost_saved_pct || 80.8).toFixed(1)}%`;
    const fBars = document.getElementById("ks6-funnel-bars");
    if (fBars) {
      const dist = funnel.funnel_distribution || [];
      const clsFor = idx => (idx === 0 ? "vl6-bar-primary" : (idx === 1 ? "vl6-bar-lapis" : "vl6-bar-muted"));
      fBars.innerHTML = dist.map((f, idx) => `
        <div class="vl6-bar-item">
          <div class="vl6-bar-top"><span>${esc(f.label)}</span><span class="mono">${Number(f.share_pct || 0).toFixed(0)}%</span></div>
          <div class="vl6-bar-track"><div class="vl6-bar-fill ${clsFor(idx)}" style="width:${Math.min(100, Math.max(0, Number(f.share_pct || 0)))}%;"></div></div>
        </div>`).join("");
    }
    const gapEl = document.getElementById("ks6-gap-note");
    if (gapEl) gapEl.textContent = funnel.own_creative_gap?.headline_note || "";
    const routeAudit = funnel.traffic_routing_audit || {};
    const routeEl = document.getElementById("ks6-routing-note");
    if (routeEl) routeEl.textContent = `DTC 独立站承接 ${Number(routeAudit.dtc_share_pct || 68).toFixed(0)}% · Amazon 站内承接 ${Number(routeAudit.amazon_share_pct || 32).toFixed(0)}%`;

    const bannerEl = document.getElementById("ks6-compliance-banner");
    if (bannerEl) bannerEl.textContent = strat.compliance_banner || "";
    const dualBox = document.getElementById("ks6-dual-routes");
    if (dualBox) {
      const ra = strat.dual_paths?.route_a || {}, rb = strat.dual_paths?.route_b || {};
      dualBox.innerHTML = [
        [ra, "ks6-route-a"],
        [rb, "ks6-route-b"],
      ].map(([r, cls]) => `
        <div class="ks6-route-col">
          <div class="ks6-route-hd">
            <span class="vl6-sec-title ${cls}">${esc(r.title || "")}</span>
            <span class="vl6-meta-note mono">${Number(r.group_count || 6)} 组词单</span>
          </div>
          <p class="ks6-route-desc">${esc(r.summary || "")}</p>
          <p class="vl6-meta-note mono">代表词：${esc((r.sample_keywords || []).join(" · "))}</p>
        </div>`).join("");
    }
  }

  window.refreshKeywordStrategyV6 = async function () {
    renderShell();
    const resp = await fetch(`/api/v6/keyword-pool/summary?category_id=${encodeURIComponent(activeCategory())}`, { headers: { "X-ADG-Workspace": activeSlot() } });
    if (!resp.ok) return;
    state.data = await resp.json();
    renderView(state.data);
  };

  window.uploadKeywordPoolCsvUI = async function (event) {
    const files = Array.from(event?.target?.files || []);
    if (!files.length) return;
    if (!isWriter()) { if (typeof showToast === "function") showToast("访客角色为只读"); return; }
    const fd = new FormData();
    fd.append("category_id", activeCategory());
    if (files.length === 1) {
      const low = files[0].name.toLowerCase();
      fd.append(low.includes("search_term") || low.includes("搜索词") ? "search_terms_file" : "kp_file", files[0]);
    } else {
      const stIdx = files.findIndex(f => /search_term|搜索词/i.test(f.name));
      const stFile = stIdx >= 0 ? files[stIdx] : files[1];
      const kpFile = files.find(f => f !== stFile) || files[0];
      fd.append("kp_file", kpFile);
      fd.append("search_terms_file", stFile);
    }
    const resp = await fetch("/api/v6/keyword-pool/upload-csv", { method: "POST", headers: { "X-ADG-Workspace": activeSlot() }, body: fd });
    event.target.value = "";
    const out = await resp.json().catch(() => ({}));
    if (!resp.ok) { if (typeof showToast === "function") showToast(out.detail || "词表导入失败"); return; }
    if (typeof showToast === "function") showToast(`已载入规划师 ${out.kp_word_count || 0} 词 / 搜索词 ${out.own_search_term_count || 0} 词`);
    await window.refreshKeywordStrategyV6();
  };

  window.download12GroupsWordlistCsv = function () {
    const url = `/api/v6/strategy-delivery/export-12groups-csv?category_id=${encodeURIComponent(activeCategory())}&workspace=${encodeURIComponent(activeSlot())}`;
    const a = document.createElement("a");
    a.href = url; a.style.display = "none";
    document.body.appendChild(a); a.click(); a.remove();
    if (typeof showToast === "function") showToast("已触发 12 组 Google Ads Editor 标准词单 CSV 下载");
  };

  window.open12GroupsPreviewDrawer = function () {
    const strat = state.data?.strategy_delivery;
    if (!strat || typeof openDrawer !== "function") return;
    const grpLines = (strat.wordlist_groups || []).map(g => `${g.group_name}  ·  ${g.keyword_count} 词${g.target_lp ? `  →  ${g.target_lp}` : ""}`).join("\n");
    const sbLines = (strat.storyboards || []).map(s => `[${s.duration} · 路线${s.route}] ${s.script}`).join("\n");
    openDrawer("12 组投放词单结构与三时长合规分镜", strat.compliance_banner || "", [["词单组数", `${strat.wordlist_group_count || 12} 组`], ["词条总数", `${strat.wordlist_total_rows || 0} 条`]], `${grpLines}\n\n--- 三时长初筛分镜 ---\n${sbLines}`, true);
  };

  window.pushStrategyToAdAgentUI = async function () {
    if (!isWriter()) { if (typeof showToast === "function") showToast("访客角色为只读"); return; }
    const resp = await fetch("/api/v6/strategy-delivery/push-ad-agent", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-ADG-Workspace": activeSlot() },
      body: JSON.stringify({ category_id: activeCategory(), dry_run: false }),
    });
    const out = await resp.json().catch(() => ({}));
    if (!resp.ok) { if (typeof showToast === "function") showToast(out.detail || "推送知识库草案失败"); return; }
    if (typeof showToast === "function") showToast("策略知识卡草稿已写入 AD-Agent staging 待人工审核");
    if (typeof openDrawer === "function") {
      openDrawer("已投递 AD-Agent 知识库草案 (staging)", "遵循人工终审边界 · 状态锁定 draft", [["桥接模式", out.bridge_mode || "—"], ["落地路径", out.staged_markdown_path || out.planned_markdown_path || "—"]], JSON.stringify(out, null, 2), true);
    }
  };

  installSub03PoolBridge();
  renderShell();
  document.addEventListener("adg:category-changed", () => { if (isPoolVisible()) window.refreshKeywordStrategyV6(); });
  document.addEventListener("workspace-slot-change", () => { if (isPoolVisible()) window.refreshKeywordStrategyV6(); });
})();
