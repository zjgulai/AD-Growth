/* AD-Growth v4.2 NA/EU Trust Content Factory + Four-Gate Compliance Auditor */
let contentFactoryMarket = "NA";
let complianceMarket = "NA";
let latestContentPack = null;
let latestComplianceVerdict = null;

function switchSub03(tab, btn) {
  ["matrix", "content", "compliance", "radar", "voc"].forEach(name => {
    const el = document.getElementById(`sub-03-${name}`);
    if (el) el.style.display = name === tab ? "" : "none";
  });
  document.querySelectorAll("#sub-03-seg .seg-item").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  if (tab === "compliance") refreshComplianceLogs();
  if (tab === "radar" && typeof refreshRadarSummary === "function") refreshRadarSummary();
  if (tab === "voc" && typeof refreshVocSummary === "function") refreshVocSummary();
}

function openContentFactory(skuCode = "", persona = "", market = "") {
  switchView("category");
  const tabBtn = document.querySelectorAll("#sub-03-seg .seg-item")[1];
  switchSub03("content", tabBtn);
  if (skuCode && document.getElementById("cf-sku")) document.getElementById("cf-sku").value = skuCode;
  if (persona && document.getElementById("cf-persona")) document.getElementById("cf-persona").value = persona;
  if (market) setContentFactoryMarket(market);
}

function openComplianceAuditor(prefillText = "") {
  switchView("category");
  const tabBtn = document.querySelectorAll("#sub-03-seg .seg-item")[2];
  switchSub03("compliance", tabBtn);
  if (prefillText && document.getElementById("cmp-text")) document.getElementById("cmp-text").value = prefillText;
}

function setContentFactoryMarket(market) {
  contentFactoryMarket = market === "EU" ? "EU" : "NA";
  document.getElementById("cf-mkt-na")?.classList.toggle("active", contentFactoryMarket === "NA");
  document.getElementById("cf-mkt-eu")?.classList.toggle("active", contentFactoryMarket === "EU");
}

function setComplianceMarket(market) {
  complianceMarket = market === "EU" ? "EU" : "NA";
  document.getElementById("cmp-mkt-na")?.classList.toggle("active", complianceMarket === "NA");
  document.getElementById("cmp-mkt-eu")?.classList.toggle("active", complianceMarket === "EU");
}

function verdictClass(verdict) {
  if (verdict === "BLOCKED_VETO") return "blocked";
  if (verdict === "REVISE_REQUIRED") return "revise";
  if (verdict === "HUMAN_FINAL_REVIEW_REQUIRED") return "human";
  return "pass";
}

function verdictLabel(verdict) {
  return {
    BLOCKED_VETO: "BLOCKED_VETO · 硬否决",
    HUMAN_FINAL_REVIEW_REQUIRED: "HUMAN_FINAL_REVIEW_REQUIRED · 强制人工终审",
    REVISE_REQUIRED: "REVISE_REQUIRED · 需修改",
    PASS_PRELIMINARY_SCREEN: "PASS_PRELIMINARY_SCREEN · 通过机器初筛",
  }[verdict] || verdict || "未审计";
}

function gateStatusPill(status) {
  const cls = status === "BLOCKED" ? "err" : (status === "REVISE" || status === "ESCALATE") ? "warn" : "ok";
  return `<span class="pill ${cls}">${escapeHtml(status)}</span>`;
}

function renderVerdictBanner(verdict, compact = false) {
  const cls = verdictClass(verdict?.verdict);
  const blocking = (verdict?.blocking_gates || []).join(" · ") || "无";
  return `<div class="verdict-banner ${cls}">
    <div>
      <div class="verdict-title">${escapeHtml(verdictLabel(verdict?.verdict))}</div>
      <div class="verdict-note">机器初筛仅供参考，上线前必须人工确认。硬否决闸：${escapeHtml(blocking)}</div>
    </div>
    ${compact ? "" : `<span class="pill ${cls === "blocked" ? "err" : cls === "pass" ? "ok" : "warn"}">${escapeHtml(verdict?.market || "-")} · ${escapeHtml(verdict?.sku_code || "-")}</span>`}
  </div>`;
}

