  let cmdkActiveIndex = 0;
  let cmdkFiltered = [];
  let cmdkReturnFocus = null;

  function buildCmdKItems() {
    const items = [
      { title: "01 今日决策", subtitle: "工作区", action: "view:brief", keywords: "morning brief kpi" },
      { title: "02 诊断与对账", subtitle: "工作区", action: "view:tickets", keywords: "g0 g8 l0 reconciliation" },
      { title: "03 品类情报", subtitle: "工作区", action: "view:category", keywords: "matrix competitor whitespace" },
      { title: "04 货盘与排期", subtitle: "工作区", action: "view:planner", keywords: "sku 80/20 slots" },
      { title: "05 参数口径", subtitle: "工作区", action: "view:config", keywords: "settings schema formula presets" },
      { title: "打开跨域异常路由与冲突仲裁 (Trigger Hub)", subtitle: "01 子标签", action: "sub01:trigger", keywords: "trigger hub incident conflict dedupe 跨域 冲突 仲裁" },
      { title: "打开 geo-DiD 真实增量与 Hill 边际实验室", subtitle: "01 子标签", action: "sub01:causal", keywords: "geo did iroas hill mroas incrementality 因果 增量" },
      { title: "G0–G8 五段式工单", subtitle: "02 子标签", action: "sub02:g0g8", keywords: "ticket rollback" },
      { title: "T6 双轨异常监控", subtitle: "02 子标签", action: "sub02:t6", keywords: "pacing roi csv" },
      { title: "Meta 命名 / UTM / 规则编译", subtitle: "02 子标签", action: "sub02:preflight", keywords: "utm automated rules" },
      { title: "21列 Action-Log 回滚复核", subtitle: "02 子标签", action: "sub02:actionlog", keywords: "rollback audit csv" },
      { title: "打开 Amazon 搜索词四层分流器", subtitle: "02 子标签", action: "sub02:amazonppc", keywords: "amazon ppc search term negative exact harvest a10 亚马逊 否词" },
      { title: "打开 T4 人群新鲜度锁与反欺诈雷达", subtitle: "02 子标签", action: "sub02:defense", keywords: "t4 audience freshness click fraud listing hijack 人群 反欺诈 跟卖" },
      { title: "打开品牌词违规竞价抓捕 (TM+)", subtitle: "02 子标签", action: "sub02:brandguard", keywords: "brand bidding trademark tm affiliate hijack uncloak clawback 品牌词 商标 联盟 劫持 解包" },
      { title: "打开竞对投放变化率与新品雷达", subtitle: "03 子标签", action: "sub03:velocity", keywords: "creative velocity launch radar shopify sitemap 双口径 变化率 新品雷达 竞对风向" },
      { title: "打开搜索词池格局与 12 组策略交付舱", subtitle: "03 子标签", action: "sub03:pool", keywords: "keyword planner pool dislocation 12 groups google ads editor ad-agent 词池 错位表 12组词单 策略交付" },
      { title: "打开 NA/EU 双轨内容工厂", subtitle: "03 子标签", action: "sub03:content", keywords: "trustbrief tiktok hook content factory 内容工厂" },
      { title: "打开四道 P0 合规否决闸审计器", subtitle: "03 子标签", action: "sub03:compliance", keywords: "g1 g2 g3 g4 fda ftc gdpr veto 合规" },
      { title: "打开 Entry-C 微美分雷达与一拍三剪拓扑", subtitle: "03 子标签", action: "sub03:radar", keywords: "entry-c radar micro cent one shoot multi cut evergreen 雷达 一拍三剪" },
      { title: "打开竞品 1-2 星差评 VoC 直通车", subtitle: "03 子标签", action: "sub03:voc", keywords: "voc competitor negative reviews inventory reroute 差评 竞品" },
      { title: "打开数据源路由与密钥保险箱控制台", subtitle: "05 子标签", action: "sub05:datahub", keywords: "data hub connector quota monid waterfall 数据源 配额 熔断" },
      { title: "打开 /tools 数据采集工具选型中心", subtitle: "高频动作", action: "action:open_tools", keywords: "tools mcp skill cli registry 工具库 选型" },
      { title: "打开 MCP 岗位分包与 Sage/LobsterAI 接入器", subtitle: "高频动作", action: "action:open_tools", keywords: "mcp toolsets sage lobsterai cursor claude code streamable http stdio 分包 接入器" },
      { title: "复制远程 Agent SKILL.md 挂载指令", subtitle: "高频动作", action: "action:copy_skill", keywords: "skill md cursor claude code sage mcp mount 挂载" },
      { title: "生成 Amazon Listing 6-8s 说服链", subtitle: "高频动作", action: "action:generate_listing", keywords: "amazon listing bullets persuasion chain pdp" },
      { title: "SKU 货盘与 80/20 槽位", subtitle: "04 子标签", action: "sub04:slots", keywords: "testing scaling" },
      { title: "T1–T2 月度预算宪法", subtitle: "04 子标签", action: "sub04:budget", keywords: "reserve platform allocation" },
      { title: "TCPL 三步校准", subtitle: "04 子标签", action: "sub04:tcpl", keywords: "vat refund attribution ltv" },
      { title: "打开 SKU S/A/B/C 健康度扫描", subtitle: "04 子标签", action: "sub04:skuhealth", keywords: "sku health s abc degraded honest 毛利 库存" },
      { title: "打开 TikTok 达人 NetCVR 排毒台", subtitle: "04 子标签", action: "sub04:creators", keywords: "creator netcvr refund detox spark brief 达人 退货" },
      { title: "打开站外竞对 Aff 布局与挖角雷达", subtitle: "04 子标签", action: "sub04:competitorAff", keywords: "competitor affiliate levanta amazon a10 poaching bd brief 竞对 联盟 挖角" },
      { title: "生成合规达人 Brief", subtitle: "高频动作", action: "sub04:creators", keywords: "influencer brief gdpr ftc ad disclosure" },
      { title: "导出本周战报 PDF", subtitle: "高频动作", action: "action:export_report", keywords: "report pdf executive" },
      { title: "导出 21列 Action-Log CSV", subtitle: "高频动作", action: "action:export_action_logs", keywords: "action log csv" },
    ];
    if (currentUserRole !== "guest") {
      items.push(
        { title: "上传 Meta 报表 CSV", subtitle: "高频动作", action: "action:upload_meta", keywords: "meta csv upload" },
        { title: "上传 T6 实测 CSV", subtitle: "高频动作", action: "action:upload_t6", keywords: "t6 upload pacing" },
        { title: "上传 Amazon 搜索词报告", subtitle: "高频动作", action: "action:upload_amazon_ppc", keywords: "amazon ppc csv upload search term" },
        { title: "上传达人 NetCVR CSV", subtitle: "高频动作", action: "action:upload_creator", keywords: "creator tiktok affiliate csv upload" },
        { title: "上传 SKU 健康度 CSV", subtitle: "高频动作", action: "action:upload_sku_health", keywords: "sku health csv upload cogs inventory" },
      );
    }
    if (runtimeConfigData) {
      (runtimeConfigData.skus || []).forEach(s => items.push({
        title: `${s.sku_code} · ${s.display_name}`,
        subtitle: `SKU · AOV $${s.aov_usd} · 库存 ${s.inventory_rate_pct}%`,
        action: `sku:${s.sku_code}`,
        keywords: `${s.tactical_role} ${s.maternal_lifecycle}`,
      }));
      (runtimeConfigData.schema || []).forEach(it => items.push({
        title: it.label,
        subtitle: `参数口径 · ${it.key} · ${it.formula}`,
        action: `param:${it.key}`,
        keywords: `${it.key} ${it.caliber} ${it.source} ${it.group_title}`,
      }));
      (runtimeConfigData.presets || []).forEach(p => items.push({
        title: `经营预设 · ${p.name}`,
        subtitle: p.description,
        action: `preset:${p.preset_id}`,
        keywords: `${p.badge} ${(p.highlights || []).join(" ")}`,
      }));
    }
    return items;
  }

  function openCmdK() {
    if (document.getElementById("drawer-bg")?.classList.contains("open")) closeDrawer();
    cmdkReturnFocus = document.activeElement;
    document.getElementById("cmdk-overlay").classList.add("open");
    const input = document.getElementById("cmdk-input");
    input.value = "";
    cmdkActiveIndex = 0;
    renderCmdK("");
    input.focus();
  }
  function closeCmdK() {
    document.getElementById("cmdk-overlay").classList.remove("open");
    if (cmdkReturnFocus?.isConnected) cmdkReturnFocus.focus();
    cmdkReturnFocus = null;
  }

  function renderCmdK(query) {
    const q = (query || "").trim().toLowerCase();
    const all = buildCmdKItems();
    cmdkFiltered = !q ? all.slice(0, 12) : all.filter(x => `${x.title} ${x.subtitle} ${x.keywords}`.toLowerCase().includes(q)).slice(0, 12);
    cmdkActiveIndex = Math.min(cmdkActiveIndex, Math.max(0, cmdkFiltered.length - 1));
    document.getElementById("cmdk-results").innerHTML = cmdkFiltered.map((x, i) => `
      <div class="cmdk-item ${i === cmdkActiveIndex ? "active" : ""}" role="option" aria-selected="${i === cmdkActiveIndex}" onclick="activateCmdK(${i})">
        <div style="font-weight:650;">${escapeHtml(x.title)}</div>
        <div style="font-size:12px;color:var(--ink-muted);margin-top:2px;">${escapeHtml(x.subtitle || "")}</div>
      </div>`).join("") || '<div class="cmdk-item">无匹配结果</div>';
  }

  function activateCmdK(index) {
    const item = cmdkFiltered[index];
    if (!item) return;
    closeCmdK();
    runCmdKAction(item.action);
  }

  function activateSub01(tab) {
    switchView("brief");
    const order = ["overview", "trigger", "causal"];
    const btn = document.querySelectorAll("#sub-01-seg .seg-item")[order.indexOf(tab)];
    if (typeof switchSub01 === "function") switchSub01(tab, btn);
  }
  function activateSub02(tab) {
    switchView("tickets");
    const order = ["g0g8", "t6", "preflight", "actionlog", "amazonppc", "defense", "brandguard"];
    const btn = document.querySelectorAll("#sub-02-seg .seg-item")[order.indexOf(tab)];
    if (typeof switchSub02 === "function") switchSub02(tab, btn);
  }
  function activateSub04(tab) {
    switchView("planner");
    const order = ["slots", "budget", "tcpl", "skuhealth", "creators", "competitorAff"];
    const btn = document.querySelectorAll("#sub-04-seg .seg-item")[order.indexOf(tab)];
    if (typeof switchSub04 === "function") switchSub04(tab, btn);
  }
  function activateSub03(tab) {
    switchView("category");
    const order = ["matrix", "velocity", "pool", "content", "compliance", "radar", "voc"];
    const btn = document.querySelectorAll("#sub-03-seg .seg-item")[order.indexOf(tab)];
    if (typeof switchSub03 === "function") switchSub03(tab, btn);
  }

  function activateSub05(tab) {
    switchView("config");
    const order = ["params", "datahub"];
    const btn = document.querySelectorAll("#sub-05-seg .seg-item")[order.indexOf(tab)];
    if (typeof switchSub05 === "function") switchSub05(tab, btn);
  }

  function runCmdKAction(action) {
    const [kind, value] = action.split(/:(.+)/);
    if (kind === "view") switchView(value);
    else if (kind === "sub01") activateSub01(value);
    else if (kind === "sub02") activateSub02(value);
    else if (kind === "sub03") activateSub03(value);
    else if (kind === "sub04") activateSub04(value);
    else if (kind === "sub05") activateSub05(value);
    else if (kind === "sku") {
      switchView("planner");
      const sel = document.getElementById("sel-sku");
      if (sel) { sel.value = value; refreshLeftBrain(); }
    } else if (kind === "param") {
      switchView("config");
      activateSub05("params");
      activeConfigGroup = "ALL";
      document.querySelectorAll("#cfg-group-seg .seg-item").forEach((b, i) => b.classList.toggle("active", i === 0));
      setTimeout(() => {
        const search = document.getElementById("cfg-search");
        if (search) { search.value = value; renderConfigCards(); }
        const card = [...document.querySelectorAll(".spec-card")].find(x => x.textContent.includes(value));
        card?.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 60);
    } else if (kind === "preset") {
      switchView("config");
      activateSub05("params");
      setTimeout(() => document.getElementById("presets-grid")?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
    } else if (kind === "action" && value === "open_tools") window.location.href = "/tools";
    else if (kind === "action" && value === "copy_skill") copySkillMountCommand();
    else if (kind === "action" && value === "export_report") exportWeeklySnapshot(false);
    else if (kind === "action" && value === "upload_meta") {
      switchView("brief");
      setTimeout(() => document.querySelector('input[type="file"][accept=".csv"]')?.click(), 80);
    }
    else if (kind === "action" && value === "upload_t6") {
      activateSub02("t6");
      setTimeout(() => document.getElementById("t6-file")?.click(), 80);
    }
    else if (kind === "action" && value === "upload_amazon_ppc") {
      activateSub02("amazonppc");
      setTimeout(() => document.getElementById("amz-file")?.click(), 80);
    }
    else if (kind === "action" && value === "upload_creator") {
      activateSub04("creators");
      setTimeout(() => document.getElementById("creator-file")?.click(), 80);
    }
    else if (kind === "action" && value === "upload_sku_health") {
      activateSub04("skuhealth");
      setTimeout(() => document.getElementById("sku-file")?.click(), 80);
    }
    else if (kind === "action" && value === "export_action_logs") window.open("/api/v4/action-logs/export-csv?workspace=" + encodeURIComponent(typeof workspaceSlot !== "undefined" ? workspaceSlot : "na_main"));
    else if (kind === "action" && value === "generate_listing") {
      activateSub03("content");
      setTimeout(() => { if (typeof generateTrustContentPackUI === "function") generateTrustContentPackUI(); }, 120);
    }
  }

  document.addEventListener("keydown", e => {
    const overlay = document.getElementById("cmdk-overlay");
    const open = overlay?.classList.contains("open");
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      open ? closeCmdK() : openCmdK();
      return;
    }
    if (!open) return;
    if (e.key === "Tab") { trapDialogKey(e, overlay.querySelector(".cmdk-panel"), closeCmdK); return; }
    if (e.key === "Escape") { e.preventDefault(); closeCmdK(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); cmdkActiveIndex = Math.min(cmdkActiveIndex + 1, cmdkFiltered.length - 1); renderCmdK(document.getElementById("cmdk-input").value); }
    else if (e.key === "ArrowUp") { e.preventDefault(); cmdkActiveIndex = Math.max(cmdkActiveIndex - 1, 0); renderCmdK(document.getElementById("cmdk-input").value); }
    else if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); activateCmdK(cmdkActiveIndex); }
  });
  document.addEventListener("input", e => {
    if (e.target && e.target.id === "cmdk-input") {
      cmdkActiveIndex = 0;
      renderCmdK(e.target.value);
    }
  });