function renderTrustBrief(brief) {
  const facts = brief.objective_parameter_facts || [];
  const anchors = brief.market_specific_fact_anchors || [];
  return `<div class="content-block">
    <h4>TrustBrief 事实底座 · ${escapeHtml(brief.product_display_name)} · ${escapeHtml(brief.market)}</h4>
    <div class="grid-2" style="margin-bottom:0;align-items:start;">
      <div>
        <div class="tile-hd-mono" style="margin-bottom:8px;">客观参数事实（未核验字段不输出）</div>
        <ul class="fact-list">${facts.map(x => `<li>${escapeHtml(x)}</li>`).join("") || "<li>该 SKU 无数值硬件参数写入事实底座。</li>"}</ul>
      </div>
      <div>
        <div class="tile-hd-mono" style="margin-bottom:8px;">${escapeHtml(brief.market)} 市场专属事实锚点</div>
        <ul class="fact-list">${anchors.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
      </div>
    </div>
    <div class="tile-hd-mono" style="margin:12px 0 8px;">市场禁用红线</div>
    <div class="matched-term-list">${(brief.market_forbidden_redlines || []).map(x => `<span class="pill err">${escapeHtml(x)}</span>`).join("")}</div>
    <div class="verdict-note" style="margin-top:10px;">${escapeHtml(brief.fabrication_guardrail || "")}</div>
  </div>`;
}

function renderHookMatrix(hooks) {
  return `<div class="content-block">
    <h4>TikTok 3s Hook 矩阵 · 英文 ≤12 词 · 利益点 ≤2</h4>
    <div class="hook-grid">${(hooks || []).map((h, idx) => {
      const text = h.hook_en || h.text || "";
      const words = h.word_count || countWordsLocal(text);
      const benefits = h.benefit_tags || [];
      return `<div class="hook-card">
        <div class="hook-meta">HOOK ${idx + 1} · ${escapeHtml(String(words))}/12 WORDS · ${escapeHtml(String(benefits.length))}/2 BENEFITS</div>
        <div class="hook-text">${escapeHtml(text)}</div>
        <div style="font-size:12.5px;color:var(--ink-secondary);">${escapeHtml(h.hook_zh || "")}</div>
        <div>${benefits.map(t => `<span class="pill blue" style="margin-right:4px;">${escapeHtml(t)}</span>`).join("")}</div>
        <div style="font-size:12.5px;color:var(--ink-secondary);"><strong>首视觉动作：</strong>${escapeHtml(h.first_3s_visual_action || h.first_visual_action || "")}</div>
        <div style="font-size:11.5px;color:var(--ink-muted);"><strong>禁拍：</strong>${escapeHtml((h.do_not_shoot_list || []).slice(0, 2).join("；"))}</div>
      </div>`;
    }).join("")}</div>
  </div>`;
}

function countWordsLocal(text) {
  return String(text || "").trim().split(/\s+/).filter(x => /[a-z0-9]/i.test(x)).length;
}

function copyContentText(btn) {
  const text = btn?.dataset?.copy || "";
  if (!text) return;
  const done = () => showToast("已复制广告文案");
  if (navigator.clipboard?.writeText) navigator.clipboard.writeText(text).then(done).catch(() => showToast("复制失败，请手动选择文本"));
  else {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
    done();
  }
}

function renderAdCopy(copy) {
  const labels = {
    pain_proof_opening: "① 痛点实测切口",
    lifestyle_freedom: "② 场景解放切口",
    rational_spec_comparison: "③ 竞品平替/参数对比切口",
    trust_value_offer_cta: "④ 信任背书/价值收束切口",
  };
  return `<div class="content-block">
    <h4>四维付费广告文案</h4>
    <div class="copy-grid" style="grid-template-columns:1fr;">${Object.entries(labels).map(([key, label]) => `<div class="copy-cell"><strong>${escapeHtml(label)}</strong><br>${escapeHtml(copy?.[key] || "")}<br><button class="btn-pill copy-inline-btn" data-copy="${escapeHtml(copy?.[key] || "")}" onclick="copyContentText(this)">复制本段</button></div>`).join("")}</div>
  </div>`;
}

function renderListingChain(listing) {
  const chain = listing?.persuasion_chain_6_8s || {};
  const questions = listing?.interruption_4_questions || listing?.interruption_questions || {};
  const bullets = listing?.bullets_5_slot || [];
  const title = listing?.title_3_segment || listing?.title_3_segments || "";
  return `<div class="content-block">
    <h4>Amazon Listing / PDP 6–8s 心理说服链</h4>
    <div class="mono" style="font-size:12px;color:var(--lapis-600);margin-bottom:8px;">${escapeHtml(title)}</div>
    ${Object.entries(chain).map(([time, text]) => {
      const timeLabel = {step1_0_2s_scene: "0-2s 场景", step2_2_4s_pain_voc: "2-4s 痛点VoC", step3_4_6s_proof_trust: "4-6s 证据信任", step4_6_8s_close_cta: "6-8s 收束CTA"}[time] || time;
      return `<div class="chain-step"><div class="chain-time">${escapeHtml(timeLabel)}</div><div>${escapeHtml(text)}</div></div>`;
    }).join("")}
    <div style="margin:14px 0 0;">
      <div class="tile-hd-mono" style="margin-bottom:8px;">四个高中断率提问</div>
      ${Object.entries(questions).map(([kind, q]) => `<div style="font-size:12.5px;margin-bottom:7px;"><span class="pill">${escapeHtml(kind)}</span> ${escapeHtml(q)}</div>`).join("")}
      <div class="tile-hd-mono" style="margin:12px 0 8px;">五槽位 Bullets</div>
      ${bullets.map(b => `<div class="bullet-slot"><div class="bullet-slot-name">${escapeHtml(b.slot)}</div><div><strong>${escapeHtml(b.title)}</strong><br><span style="color:var(--ink-secondary);">${escapeHtml(b.text)}</span></div></div>`).join("")}
    </div>
  </div>`;
}

function renderVisualDirection(visual) {
  const modules = visual?.a_plus_modules || [];
  return `<div class="content-block">
    <h4>破“冷白医疗感”主图与 A+ 视觉指导</h4>
    <div style="font-size:13px;color:var(--ink-secondary);margin-bottom:10px;">${escapeHtml(visual?.hero_image_direction || "")}</div>
    ${modules.map(m => `<div class="chain-step"><div class="chain-time">${escapeHtml(m.module)}</div><div>${escapeHtml(m.purpose)}</div></div>`).join("")}
    <div class="tile-hd-mono" style="margin:12px 0 8px;">禁拍画面清单</div>
    <ul class="fact-list">${(visual?.do_not_shoot_list || []).map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
    <div class="verdict-note" style="margin-top:8px;">${escapeHtml(visual?.infant_policy || "")}</div>
  </div>`;
}

function renderPersonaSlice(persona) {
  if (!persona) return "";
  return `<div class="content-block">
    <h4>人群切片：${escapeHtml(persona.label || "")}</h4>
    <div class="grid-3" style="margin-bottom:0;">
      <div class="persona-card"><strong>核心焦虑</strong><br>${escapeHtml(persona.core_anxiety || "")}</div>
      <div class="persona-card"><strong>决策驱动</strong><br>${escapeHtml(persona.decision_driver || "")}</div>
      <div class="persona-card"><strong>语言边界</strong><br>${escapeHtml(persona.language_rules || "")}</div>
    </div>
  </div>`;
}

function renderContentPack(pack) {
  const box = document.getElementById("cf-output-box");
  if (!box) return;
  const listing = pack.amazon_listing_persuasion || {};
  const visual = listing.visual_art_direction || pack.visual_art_direction || {};
  box.innerHTML = `
    ${renderVerdictBanner(pack.compliance_verdict)}
    ${renderTrustBrief(pack.trust_brief || {})}
    ${renderPersonaSlice(pack.persona_slice)}
    <div class="content-split">
      <div>
        ${renderHookMatrix(pack.tiktok_3s_hooks || pack.tiktok_3s_hook_matrix || [])}
        ${renderAdCopy(pack.paid_ad_copy_4d || {})}
      </div>
      <div>
        ${renderListingChain(listing)}
        ${renderVisualDirection(visual)}
      </div>
    </div>
  `;
}

async function generateTrustContentPackUI() {
  const payload = {
    sku_code: document.getElementById("cf-sku")?.value || "M5",
    market: contentFactoryMarket,
    persona_slice: document.getElementById("cf-persona")?.value || "second_time_working",
    pain_angle: document.getElementById("cf-pain")?.value || "noise_discretion",
    is_creator_ugc: Boolean(document.getElementById("cf-ugc")?.checked),
    infant_on_camera: Boolean(document.getElementById("cf-infant")?.checked),
    save_audit: Boolean(document.getElementById("cf-save")?.checked),
  };
  const resp = await fetch("/api/v4/content/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await readJsonOrToast(resp, "双轨内容包生成");
  if (!data) return;
  latestContentPack = data;
  renderContentPack(data);
  showToast(data.compliance_verdict?.verdict === "PASS_PRELIMINARY_SCREEN" ? "内容包已通过机器初筛" : `内容包裁决：${data.compliance_verdict?.verdict}`);
}

function renderGateCard(gate) {
  const statusCls = gate.status === "BLOCKED" ? "blocked" : gate.status === "REVISE" ? "revise" : gate.status === "ESCALATE" ? "escalate" : "pass";
  const matches = gate.matched_terms || [];
  const dimensions = gate.dimensions ? `<div style="margin-top:8px;">${Object.entries(gate.dimensions).map(([k, v]) => `<div style="font-size:11.5px;display:flex;justify-content:space-between;gap:8px;border-top:1px solid var(--hairline);padding:5px 0;"><span class="mono">${escapeHtml(k)}</span><strong>${escapeHtml(v)}</strong></div>`).join("")}</div>` : "";
  const checklist = gate.infant_human_review_checklist?.length ? `<ul class="fact-list" style="margin-top:8px;">${gate.infant_human_review_checklist.map(x => `<li>${escapeHtml(x)}</li>`).join("")}</ul>` : "";
  return `<div class="gate-card ${statusCls}">
    <div class="gate-title"><span>${escapeHtml(gate.gate_id)}</span>${gateStatusPill(gate.status)}</div>
    <div class="matched-term-list">${matches.length ? matches.map(t => `<span class="pill err">${escapeHtml(t)}</span>`).join("") : '<span class="pill ok">无命中禁词</span>'}</div>
    <div style="font-size:12.5px;color:var(--ink-secondary);">${escapeHtml(gate.safe_rewrite_hint || "")}</div>
    ${dimensions}${checklist}
  </div>`;
}

function renderComplianceVerdict(verdict) {
  const box = document.getElementById("cmp-result-box");
  if (!box) return;
  const gates = Object.values(verdict.gates || {});
  box.innerHTML = `
    ${renderVerdictBanner(verdict)}
    <div class="gate-grid">${gates.map(renderGateCard).join("")}</div>
    <div class="verdict-note" style="margin-top:10px;">can_publish_auto=${escapeHtml(String(verdict.can_publish_auto))} · can_stage_to_kb=${escapeHtml(String(verdict.can_stage_to_kb))} · GDPR Creator License=${escapeHtml(String(verdict.gates?.G3_FTC_GDPR_DISCLOSURE?.gdpr_Creator_License_Required || false))}</div>
  `;
}

async function runComplianceAuditUI() {
  const text = document.getElementById("cmp-text")?.value || "";
  if (!text.trim()) {
    showToast("请先粘贴待审文案");
    return;
  }
  const payload = {
    text,
    visual_notes: document.getElementById("cmp-visual")?.value || "",
    market: complianceMarket,
    sku_code: document.getElementById("cmp-sku")?.value || "M5",
    asset_type: document.getElementById("cmp-asset")?.value || "paid_ad_script",
    is_creator_ugc: Boolean(document.getElementById("cmp-ugc")?.checked),
    infant_on_camera: Boolean(document.getElementById("cmp-infant")?.checked),
    save_log: Boolean(document.getElementById("cmp-save")?.checked),
  };
  const resp = await fetch("/api/v4/compliance/audit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await readJsonOrToast(resp, "合规审计");
  if (!data) return;
  latestComplianceVerdict = data;
  renderComplianceVerdict(data);
  if (data.audit_saved) refreshComplianceLogs();
}

function fillComplianceSample(kind) {
  const textEl = document.getElementById("cmp-text");
  const visualEl = document.getElementById("cmp-visual");
  if (!textEl) return;
  const ugcEl = document.getElementById("cmp-ugc");
  const infantEl = document.getElementById("cmp-infant");
  if (kind === "medical_fda") {
    setComplianceMarket("NA");
    textEl.value = "FDA approved pump that cures mastitis and prevents mastitis pain. Guaranteed 2x milk in 24 hours.";
    if (visualEl) visualEl.value = "妈妈独处吸乳，无婴儿出镜。";
    if (ugcEl) ugcEl.checked = false;
    if (infantEl) infantEl.checked = false;
  } else if (kind === "eu_mismatch_green") {
    setComplianceMarket("EU");
    textEl.value = "Aeroflow $0 insurance covered pump. 100% eco-friendly and planet-saving for every European family.";
    if (visualEl) visualEl.value = "欧洲家庭场景，无婴儿特写。";
    if (ugcEl) ugcEl.checked = false;
    if (infantEl) infantEl.checked = false;
  } else if (kind === "infant_review") {
    setComplianceMarket("NA");
    textEl.value = "#ad FDA-registered context with food-grade BPA-free silicone, transparent warranty and calm setup guidance.";
    if (visualEl) visualEl.value = "newborn baby latching close-up in a nursery with soft blankets.";
    if (ugcEl) ugcEl.checked = true;
    if (infantEl) infantEl.checked = true;
  } else {
    setComplianceMarket("NA");
    textEl.value = "#MomcozyPartner #ad Momcozy M5 uses a DoubleFit soft-hard dual silicone flange, food-grade BPA-free silicone, <45dB low-noise design, about 230g per unit, and 4 washable parts. Check the fit and quick-start guide.";
    if (visualEl) visualEl.value = "妈妈独处完成产品组装与收纳，无婴儿出镜，无裸露胸部特写。";
    if (ugcEl) ugcEl.checked = true;
    if (infantEl) infantEl.checked = false;
  }
}

async function refreshComplianceLogs() {
  const market = document.getElementById("cmp-log-market")?.value || "all";
  const sku = document.getElementById("cmp-log-sku")?.value || "all";
  const box = document.getElementById("cmp-logs-box");
  if (!box) return;
  const resp = await fetch(`/api/v4/compliance/logs?market=${encodeURIComponent(market)}&sku_code=${encodeURIComponent(sku)}&limit=30`);
  const data = await readJsonOrToast(resp, "合规留痕加载");
  if (!data) return;
  const rows = data.logs || [];
  if (!rows.length) {
    box.innerHTML = '<div style="padding:14px;color:var(--ink-muted);font-size:13px;">暂无合规审计留痕。guest 可预览审计，operator/admin 可保存留痕。</div>';
    return;
  }
  box.innerHTML = `<table class="audit-log-table"><thead><tr><th>时间</th><th>市场/SKU</th><th>资产</th><th>裁决</th><th>否决闸</th><th>操作人</th></tr></thead><tbody>${rows.map(row => {
    const cls = row.verdict === "BLOCKED_VETO" ? "err" : row.verdict === "PASS_PRELIMINARY_SCREEN" ? "ok" : "warn";
    return `<tr>
      <td class="mono">${escapeHtml(row.created_at || "")}</td>
      <td><strong>${escapeHtml(row.market || "")}</strong> · ${escapeHtml(row.sku_code || "")}</td>
      <td>${escapeHtml(row.asset_type || "")}</td>
      <td><span class="pill ${cls}">${escapeHtml(row.verdict || "")}</span></td>
      <td>${escapeHtml(((row.blocking_gates || [])).join(" · ") || "-")}</td>
      <td>${escapeHtml(row.operator || "")}</td>
    </tr>`;
  }).join("")}</tbody></table>`;
}

function applyContentComplianceGuestGuards() {
  if (currentUserRole === "guest") {
    ["cf-save-wrap", "cmp-save-wrap"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.style.display = "none";
    });
  }
}

setTimeout(applyContentComplianceGuestGuards, 700);
