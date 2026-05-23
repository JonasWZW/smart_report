const appState = {
  currentPage: "capability",
  capabilityTab: "built_in",
  currentBuiltInAbility: "attack_analysis",
  resultTab: "combined",
  resultMode: "combined",
  currentDataAbility: "security_ops_brief",
  currentChartAbility: "line",
  currentDerivedAbility: "recipe_attack_trend_mgmt_v1",
  selectedChartType: "line",
  currentOutlineId: "monthly_ops",
  currentChapterIndex: 1,
  toastTimer: null,
};

const atomicCapabilities = [
  {
    id: "attack_analysis",
    tag: "MCP 数据域",
    title: "攻击分析域",
    desc: "攻击事件、攻击趋势、攻击源、受攻击资产、攻击类型和地域分布数据获取能力。",
    scenes: ["攻击态势分析", "被攻击资产排行", "攻击来源研判", "攻击类型分布"],
    fields: ["get_attack_trend", "get_top_attack_sources", "get_top_attacked_assets", "get_attack_type_distribution", "get_geo_attack_distribution", "search_attack_events"],
    prompts: ["获取最近7天被攻击最多的Top5资产", "查询最近14天攻击事件趋势", "分析主要攻击来源国家和攻击类型"],
    shapes: ["独立 MCP server", "6 个 tools", "统一 DataFrame 返回"],
    requiredParams: ["days", "top_n", "severity", "limit"],
    runtime: ["绑定 attack_analysis domain agent", "适合生成攻击态势数据块", "可作为后续资产风险查询的前置依赖"],
  },
  {
    id: "asset_risk",
    tag: "MCP 数据域",
    title: "资产风险域",
    desc: "资产画像、资产风险排行、外部暴露、关键资产清单和业务资产分布数据获取能力。",
    scenes: ["高风险资产识别", "资产画像补全", "外网暴露面分析", "业务系统资产分布"],
    fields: ["get_asset_risk_ranking", "get_asset_profile", "get_external_exposure_summary", "get_critical_asset_inventory", "get_asset_risk_trend", "get_asset_business_distribution"],
    prompts: ["查询当前高风险资产Top10", "基于被攻击资产查询资产风险画像", "分析外网暴露资产风险"],
    shapes: ["独立 MCP server", "6 个 tools", "统一 DataFrame 返回"],
    requiredParams: ["asset_id", "top_n", "department", "days"],
    runtime: ["绑定 asset_risk domain agent", "常依赖攻击域输出的 asset_id", "适合生成资产风险数据块"],
  },
  {
    id: "vulnerability_management",
    tag: "MCP 数据域",
    title: "漏洞管理域",
    desc: "漏洞概览、漏洞等级分布、漏洞风险资产、修复状态、可利用漏洞和漏洞趋势数据获取能力。",
    scenes: ["漏洞治理报告", "高危漏洞排行", "修复 SLA 分析", "可利用漏洞排查"],
    fields: ["get_vulnerability_summary", "get_vulnerability_severity_distribution", "get_top_vulnerable_assets", "get_patch_status_summary", "list_exploitable_vulnerabilities", "get_vulnerability_trend"],
    prompts: ["获取当前高危漏洞Top10", "查询漏洞修复状态汇总", "分析可利用漏洞是否影响高风险资产"],
    shapes: ["独立 MCP server", "6 个 tools", "统一 DataFrame 返回"],
    requiredParams: ["top_n", "limit", "days"],
    runtime: ["绑定 vulnerability_management domain agent", "常与资产风险域联动", "适合生成漏洞治理数据块"],
  },
  {
    id: "alert_response",
    tag: "MCP 数据域",
    title: "告警响应域",
    desc: "告警概览、告警趋势、告警状态、告警规则排行、未处理告警和事件响应指标数据获取能力。",
    scenes: ["告警运营分析", "未处理告警排查", "规则触发排行", "事件响应效率评估"],
    fields: ["get_alert_summary", "get_alert_trend", "get_alert_status_distribution", "get_top_alert_rules", "get_unhandled_alerts", "get_incident_response_metrics"],
    prompts: ["查询最近7天未处理高危告警", "分析最近30天告警趋势", "统计事件响应平均时长"],
    shapes: ["独立 MCP server", "6 个 tools", "统一 DataFrame 返回"],
    requiredParams: ["days", "top_n", "limit", "severity"],
    runtime: ["绑定 alert_response domain agent", "适合生成运营处置数据块", "可与攻击域趋势做关联分析"],
  },
  {
    id: "compliance_posture",
    tag: "MCP 数据域",
    title: "合规态势域",
    desc: "安全评分、基线检查、策略违规、部门风险、合规差距和安全 KPI 数据获取能力。",
    scenes: ["合规态势汇总", "基线失败项分析", "部门风险排行", "安全 KPI 复盘"],
    fields: ["get_security_score", "get_baseline_check_summary", "get_policy_violation_trend", "get_department_risk_ranking", "get_compliance_gap_details", "get_security_kpi_summary"],
    prompts: ["查询当前安全评分和分项评分", "获取基线检查失败项", "分析最近30天策略违规趋势"],
    shapes: ["独立 MCP server", "6 个 tools", "统一 DataFrame 返回"],
    requiredParams: ["days", "top_n", "limit"],
    runtime: ["绑定 compliance_posture domain agent", "适合生成合规章节数据块", "可作为管理层综合结论依据"],
  },
  {
    id: "chart_rendering",
    tag: "渲染能力",
    title: "图形渲染能力",
    desc: "根据 DataFrame 和图表意图生成图表规格，后续可由前端或后端统一渲染成图片。",
    scenes: ["攻击趋势图", "漏洞等级占比", "Top资产排行", "告警状态分布", "报告图片素材"],
    fields: ["render_line_chart", "render_bar_chart", "render_pie_chart", "render_table", "render_kpi_cards"],
    prompts: ["把攻击趋势渲染成折线图", "把漏洞等级分布渲染成饼图", "把Top资产风险排行渲染成柱状图"],
    shapes: ["输入 DataFrame", "输出 ChartSpec / ECharts option", "可后端渲染为图片"],
    requiredParams: ["chart_type", "title", "x_field", "y_field", "series", "dataframe_ref"],
    runtime: ["不负责取数", "只处理展示规格", "支持 line / bar / pie / table / kpi"],
  },
];

const derivedAbilityCategories = [
  { id: "query_template", title: "查询模板", copy: "稳定复用某个 domain 或 tool 的参数组合。" },
  { id: "analysis_recipe", title: "分析流程", copy: "复用 plan + 依赖关系 + 分析口径。" },
  { id: "report_block", title: "报表数据块", copy: "可直接进入大纲章节的一次性数据块生成流程。" },
];

const workbenchResults = {
  attack_trend: {
    title: "4 月攻击趋势概览",
    chartType: "line",
    insight:
      "4 月中旬出现一次明显攻击高峰，峰值较月均水平高出约 38%，后段整体回落但仍高于月初基线。",
    summary: [
      ["总攻击事件", "12,480"],
      ["峰值日期", "04-16"],
      ["峰值事件量", "1,620"],
    ],
    data: [
      { date: "04-01", attacks: 320, severity: "中" },
      { date: "04-08", attacks: 510, severity: "高" },
      { date: "04-16", attacks: 1620, severity: "高" },
      { date: "04-22", attacks: 940, severity: "中" },
      { date: "04-28", attacks: 760, severity: "中" },
    ],
    analyses: [
      "攻击量在 4 月第二周后快速上升，说明该阶段出现了集中触发事件或外部扫描活动。",
      "峰值之后虽有回落，但月末水平仍未恢复到月初，建议在趋势章节后补充来源分布和重点资产章节。",
    ],
  },
  vuln_stats: {
    title: "高危漏洞风险分布",
    chartType: "bar",
    insight: "高危漏洞主要集中在 3 台核心暴露资产，其中一台资产占全部高危漏洞的 31%。",
    summary: [
      ["高危漏洞总数", "146"],
      ["重点资产", "DMZ-WEB-03"],
      ["待整改占比", "62%"],
    ],
    data: [
      { asset: "DMZ-WEB-03", count: 45, owner: "外网区" },
      { asset: "API-GW-02", count: 34, owner: "应用区" },
      { asset: "MAIL-EDGE-01", count: 26, owner: "邮件区" },
      { asset: "OA-PORTAL-01", count: 18, owner: "办公区" },
    ],
    analyses: [
      "风险聚集明显，优先整改前三台资产可以快速压低总体高危漏洞存量。",
      "建议在报告中增加整改优先级说明，避免只有统计没有行动建议。",
    ],
  },
  source_topn: {
    title: "攻击来源 Top 排名",
    chartType: "bar",
    insight: "攻击来源集中度较高，前 3 位来源合计占比 57%，具备明显批量扫描特征。",
    summary: [
      ["来源 IP 数", "280"],
      ["Top 3 占比", "57%"],
      ["主要来源地域", "东亚 / 北美"],
    ],
    data: [
      { source: "198.18.2.14", count: 420, region: "US" },
      { source: "61.11.92.7", count: 386, region: "CN" },
      { source: "203.0.113.28", count: 341, region: "SG" },
      { source: "185.22.91.4", count: 214, region: "NL" },
    ],
    analyses: [
      "攻击来源的集中度说明当前面临的是持续型来源，而非完全分散的随机噪声。",
      "若该章节进入月报，建议与攻击趋势章节搭配，形成时间与来源的双视角解释。",
    ],
  },
};

const workbenchScenarios = {
  security_ops_brief: {
    title: "最近7天重点攻击资产风险分析",
    input: "查询最近7天被攻击最多的Top5设备，然后基于这些资产查询资产风险和未修复高危漏洞，最后给出处置优先级建议。",
    domains: ["attack_analysis", "asset_risk", "vulnerability_management"],
    refinedIntent: "按攻击域先获取被攻击资产，再把资产结果传给资产风险域和漏洞管理域，最终输出风险判断与处置建议。",
    finalAnswer:
      "最近7天攻击集中在 portal-web-01、open-api-gateway 和 mail-edge-01，其中 portal-web-01 同时具备高攻击量、高风险评分和未修复高危漏洞，应作为第一优先级处置对象。",
    analysis: [
      "攻击域返回 Top5 被攻击资产，其中 portal-web-01 攻击次数 360 次，open-api-gateway 攻击次数 329 次。",
      "资产风险域显示 portal-web-01 风险评分 92，外网暴露 4 个端口，业务重要性为 high。",
      "漏洞管理域显示 portal-web-01 存在 8 个未修复高危漏洞，open-api-gateway 存在 6 个未修复高危漏洞。",
      "建议先收敛 portal-web-01 的外网暴露面并修复可利用高危漏洞，再处理 open-api-gateway 和 mail-edge-01。"
    ],
    planSteps: [
      {
        id: "step_1",
        phase: "plan",
        status: "success",
        domain: "attack_analysis",
        objective: "获取最近7天被攻击最多的Top5资产。",
        dependsOn: [],
        tool: "get_top_attacked_assets",
        arguments: { days: 7, top_n: 5 },
        resultSummary: "返回 5 行被攻击资产排行，Top1 为 portal-web-01，攻击次数 360。",
        dataframe: {
          columns: ["asset_id", "asset_name", "attack_count", "blocked_count"],
          rows: [
            ["asset-web-001", "portal-web-01", 360, 294],
            ["asset-api-002", "open-api-gateway", 329, 266],
            ["asset-mail-003", "mail-edge-01", 241, 198],
            ["asset-vpn-004", "vpn-gateway-01", 218, 176],
            ["asset-db-005", "core-db-proxy", 196, 160],
          ],
        },
      },
      {
        id: "step_2",
        phase: "execute",
        status: "success",
        domain: "asset_risk",
        objective: "基于 step_1 的资产结果查询资产风险画像。",
        dependsOn: ["step_1"],
        tool: "get_asset_risk_ranking",
        arguments: { top_n: 5, department: "all" },
        resultSummary: "返回 5 行资产风险排行，portal-web-01 风险评分 92，业务重要性 high。",
        dataframe: {
          columns: ["asset_id", "asset_name", "risk_score", "exposure_count", "business_criticality"],
          rows: [
            ["asset-web-001", "portal-web-01", 92, 4, "high"],
            ["asset-api-002", "open-api-gateway", 88, 3, "high"],
            ["asset-mail-003", "mail-edge-01", 82, 2, "medium"],
            ["asset-vpn-004", "vpn-gateway-01", 79, 2, "high"],
            ["asset-db-005", "core-db-proxy", 73, 1, "high"],
          ],
        },
      },
      {
        id: "step_3",
        phase: "execute",
        status: "success",
        domain: "vulnerability_management",
        objective: "查询 Top 被攻击资产关联的未修复高危漏洞。",
        dependsOn: ["step_1", "step_2"],
        tool: "get_top_vulnerable_assets",
        arguments: { top_n: 5 },
        resultSummary: "返回 5 行漏洞风险资产，portal-web-01 未修复高危漏洞 8 个。",
        dataframe: {
          columns: ["asset_id", "asset_name", "critical_vuln_count", "high_vuln_count", "patch_status"],
          rows: [
            ["asset-web-001", "portal-web-01", 3, 8, "overdue"],
            ["asset-api-002", "open-api-gateway", 2, 6, "pending"],
            ["asset-mail-003", "mail-edge-01", 1, 5, "pending"],
            ["asset-vpn-004", "vpn-gateway-01", 1, 4, "in_progress"],
            ["asset-db-005", "core-db-proxy", 0, 3, "in_progress"],
          ],
        },
      },
      {
        id: "step_4",
        phase: "render",
        status: "success",
        domain: "chart_rendering",
        objective: "根据已获取的数据生成图表展示规格。",
        dependsOn: ["step_1", "step_2", "step_3"],
        tool: "render_bar_chart / render_pie_chart / render_line_chart",
        arguments: { chart_types: ["bar", "pie", "line"], dataframe_refs: ["step_1", "step_2", "step_3"] },
        resultSummary: "已生成 3 个图表素材：被攻击资产Top柱图、资产风险评分折线图、漏洞修复状态饼图。",
        dataframe: null,
      },
      {
        id: "step_5",
        phase: "re_plan",
        status: "success",
        domain: "plan_graph",
        objective: "判断计划队列已完成，进入最终分析节点。",
        dependsOn: ["step_1", "step_2", "step_3", "step_4"],
        tool: "analyze_node",
        arguments: { need_analysis: true },
        resultSummary: "根据攻击、资产风险、漏洞数据和图表素材生成最终分析与处置建议。",
        dataframe: null,
      },
    ],
    chartArtifacts: [
      {
        title: "被攻击资产 Top5",
        type: "bar",
        summary: "portal-web-01 和 open-api-gateway 是最主要的被攻击目标。",
        data: [
          { label: "portal-web-01", value: 360 },
          { label: "open-api-gateway", value: 329 },
          { label: "mail-edge-01", value: 241 },
          { label: "vpn-gateway-01", value: 218 },
          { label: "core-db-proxy", value: 196 },
        ],
      },
      {
        title: "资产风险评分",
        type: "line",
        summary: "Top 被攻击资产整体风险评分偏高，前两项超过 85。",
        data: [
          { label: "portal-web-01", value: 92 },
          { label: "open-api-gateway", value: 88 },
          { label: "mail-edge-01", value: 82 },
          { label: "vpn-gateway-01", value: 79 },
          { label: "core-db-proxy", value: 73 },
        ],
      },
      {
        title: "漏洞修复状态",
        type: "pie",
        summary: "未修复和超期漏洞占比偏高，需要优先治理。",
        data: [
          { label: "overdue", value: 11 },
          { label: "pending", value: 13 },
          { label: "in_progress", value: 7 },
        ],
      },
    ],
  },
};

const savedResults = [
  {
    id: "recipe_attack_trend_mgmt_v1",
    title: "攻击趋势管理层 Recipe",
    meta: "content_unit / Recipe v1",
    category: "报表数据块",
    abilityId: "attack_trend",
    recipeType: "content_unit",
    refinedIntent: "查询本月攻击趋势，输出折线图和管理层摘要",
    usedCapabilities: ["attack_analysis", "get_attack_trend", "analyze_node"],
  },
  {
    id: "recipe_vuln_chart_v2",
    title: "漏洞分布图表 Recipe",
    meta: "chart_template / Recipe v2",
    category: "查询模板",
    abilityId: "vuln_stats",
    recipeType: "chart_template",
    refinedIntent: "展示高危漏洞风险分布，突出前三资产",
    usedCapabilities: ["vulnerability_management", "get_top_vulnerable_assets"],
  },
  {
    id: "recipe_source_topn_query_v1",
    title: "攻击源排行查询 Recipe",
    meta: "query_template / Recipe v1",
    category: "分析流程",
    abilityId: "source_topn",
    recipeType: "query_template",
    refinedIntent: "查询近7天 Top 攻击源并保留地域维度",
    usedCapabilities: ["attack_analysis", "get_top_attack_sources"],
  },
];

const outlines = [
  {
    id: "monthly_ops",
    title: "月度安全运营报告",
    status: "可执行",
    audience: "管理层 / 安全运营负责人",
    reportGoal: "把一个周期内的攻击态势、资产风险、漏洞治理、告警响应和合规状态组织成可交付报告。",
    chapters: [
      {
        title: "总体概览",
        goal: "汇总本月攻击、告警、漏洞和合规总体情况",
        contentRequire: "获取最近30天攻击总量、告警总量、高危漏洞数量、安全评分，形成管理层可读的总体态势概览。",
        executionMode: "one_shot_preferred",
        domainRefs: ["attack_analysis", "alert_response", "vulnerability_management", "compliance_posture"],
        oneShotRefs: ["攻击趋势管理层 Recipe"],
        dataBlocks: [
          { id: "block_attack_kpi", domain: "attack_analysis", objective: "获取攻击趋势和攻击总量。", dependsOn: [] },
          { id: "block_alert_kpi", domain: "alert_response", objective: "获取告警概览和未处理告警数量。", dependsOn: [] },
          { id: "block_security_score", domain: "compliance_posture", objective: "获取整体安全评分和分项评分。", dependsOn: [] },
        ],
        renderPlan: "KPI 卡片 + 一段管理层摘要",
        requirements: ["管理层汇报", "带结论", "字数 120 以内"],
      },
      {
        title: "攻击趋势分析",
        goal: "展示时间趋势、峰值和波动原因",
        contentRequire: "获取最近30天攻击事件趋势、Top攻击源和攻击类型分布，解释攻击波动和峰值原因。",
        executionMode: "one_shot_preferred",
        domainRefs: ["attack_analysis"],
        oneShotRefs: ["攻击趋势管理层 Recipe", "攻击源排行查询 Recipe"],
        dataBlocks: [
          { id: "block_attack_trend", domain: "attack_analysis", objective: "获取攻击事件趋势。", dependsOn: [] },
          { id: "block_attack_sources", domain: "attack_analysis", objective: "获取攻击源Top排行。", dependsOn: ["block_attack_trend"] },
          { id: "block_attack_types", domain: "attack_analysis", objective: "获取攻击类型分布。", dependsOn: ["block_attack_trend"] },
        ],
        renderPlan: "趋势图 + Top来源表 + 攻击类型分布图",
        requirements: ["折线图优先", "突出峰值", "需管理层总结"],
      },
      {
        title: "高危漏洞情况",
        goal: "展示高危漏洞分布和整改压力",
        contentRequire: "获取漏洞等级分布、漏洞风险资产排行和修复状态，判断漏洞治理压力与超期风险。",
        executionMode: "domain_agent",
        domainRefs: ["vulnerability_management", "asset_risk"],
        oneShotRefs: ["漏洞分布图表 Recipe"],
        dataBlocks: [
          { id: "block_vuln_distribution", domain: "vulnerability_management", objective: "获取漏洞等级分布。", dependsOn: [] },
          { id: "block_top_vuln_assets", domain: "vulnerability_management", objective: "获取漏洞风险资产排行。", dependsOn: [] },
          { id: "block_asset_risk_join", domain: "asset_risk", objective: "补充漏洞风险资产的资产风险画像。", dependsOn: ["block_top_vuln_assets"] },
        ],
        renderPlan: "等级分布图 + Top资产柱图 + 修复状态摘要",
        requirements: ["柱图优先", "强调前三资产", "允许空数据兜底"],
      },
      {
        title: "重点资产风险",
        goal: "关联核心资产风险和关注建议",
        contentRequire: "基于被攻击资产和高风险资产，关联外部暴露、风险评分和未修复漏洞，输出处置优先级。",
        executionMode: "domain_agent",
        domainRefs: ["attack_analysis", "asset_risk", "vulnerability_management"],
        oneShotRefs: ["最近7天重点攻击资产风险分析 One-shot"],
        dataBlocks: [
          { id: "block_top_attacked_assets", domain: "attack_analysis", objective: "获取被攻击最多的Top资产。", dependsOn: [] },
          { id: "block_asset_profiles", domain: "asset_risk", objective: "基于Top资产查询风险画像。", dependsOn: ["block_top_attacked_assets"] },
          { id: "block_related_vulns", domain: "vulnerability_management", objective: "查询这些资产关联的高危漏洞。", dependsOn: ["block_asset_profiles"] },
        ],
        renderPlan: "风险优先级表 + Top资产柱图 + 处置建议",
        requirements: ["TopN 对比", "建议项必须保留"],
      },
      {
        title: "结论与建议",
        goal: "产出行动建议和后续关注重点",
        contentRequire: "汇总前面章节的关键发现，生成最终风险判断、整改优先级和后续运营关注点。",
        executionMode: "reduce_only",
        domainRefs: [],
        oneShotRefs: [],
        dataBlocks: [
          { id: "block_final_reduce", domain: "report_generation", objective: "汇总前置章节摘要并生成最终结论。", dependsOn: ["所有前置章节"] },
        ],
        renderPlan: "结论段落 + 建议清单",
        requirements: ["正式语气", "结论导向", "适合领导汇报"],
      },
    ],
  },
  {
    id: "customer_delivery",
    title: "客户交付版漏洞分析报告",
    status: "部分配置",
    audience: "客户安全负责人",
    reportGoal: "交付漏洞治理现状、影响资产和整改建议。",
    chapters: [
      {
        title: "项目说明",
        goal: "交代检测范围、周期和结论摘要",
        contentRequire: "说明本次检测周期、资产范围、总体漏洞数量和主要风险结论。",
        executionMode: "one_shot_preferred",
        domainRefs: ["vulnerability_management"],
        oneShotRefs: ["漏洞分布图表 Recipe"],
        dataBlocks: [
          { id: "block_vuln_summary", domain: "vulnerability_management", objective: "获取漏洞概览指标。", dependsOn: [] },
        ],
        renderPlan: "项目说明段落 + 总览指标",
        requirements: ["客户交付", "带封面摘要"],
      },
      {
        title: "漏洞趋势",
        goal: "展示风险演进情况",
        contentRequire: "获取新增漏洞和修复漏洞趋势，判断漏洞存量是否下降。",
        executionMode: "domain_agent",
        domainRefs: ["vulnerability_management"],
        oneShotRefs: [],
        dataBlocks: [
          { id: "block_vuln_trend", domain: "vulnerability_management", objective: "获取漏洞新增和修复趋势。", dependsOn: [] },
        ],
        renderPlan: "趋势图 + 客户视角说明",
        requirements: ["折线图", "客户视角"],
      },
    ],
  },
  {
    id: "weekly_shift",
    title: "值班周报",
    status: "可执行",
    audience: "值班人员 / 安全运营团队",
    reportGoal: "快速复盘本周攻击、告警和重点事件处置情况。",
    chapters: [
      {
        title: "本周攻击概览",
        goal: "说明本周攻击量和异常情况",
        contentRequire: "获取最近7天攻击趋势和攻击类型分布，说明是否存在异常峰值。",
        executionMode: "one_shot_preferred",
        domainRefs: ["attack_analysis"],
        oneShotRefs: ["攻击趋势管理层 Recipe"],
        dataBlocks: [
          { id: "block_week_attack_trend", domain: "attack_analysis", objective: "获取本周攻击趋势。", dependsOn: [] },
          { id: "block_week_attack_types", domain: "attack_analysis", objective: "获取本周攻击类型分布。", dependsOn: ["block_week_attack_trend"] },
        ],
        renderPlan: "趋势图 + 值班摘要",
        requirements: ["简洁", "值班总结"],
      },
      {
        title: "重点事件回顾",
        goal: "列出重点告警和处置结果",
        contentRequire: "获取未处理高危告警和事件响应指标，列出需要交接的重点事项。",
        executionMode: "domain_agent",
        domainRefs: ["alert_response"],
        oneShotRefs: [],
        dataBlocks: [
          { id: "block_unhandled_alerts", domain: "alert_response", objective: "获取未处理高危告警。", dependsOn: [] },
          { id: "block_response_metrics", domain: "alert_response", objective: "获取事件响应效率指标。", dependsOn: [] },
        ],
        renderPlan: "重点事件表 + 交接提醒",
        requirements: ["表格优先"],
      },
    ],
  },
];

const reportStages = [
  { label: "预检查", state: "done", copy: "已校验章节要求、能力域覆盖、One-shot 可重放性和参数完整性。" },
  { label: "改写章节要求", state: "done", copy: "已把章节要求改写成可执行的数据块任务。" },
  { label: "生成数据块计划", state: "done", copy: "已生成逐章数据块计划，并标注依赖关系。" },
  { label: "调用能力域", state: "done", copy: "已按能力域调用 MCP tools 获取结构化数据。" },
  { label: "生成章节分析", state: "live", copy: "正在基于数据块结果生成章节分析和建议。" },
  { label: "生成图表素材", state: "todo", copy: "等待分析完成后生成图表、表格和章节素材。" },
  { label: "组装报告", state: "todo", copy: "最终阶段统一组装封面、目录、章节和导出对象。" },
];

const reportChapterStates = [
  { name: "总体概览", state: "已完成", note: "3 个数据块完成，KPI 卡片和管理层摘要已就绪", domains: ["attack_analysis", "alert_response", "compliance_posture"], blocks: 3 },
  { name: "攻击趋势分析", state: "已完成", note: "攻击趋势、Top来源和攻击类型已完成分析", domains: ["attack_analysis"], blocks: 3 },
  { name: "高危漏洞情况", state: "已完成", note: "漏洞分布、风险资产和修复状态已完成分析", domains: ["vulnerability_management", "asset_risk"], blocks: 3 },
  { name: "重点资产风险", state: "生成中", note: "正在关联被攻击资产、风险画像和高危漏洞", domains: ["attack_analysis", "asset_risk", "vulnerability_management"], blocks: 3 },
  { name: "结论与建议", state: "等待中", note: "等待前置章节摘要后统一 reduce", domains: ["report_generation"], blocks: 1 },
];

const dashboardComponents = [
  { title: "攻击趋势折线卡", type: "dashboard_component", tone: "趋势" },
  { title: "漏洞高危排行卡", type: "dashboard_component", tone: "TopN" },
  { title: "管理层摘要卡", type: "content_unit Recipe", tone: "总结" },
  { title: "来源地域分布卡", type: "chart_template Recipe", tone: "分布" },
];

const dashboardWidgets = [
  { title: "本月攻击趋势", type: "line", large: true },
  { title: "高危漏洞 Top 资产", type: "bar" },
  { title: "管理层一句话摘要", type: "text" },
  { title: "告警处置 KPI", type: "kpi" },
];

function qs(selector) {
  return document.querySelector(selector);
}

function qsa(selector) {
  return Array.from(document.querySelectorAll(selector));
}

function showToast(message) {
  const toast = qs("#toast");
  clearTimeout(appState.toastTimer);
  toast.textContent = message;
  toast.classList.add("show");
  appState.toastTimer = setTimeout(() => toast.classList.remove("show"), 2200);
}

function setPage(pageId) {
  appState.currentPage = pageId;
  qsa(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.page === pageId));
  qsa(".page").forEach((page) => page.classList.toggle("active", page.id === `page-${pageId}`));
  const currentNav = qs(`.nav-item[data-page="${pageId}"] strong`);
  qs("#page-title").textContent = currentNav ? currentNav.textContent : "智能报表智能体";
}

function bindGlobalNav() {
  qsa(".nav-item").forEach((item) => {
    item.addEventListener("click", () => setPage(item.dataset.page));
  });

  qsa("[data-jump]").forEach((button) => {
    button.addEventListener("click", () => setPage(button.dataset.jump));
  });

  qsa("[data-copy-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      qs("#prompt-input").value = button.dataset.copyPrompt;
      setPage("studio");
      showToast("示例问法已带入调试工作台。");
    });
  });
}

function renderCapabilityPage() {
  const builtInItems = atomicCapabilities.map((item) => ({ ...item, sourceType: "atomic", registryType: "原子能力" }));
  const derivedItems = savedResults.map((item) => ({
    id: item.id,
    tag: item.category || "沉淀能力",
    title: item.title.replace(/ Recipe$/, ""),
    desc: item.refinedIntent,
    scenes: item.usedCapabilities,
    fields: [item.recipeType, item.meta, item.category || "未分类"],
    prompts: [item.refinedIntent, "可直接被章节引用", "可在新时间范围下重放"],
    shapes: ["已验证执行计划", "保留关键参数", "可作为 one-shot 示例"],
    requiredParams: ["用户需求", "时间范围", "业务上下文"],
    runtime: ["来源于调试工作台", "支持重放", "内部映射到 Recipe / One-shot"],
    sourceType: "recipe",
    registryType: "沉淀能力",
  }));
  const items = appState.capabilityTab === "built_in" ? builtInItems : derivedItems;
  const list = qs("#capability-list");
  const isBuiltInTab = appState.capabilityTab === "built_in";
  qs("#capability-list-title").textContent = isBuiltInTab ? "原子能力清单" : "沉淀能力清单";

  list.innerHTML = items
    .map(
      (item) => `
        <article class="cap-card ${item.id === (isBuiltInTab ? appState.currentBuiltInAbility : appState.currentDerivedAbility) ? "active" : ""}">
          <button type="button" data-cap-item="${item.id}">
            <div class="cap-card-title">
              <strong>${item.title}</strong>
              <span class="status-pill status-pill-soft">${item.tag}</span>
            </div>
            <p>${item.desc}</p>
            <div class="compact-badges">
              <span class="tag">${item.registryType}</span>
              <span class="tag">${isBuiltInTab ? `${item.fields.length} 项能力` : item.category || item.recipeType}</span>
            </div>
          </button>
        </article>
      `
    )
    .join("");

  const selectedItem = items.find((item) => item.id === (isBuiltInTab ? appState.currentBuiltInAbility : appState.currentDerivedAbility))
    || items[0];
  if (!selectedItem) return;

  qs("#capability-detail-title").textContent = `${selectedItem.title}`;
  qs("#capability-detail-tag").textContent = selectedItem.tag;
  qs("#capability-detail-desc").textContent = selectedItem.desc;
  qs("#capability-detail-scenes").innerHTML = selectedItem.scenes.map((entry) => `<li>${entry}</li>`).join("");
  qs("#capability-detail-fields").innerHTML = selectedItem.fields.map((entry) => `<li>${entry}</li>`).join("");
  qs("#capability-detail-prompts").innerHTML = selectedItem.prompts
    .map((entry) => `<li>${entry}</li>`)
    .join("");
  qs("#capability-detail-shapes").innerHTML = selectedItem.shapes.map((entry) => `<li>${entry}</li>`).join("");
  qs("#capability-detail-required").innerHTML = selectedItem.requiredParams
    .map((entry) => `<li>${entry}</li>`)
    .join("");
  qs("#capability-detail-runtime").innerHTML = selectedItem.runtime.map((entry) => `<li>${entry}</li>`).join("");

  qsa("[data-cap-item]").forEach((button) => {
    button.addEventListener("click", () => {
      if (isBuiltInTab) {
        appState.currentBuiltInAbility = button.dataset.capItem;
      } else {
        appState.currentDerivedAbility = button.dataset.capItem;
      }
      renderCapabilityPage();
    });
  });
}

function bindCapabilityTabs() {
  qsa("[data-capability-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      appState.capabilityTab = button.dataset.capabilityTab;
      qsa("[data-capability-tab]").forEach((segment) =>
        segment.classList.toggle("active", segment.dataset.capabilityTab === appState.capabilityTab)
      );
      renderCapabilityPage();
    });
  });
}

function buildTraceSteps(mode = "combined") {
  const scenario = currentScenario();
  const isPlanOnly = mode === "plan";
  return [
    {
      title: "Planner 生成执行计划",
      state: "done",
      copy: `识别需要调用 ${scenario.domains.join("、")}，生成 ${scenario.planSteps.length} 个有序计划步骤。`,
      detail: {
        objective: scenario.refinedIntent,
        dependencies: "通过 depends_on 表达跨 domain 数据依赖。",
        result: scenario.planSteps.map((step) => `${step.id}: ${step.domain}`).join(" -> "),
      },
    },
    ...scenario.planSteps.map((step, index) => ({
      title: `${step.id} · ${step.domain}`,
      state: isPlanOnly ? "todo" : "done",
      copy: isPlanOnly ? `计划调用 ${step.tool}，等待执行。` : step.resultSummary,
      detail: {
        objective: step.objective,
        dependencies: step.dependsOn.length ? step.dependsOn.join(", ") : "无",
        tool: step.tool,
        arguments: JSON.stringify(step.arguments, null, 2),
        result: isPlanOnly ? "尚未执行。" : step.resultSummary,
      },
    })),
    {
      title: "Validator 校验结果",
      state: isPlanOnly ? "todo" : "done",
      copy: isPlanOnly ? "等待 executor 返回后校验。" : "MVP 默认校验通过，已确认每个步骤都有结构化结果。",
      detail: {
        objective: "检查步骤是否成功、是否存在 DataFrame、是否满足基础返回结构。",
        result: isPlanOnly ? "未校验。" : "全部通过。",
      },
    },
    {
      title: "Re-plan 决策",
      state: isPlanOnly ? "todo" : "done",
      copy: isPlanOnly ? "等待执行后判断继续、分析或中断。" : "计划队列已清空，need_analysis=true，进入 analyze_node。",
      detail: {
        objective: "根据 plan_queue、finished_steps、validation 判断下一步。",
        result: isPlanOnly ? "待判断。" : "next_action=analyze。",
      },
    },
    {
      title: "Analyze 生成结果",
      state: isPlanOnly ? "todo" : "live",
      copy: isPlanOnly ? "执行完成后再生成分析和建议。" : "已基于步骤摘要和 DataFrame 生成风险判断与处置建议。",
      detail: {
        objective: "只生成分析和建议，不承担图表展示。",
        result: isPlanOnly ? "待生成。" : scenario.finalAnswer,
      },
    },
  ];
}

function renderTraceStepDetail(step) {
  qs("#step-detail").innerHTML = `
    <article class="step-detail-card">
      <div class="chapter-title-row">
        <strong>${step.title}</strong>
        <span class="step-badge ${step.state === "done" ? "done" : step.state === "todo" ? "todo" : "live"}">
          ${step.state === "done" ? "完成" : step.state === "todo" ? "待执行" : "进行中"}
        </span>
      </div>
      <p>${step.copy}</p>
      <div class="kv-list">
        ${Object.entries(step.detail || {})
          .map(([key, value]) => `<div class="kv-row"><span>${key}</span><strong>${value}</strong></div>`)
          .join("")}
      </div>
    </article>
  `;
}

function renderAllStepSummary() {
  const steps = buildTraceSteps(appState.resultMode);
  qs("#step-detail").innerHTML = `
    <article class="step-detail-card">
      <div class="chapter-title-row">
        <strong>完整执行链路</strong>
        <span class="status-pill status-pill-soft">${steps.length} 步</span>
      </div>
      <div class="trace-list">
        ${steps
          .map(
            (step) => `
              <article class="trace-item">
                <h6>${step.title}</h6>
                <p>${step.copy}</p>
              </article>
            `
          )
          .join("")}
      </div>
    </article>
  `;
}

function renderExecutionSteps(mode = "combined") {
  const steps = buildTraceSteps(mode);
  const activeIndex = Math.max(0, steps.findIndex((step) => step.state === "live"));

  qs("#execution-steps").innerHTML = steps
    .map(
      (step, index) => `
        <article class="step-card plan-step-card ${index === activeIndex ? "active" : ""}">
          <button type="button" data-trace-step="${index}">
            <div class="step-card-head">
              <strong>${step.title}</strong>
              <span class="step-badge ${step.state === "done" ? "done" : step.state === "todo" ? "todo" : "live"}">
                ${step.state === "done" ? "完成" : step.state === "todo" ? "待执行" : "进行中"}
              </span>
            </div>
            <p>${step.copy}</p>
          </button>
        </article>
      `
    )
    .join("");

  qsa("[data-trace-step]").forEach((button) => {
    button.onclick = () => {
      const selectedIndex = Number(button.dataset.traceStep);
      qsa(".plan-step-card").forEach((card, index) => {
        card.classList.toggle("active", index === selectedIndex);
      });
      renderTraceStepDetail(steps[selectedIndex]);
    };
  });

  renderTraceStepDetail(steps[activeIndex]);
}

function renderLineChart(data) {
  const max = Math.max(...data.map((item) => item.value ?? item.attacks ?? item.count ?? 0));
  const min = Math.min(...data.map((item) => item.value ?? item.attacks ?? item.count ?? 0));
  const points = data.map((item, index) => {
    const value = item.value ?? item.attacks ?? item.count;
    const x = 10 + (index * 80) / Math.max(data.length - 1, 1);
    const ratio = (value - min) / Math.max(max - min, 1);
    const y = 78 - ratio * 58;
    return {
      x,
      y,
      label: item.label || item.date || item.asset || item.source,
      value,
    };
  });

  let markup = `<div class="line-chart">`;
  points.forEach((point, index) => {
    markup += `<span class="line-point" style="left:${point.x}%; top:${point.y}%"></span>`;
    markup += `<span class="line-label" style="left:${point.x}%">${point.label}</span>`;
    if (index < points.length - 1) {
      const next = points[index + 1];
      const dx = next.x - point.x;
      const dy = next.y - point.y;
      const width = Math.sqrt(dx * dx + dy * dy);
      const angle = (Math.atan2(dy, dx) * 180) / Math.PI;
      markup += `<span class="line-segment" style="left:${point.x}%; top:${point.y}%; width:${width}%; transform: rotate(${angle}deg)"></span>`;
    }
  });
  markup += `</div>`;
  return markup;
}

function renderBarChart(data) {
  const values = data.map((item) => item.value ?? item.count ?? item.attacks ?? 0);
  const max = Math.max(...values);
  return `
    <div class="bar-stack">
      ${data
        .map((item) => {
          const label = item.label || item.asset || item.source || item.date;
          const value = item.value ?? item.count ?? item.attacks ?? 0;
          return `
            <div class="bar-row">
              <strong>${label}</strong>
              <div class="bar-track"><div class="bar-fill" style="width:${(value / max) * 100}%"></div></div>
              <span>${value}</span>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

function renderPieChart(data) {
  const total = data.reduce((sum, item) => sum + (item.value ?? 0), 0);
  let cursor = 0;
  const colors = ["#176b87", "#f28b50", "#d4a84f", "#6aa68f", "#8aa1b5"];
  const gradient = data
    .map((item, index) => {
      const start = cursor;
      const end = cursor + ((item.value ?? 0) / Math.max(total, 1)) * 100;
      cursor = end;
      return `${colors[index % colors.length]} ${start}% ${end}%`;
    })
    .join(", ");
  return `
    <div class="pie-chart-wrap">
      <div class="pie-chart" style="background: conic-gradient(${gradient})"></div>
      <div class="pie-legend">
        ${data
          .map(
            (item, index) => `
              <div class="pie-legend-row">
                <span style="background:${colors[index % colors.length]}"></span>
                <strong>${item.label}</strong>
                <em>${item.value}</em>
              </div>
            `
          )
          .join("")}
      </div>
    </div>
  `;
}

function renderTable(data) {
  const columns = Object.keys(data[0] || {});
  return `
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>${columns.map((column) => `<th>${column}</th>`).join("")}</tr>
        </thead>
        <tbody>
          ${data
            .map(
              (row) => `
                <tr>
                  ${columns.map((column) => `<td>${row[column]}</td>`).join("")}
                </tr>
              `
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderDataFrame(dataframe) {
  if (!dataframe) {
    return `<div class="info-box">该步骤不直接返回 DataFrame，主要负责调度或分析。</div>`;
  }
  const columns = dataframe.columns || [];
  const rows = dataframe.rows || [];
  return `
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>${columns.map((column) => `<th>${column}</th>`).join("")}</tr>
        </thead>
        <tbody>
          ${rows
            .map(
              (row) => `
                <tr>
                  ${columns.map((_, index) => `<td>${row[index] ?? ""}</td>`).join("")}
                </tr>
              `
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

function chartMarkupForResult(result) {
  const chartType = appState.selectedChartType;
  if (chartType === "line") return renderLineChart(result.data);
  if (chartType === "bar") return renderBarChart(result.data);
  return renderTable(result.data);
}

function renderChartArtifact(artifact) {
  const content = artifact.type === "line"
    ? renderLineChart(artifact.data)
    : artifact.type === "pie"
      ? renderPieChart(artifact.data)
      : renderBarChart(artifact.data);
  return `
    <article class="chart-card chart-artifact-card">
      <div class="chapter-title-row">
        <h5>${artifact.title}</h5>
        <span class="tag">${artifact.type}</span>
      </div>
      <p>${artifact.summary}</p>
      <div class="chart-surface">${content}</div>
    </article>
  `;
}

function currentScenario() {
  return workbenchScenarios[appState.currentDataAbility] || workbenchScenarios.security_ops_brief;
}

function renderWorkbenchResults(mode = "combined") {
  appState.resultMode = mode;
  const scenario = currentScenario();
  const completedSteps = mode === "plan" ? [] : scenario.planSteps;
  const chartArtifacts = mode === "plan" ? [] : scenario.chartArtifacts || [];

  const combined = `
    <article class="combined-card">
      <div class="report-preview-header">
        <div>
          <h5>${mode === "plan" ? "计划草稿" : scenario.title}</h5>
          <p>${mode === "plan" ? scenario.refinedIntent : scenario.finalAnswer}</p>
        </div>
        <span class="status-pill status-pill-soft">${mode === "plan" ? "planned" : "finished"}</span>
      </div>
      <div class="compact-badges">
        ${scenario.domains.map((domain) => `<span class="tag">${domain}</span>`).join("")}
      </div>
      <ul class="summary-list">
        <li><span>执行计划</span><strong>${scenario.planSteps.length} 步</strong></li>
        <li><span>已调用能力域</span><strong>${mode === "plan" ? 0 : scenario.domains.length}</strong></li>
        <li><span>图表素材</span><strong>${chartArtifacts.length} 个</strong></li>
      </ul>
      ${chartArtifacts.length ? `<div class="chart-preview-strip">${chartArtifacts.slice(0, 2).map(renderChartArtifact).join("")}</div>` : ""}
    </article>
  `;

  qs("#result-combined").innerHTML = combined;
  qs("#result-data").innerHTML = completedSteps
    .filter((step) => step.dataframe)
    .map(
      (step) => `
        <article class="analysis-card">
          <h5>${step.id} · ${step.tool}</h5>
          <p>${step.resultSummary}</p>
          ${renderDataFrame(step.dataframe)}
        </article>
      `
    )
    .join("") || `<div class="info-box">当前只生成计划，尚未调用 MCP tools。</div>`;
  qs("#result-chart").innerHTML = chartArtifacts.length
    ? `<div class="chart-gallery">${chartArtifacts.map(renderChartArtifact).join("")}</div>`
    : `<div class="info-box">当前只生成计划，尚未执行图形渲染。</div>`;
  qs("#result-analysis").innerHTML = (mode === "plan" ? ["当前只生成计划，最终分析会在执行完成后生成。"] : scenario.analysis)
    .map((analysis) => `<article class="analysis-card"><p>${analysis}</p></article>`)
    .join("");

  qs("#result-status-copy").textContent =
    mode === "plan" ? "当前为计划草稿，可继续发送执行。" : "执行链路可沉淀为可重放 one-shot。";

  qs("#recipe-preview-card").innerHTML = `
    <h5>One-shot 草稿</h5>
    <p>保存后将记录用户原始需求、精炼意图、计划步骤、depends_on、domain 选择、关键 tool 参数和最终分析口径，后续相似需求可优先重放。</p>
    <div class="kv-list">
      <div class="kv-row"><span>沉淀类别</span><strong>分析流程</strong></div>
      <div class="kv-row"><span>涉及能力域</span><strong>${scenario.domains.join(" / ")}</strong></div>
      <div class="kv-row"><span>图表素材</span><strong>${chartArtifacts.length}</strong></div>
      <div class="kv-row"><span>计划步骤</span><strong>${scenario.planSteps.length}</strong></div>
    </div>
  `;

  renderExecutionSteps(mode);
}

function activateResultTab(tabId) {
  appState.resultTab = tabId;
  qsa("[data-result-tab]").forEach((segment) =>
    segment.classList.toggle("active", segment.dataset.resultTab === appState.resultTab)
  );
  qsa(".result-pane").forEach((pane) => pane.classList.toggle("active", pane.id === `result-${appState.resultTab}`));
}

function bindWorkbench() {
  qs("#studio-abilities").innerHTML = atomicCapabilities
    .map(
      (item) => `
        <article class="mini-card ${item.id === appState.currentBuiltInAbility ? "active" : ""}">
          <button type="button" data-studio-ability="${item.id}">
            <div class="mini-card-title">
              <strong>${item.title}</strong>
              <span class="status-pill status-pill-soft">${item.fields.length} 项</span>
            </div>
            <p>${item.desc}</p>
          </button>
        </article>
      `
    )
    .join("");

  qs("#studio-chart-choices").innerHTML = derivedAbilityCategories
    .map(
      (item) =>
        `<button class="choice-chip" type="button" data-recipe-category="${item.id}" title="${item.copy}">${item.title}</button>`
    )
    .join("");

  qs("#studio-saved-results").innerHTML = savedResults
    .map(
      (item) => `
        <article class="mini-card">
          <button type="button" data-load-saved="${item.id}">
            <div class="mini-card-title">
              <strong>${item.title}</strong>
              <span class="status-pill status-pill-soft">${item.category || item.recipeType}</span>
            </div>
            <p>${item.meta}</p>
          </button>
        </article>
      `
    )
    .join("");

  qsa("[data-studio-ability]").forEach((button) => {
    button.addEventListener("click", () => {
      appState.currentBuiltInAbility = button.dataset.studioAbility;
      bindWorkbench();
      renderWorkbenchResults(appState.resultMode);
      showToast("已切换关注的能力域，执行时仍由 Planner 决定是否调用。");
    });
  });

  qsa("[data-recipe-category]").forEach((button) => {
    button.addEventListener("click", () => {
      showToast(`沉淀类别选择为 ${button.textContent}。`);
    });
  });

  qsa("[data-load-saved]").forEach((button) => {
    button.addEventListener("click", () => {
      const saved = savedResults.find((item) => item.id === button.dataset.loadSaved);
      appState.currentDataAbility = "security_ops_brief";
      if (saved?.refinedIntent) {
        qs("#prompt-input").value = saved.refinedIntent;
      }
      bindWorkbench();
      renderWorkbenchResults("combined");
      showToast("已基于已保存 One-shot 继续调试。");
    });
  });

  qsa("[data-result-tab]").forEach((button) => {
    button.onclick = () => {
      activateResultTab(button.dataset.resultTab);
    };
  });

  qs("#run-workbench").onclick = () => {
    renderWorkbenchResults("combined");
    activateResultTab("combined");
    showToast("Mock 查询已完成，执行链路和最终结果已生成。");
  };

  qs("#data-only-workbench").onclick = () => {
    renderWorkbenchResults("plan");
    activateResultTab("chart");
    showToast("当前只生成执行计划，未调用 MCP tools。");
  };

  qs("#analysis-only-workbench").onclick = () => {
    renderWorkbenchResults("analysis");
    activateResultTab("analysis");
    showToast("已重跑最终分析和建议。");
  };

  qs("#reset-workbench").onclick = () => {
    qs("#prompt-input").value = "";
    showToast("输入已清空。");
  };

  qs("#swap-chart-btn").onclick = () => {
    renderAllStepSummary();
    showToast("已展示完整执行链路。");
  };

  qs("#make-formal-btn").onclick = () => {
    renderWorkbenchResults("analysis");
    showToast("已模拟重写分析建议。");
  };

  qs("#save-result-btn").onclick = () => {
    const scenario = currentScenario();
    savedResults.unshift({
      id: `one_shot_${Date.now()}`,
      title: `${scenario.title} One-shot`,
      meta: "analysis_recipe / 刚刚保存",
      category: "分析流程",
      abilityId: appState.currentDataAbility,
      recipeType: "analysis_recipe",
      refinedIntent: qs("#prompt-input").value || scenario.input,
      usedCapabilities: scenario.domains,
    });
    bindWorkbench();
    renderCapabilityPage();
    showToast("执行计划关键信息已沉淀为 One-shot，可用于后续重复调用。");
  };
}

function uniqueItems(items) {
  return Array.from(new Set(items.filter(Boolean)));
}

function getChapterDomains(chapter) {
  return chapter.domainRefs || chapter.capabilityRefs || [];
}

function getChapterOneShots(chapter) {
  return chapter.oneShotRefs || chapter.recipeRefs || [];
}

function getChapterDataBlocks(chapter) {
  return chapter.dataBlocks || [];
}

function getOutlineDomains(outline) {
  return uniqueItems(outline.chapters.flatMap((chapter) => getChapterDomains(chapter)));
}

function getOutlineOneShots(outline) {
  return uniqueItems(outline.chapters.flatMap((chapter) => getChapterOneShots(chapter)));
}

function getOutlineDataBlockCount(outline) {
  return outline.chapters.reduce((count, chapter) => count + getChapterDataBlocks(chapter).length, 0);
}

function renderDataBlockList(blocks) {
  if (!blocks.length) {
    return `<p class="muted-note">该章节不直接取数，主要依赖前置章节摘要。</p>`;
  }
  return blocks
    .map(
      (block) => `
        <article class="data-block-card">
          <div class="chapter-title-row">
            <strong>${block.id}</strong>
            <span class="tag">${block.domain}</span>
          </div>
          <p>${block.objective}</p>
          <small>depends_on: ${block.dependsOn.length ? block.dependsOn.join(", ") : "无"}</small>
        </article>
      `
    )
    .join("");
}

function renderOutlinePage() {
  const outline = outlines.find((item) => item.id === appState.currentOutlineId);
  if (!outline) return;
  qs("#outline-select").innerHTML = outlines.map((item) => `<option value="${item.id}">${item.title}</option>`).join("");
  qs("#outline-select").value = outline.id;
  qs("#outline-status").textContent = outline.status;
  qs("#outline-audience").textContent = outline.audience || "未设置";
  qs("#outline-chapter-count").textContent = outline.chapters.length;
  qs("#outline-domain-count").textContent = getOutlineDomains(outline).length;
  qs("#outline-goal").textContent = outline.reportGoal || "该大纲用于组织章节内容、数据块任务和最终报告结构。";

  qs("#chapter-list").innerHTML = outline.chapters
    .map(
      (chapter, index) => `
        <article class="chapter-card ${index === appState.currentChapterIndex ? "active" : ""}">
          <button type="button" data-chapter-index="${index}">
            <div class="chapter-title-row">
              <strong>${index + 1}. ${chapter.title}</strong>
              <span class="status-pill">${chapter.executionMode}</span>
            </div>
            <p>${chapter.goal}</p>
            <div class="compact-badges">
              <span class="tag">${getChapterDataBlocks(chapter).length} 数据块</span>
              <span class="tag">${chapter.renderPlan || "数据表 + 分析"}</span>
            </div>
          </button>
        </article>
      `
    )
    .join("");

  const chapter = outline.chapters[appState.currentChapterIndex];
  if (!chapter) return;
  qs("#chapter-index-copy").textContent = `${appState.currentChapterIndex + 1}. ${chapter.title}`;
  qs("#chapter-detail").innerHTML = `
    <section class="detail-card">
      <h5>内容要求</h5>
      <p>${chapter.contentRequire || chapter.goal}</p>
    </section>
    <section class="detail-card">
      <h5>预期产物</h5>
      <p>${chapter.renderPlan || "数据表 + 分析段落"}</p>
      <div class="tag-row">
        ${chapter.requirements.map((entry) => `<span class="tag">${entry}</span>`).join("")}
      </div>
    </section>
    <details class="detail-card outline-advanced">
      <summary>执行资源与数据块</summary>
      <div class="kv-list">
        <div class="kv-row"><span>Domain</span><strong>${(getChapterDomains(chapter).length ? getChapterDomains(chapter) : ["reduce_only"]).join(" / ")}</strong></div>
        <div class="kv-row"><span>One-shot</span><strong>${(getChapterOneShots(chapter).length ? getChapterOneShots(chapter) : ["无"]).join(" / ")}</strong></div>
      </div>
      <div class="data-block-list">
        ${renderDataBlockList(getChapterDataBlocks(chapter))}
      </div>
    </details>
    <section class="detail-card">
      <div class="action-row action-row-tight">
        <button class="ghost-btn" id="open-studio-from-outline">去调试本章</button>
        <button class="ghost-btn" id="inject-saved-unit">引用最近 One-shot</button>
      </div>
    </section>
  `;

  qs("#outline-select").onchange = (event) => {
    appState.currentOutlineId = event.target.value;
    appState.currentChapterIndex = 0;
    renderOutlinePage();
    syncReportOutlineOptions();
  };

  qsa("[data-chapter-index]").forEach((button) => {
    button.addEventListener("click", () => {
      appState.currentChapterIndex = Number(button.dataset.chapterIndex);
      renderOutlinePage();
    });
  });

  const openStudioButton = qs("#open-studio-from-outline");
  if (openStudioButton) {
    openStudioButton.addEventListener("click", () => {
      const chapter = outlines.find((item) => item.id === appState.currentOutlineId).chapters[appState.currentChapterIndex];
      qs("#prompt-input").value = `针对“${chapter.title}”章节，${chapter.contentRequire || chapter.goal}`;
      setPage("studio");
      showToast("已带着当前章节要求进入调试工作台。");
    });
  }

  const injectButton = qs("#inject-saved-unit");
  if (injectButton) {
    injectButton.addEventListener("click", () => {
      const currentOutline = outlines.find((item) => item.id === appState.currentOutlineId);
      const chapter = currentOutline.chapters[appState.currentChapterIndex];
      chapter.oneShotRefs = [...getChapterOneShots(chapter), savedResults[0].title];
      renderOutlinePage();
      showToast("最近保存的 One-shot 已引用到当前章节。");
    });
  }
}

function bindOutlineActions() {
  qs("#outline-add-chapter").addEventListener("click", () => {
    const outline = outlines.find((item) => item.id === appState.currentOutlineId);
    outline.chapters.push({
      title: "新增章节",
      goal: "补充新的章节目标和数据要求",
      contentRequire: "描述该章节需要回答的问题、需要的数据范围和最终输出要求。",
      executionMode: "domain_agent",
      domainRefs: ["attack_analysis"],
      oneShotRefs: [],
      dataBlocks: [
        { id: "block_new_1", domain: "attack_analysis", objective: "根据章节要求获取基础数据。", dependsOn: [] },
      ],
      renderPlan: "数据表 + 分析段落",
      requirements: ["待配置"],
    });
    appState.currentChapterIndex = outline.chapters.length - 1;
    renderOutlinePage();
    showToast("已新增一个空白章节。");
  });

  qs("#outline-move-up").addEventListener("click", () => moveChapter(-1));
  qs("#outline-move-down").addEventListener("click", () => moveChapter(1));

  qs("#ai-outline-btn").addEventListener("click", () => {
    outlines.push({
      id: `ai_${Date.now()}`,
      title: "AI 生成的大纲草稿",
      status: "部分配置",
      chapters: [
        {
          title: "本月威胁态势",
          goal: "概括总体波动和重点事件",
          contentRequire: "获取本月攻击趋势、主要攻击类型和攻击来源，概括威胁态势变化。",
          executionMode: "one_shot_preferred",
          domainRefs: ["attack_analysis"],
          oneShotRefs: ["攻击趋势管理层 Recipe"],
          dataBlocks: [
            { id: "block_ai_attack_trend", domain: "attack_analysis", objective: "获取攻击趋势。", dependsOn: [] },
            { id: "block_ai_attack_sources", domain: "attack_analysis", objective: "获取攻击来源排行。", dependsOn: ["block_ai_attack_trend"] },
          ],
          renderPlan: "趋势图 + 攻击来源表 + 摘要",
          requirements: ["管理层汇报", "需一句总结"],
        },
        {
          title: "攻击来源画像",
          goal: "说明来源集中度与主要地区",
          contentRequire: "获取攻击源Top排行和地域分布，说明攻击来源是否集中。",
          executionMode: "domain_agent",
          domainRefs: ["attack_analysis"],
          oneShotRefs: ["攻击源排行查询 Recipe"],
          dataBlocks: [
            { id: "block_ai_source_topn", domain: "attack_analysis", objective: "获取攻击源Top排行。", dependsOn: [] },
            { id: "block_ai_geo_distribution", domain: "attack_analysis", objective: "获取攻击地域分布。", dependsOn: ["block_ai_source_topn"] },
          ],
          renderPlan: "Top来源柱图 + 地域分布摘要",
          requirements: ["TopN 对比", "突出集中来源"],
        },
      ],
    });
    appState.currentOutlineId = outlines[outlines.length - 1].id;
    appState.currentChapterIndex = 0;
    renderOutlinePage();
    syncReportOutlineOptions();
    showToast("已生成一份新的 AI 大纲草稿。");
  });

  qs("#duplicate-outline-btn").addEventListener("click", () => {
    const original = outlines.find((item) => item.id === appState.currentOutlineId);
    outlines.push({
      id: `${original.id}_copy_${Date.now()}`,
      title: `${original.title} - 副本`,
      status: original.status,
      audience: original.audience,
      reportGoal: original.reportGoal,
      chapters: original.chapters.map((chapter) => ({
        ...chapter,
        domainRefs: [...getChapterDomains(chapter)],
        oneShotRefs: [...getChapterOneShots(chapter)],
        dataBlocks: getChapterDataBlocks(chapter).map((block) => ({
          ...block,
          dependsOn: [...block.dependsOn],
        })),
        requirements: [...chapter.requirements],
      })),
    });
    appState.currentOutlineId = outlines[outlines.length - 1].id;
    appState.currentChapterIndex = 0;
    renderOutlinePage();
    syncReportOutlineOptions();
    showToast("已复制当前大纲。");
  });
}

function moveChapter(direction) {
  const outline = outlines.find((item) => item.id === appState.currentOutlineId);
  const currentIndex = appState.currentChapterIndex;
  const targetIndex = currentIndex + direction;
  if (targetIndex < 0 || targetIndex >= outline.chapters.length) {
    showToast("当前章节不能继续移动。");
    return;
  }
  const temp = outline.chapters[currentIndex];
  outline.chapters[currentIndex] = outline.chapters[targetIndex];
  outline.chapters[targetIndex] = temp;
  appState.currentChapterIndex = targetIndex;
  renderOutlinePage();
  showToast("章节顺序已调整。");
}

function selectedOutline() {
  return outlines.find((item) => item.id === appState.currentOutlineId) || outlines[0];
}

function syncReportOutlineOptions() {
  const select = qs("#report-outline-select");
  select.innerHTML = outlines.map((outline) => `<option value="${outline.id}">${outline.title}</option>`).join("");
  select.value = appState.currentOutlineId;
}

function renderReportPage() {
  const outline = selectedOutline();
  const domains = getOutlineDomains(outline);
  const oneShots = getOutlineOneShots(outline);

  qs("#preflight-box").innerHTML = `
    <h5>Preflight Check</h5>
    <p>已确认章节要求可执行，能力域覆盖完整，One-shot 可回放。</p>
    <div class="compact-badges">
      <span class="tag">${domains.length} 个 Domain</span>
      <span class="tag">${oneShots.length} 个 One-shot</span>
    </div>
  `;

  qs("#job-meta-card").innerHTML = `
    <h5>当前任务</h5>
    <div class="kv-list">
      <div class="kv-row"><span>Job ID</span><strong>job-report-${outline.id}-001</strong></div>
      <div class="kv-row"><span>Outline</span><strong>${outline.title}</strong></div>
      <div class="kv-row"><span>模式</span><strong>固定计划逐章生成</strong></div>
    </div>
  `;

  qs("#report-stage-list").innerHTML = reportStages
    .map(
      (stage) => `
        <article class="stage-card">
          <div class="step-card-head">
            <strong>${stage.label}</strong>
            <span class="step-badge ${stage.state === "done" ? "done" : stage.state === "todo" ? "todo" : "live"}">
              ${stage.state === "done" ? "完成" : stage.state === "live" ? "进行中" : "待执行"}
            </span>
          </div>
          <p>${stage.copy}</p>
        </article>
      `
    )
    .join("");

  qs("#report-chapter-list").innerHTML = reportChapterStates
    .map(
      (chapter) => `
        <article class="stage-card">
          <div class="step-card-head">
            <strong>${chapter.name}</strong>
            <span class="status-pill ${chapter.state === "生成中" ? "status-pill-accent" : ""}">${chapter.state}</span>
          </div>
          <p>${chapter.note}</p>
          <div class="compact-badges">
            <span class="tag">${chapter.blocks} 数据块</span>
            ${chapter.domains.slice(0, 2).map((domain) => `<span class="tag">${domain}</span>`).join("")}
          </div>
        </article>
      `
    )
    .join("");

  const chapterNames = outline.chapters.map((chapter, index) => `${index + 1}. ${chapter.title}`).join(" / ");
  const focusChapter = outline.chapters[Math.min(3, outline.chapters.length - 1)];
  qs("#report-preview").innerHTML = `
    <article class="preview-sheet">
      <h5>Output 对象</h5>
      <p>output://${outline.id}_20260508，来源 Job 为 job-report-${outline.id}-001，当前为 Mock 数据模式。</p>
    </article>
    <article class="preview-sheet">
      <h5>章节预览</h5>
      <p>${chapterNames}</p>
    </article>
    <article class="preview-sheet">
      <h5>当前聚焦章节</h5>
      <p>${focusChapter.title}：${focusChapter.contentRequire || focusChapter.goal}</p>
      <div class="compact-badges">
        ${getChapterDomains(focusChapter).slice(0, 3).map((domain) => `<span class="tag">${domain}</span>`).join("")}
      </div>
      <div class="chart-surface">${renderBarChart(workbenchResults.vuln_stats.data)}</div>
    </article>
  `;
}

function bindReportActions() {
  qs("#report-outline-select").addEventListener("change", (event) => {
    appState.currentOutlineId = event.target.value;
    renderOutlinePage();
    renderReportPage();
    showToast("报告生成大纲已切换。");
  });

  qs("#generate-report-btn").addEventListener("click", () => {
    qs("#report-progress-fill").style.width = "86%";
    reportStages[4].state = "done";
    reportStages[4].copy = "各章节分析和建议已生成。";
    reportStages[5].state = "live";
    reportStages[5].copy = "正在生成图表、表格和章节素材。";
    reportChapterStates[3].state = "已完成";
    reportChapterStates[3].note = "资产排行和建议项已生成。";
    reportChapterStates[4].state = "生成中";
    reportChapterStates[4].note = "正在根据前文归纳最终结论。";
    renderReportPage();
    showToast("Preflight Check 已通过，ReportJob 已推进到结论章节。");
  });

  qs("#export-report-btn").addEventListener("click", () => {
    showToast("已模拟导出文档对象。");
  });

  qs("#repair-chapter-btn").addEventListener("click", () => {
    const outline = selectedOutline();
    const chapter = outline.chapters[Math.min(3, outline.chapters.length - 1)];
    qs("#prompt-input").value = `针对“${chapter.title}”章节，${chapter.contentRequire || chapter.goal}`;
    setPage("studio");
    showToast("已带着章节上下文回到调试工作台。");
  });

  qs("#rewrite-analysis-btn").addEventListener("click", () => {
    showToast("已模拟重写最终建议。");
  });
}

function renderDashboardPage() {
  qs("#dashboard-components").innerHTML = dashboardComponents
    .map(
      (item) => `
        <article class="mini-card">
          <div class="mini-card-title">
            <strong>${item.title}</strong>
            <span class="status-pill status-pill-soft">${item.tone}</span>
          </div>
          <p>${item.type}</p>
        </article>
      `
    )
    .join("");

  qs("#dashboard-canvas").innerHTML = dashboardWidgets
    .map((widget) => {
      let content = "";
      if (widget.type === "line") content = renderLineChart(workbenchResults.attack_trend.data);
      if (widget.type === "bar") content = renderBarChart(workbenchResults.vuln_stats.data);
      if (widget.type === "text") content = `<div class="info-box">本月攻击态势在中旬达到峰值，建议重点复核外网暴露资产与来源集中 IP。</div>`;
      if (widget.type === "kpi") {
        content = `
          <div class="kpi-stack">
            <div class="kpi-card"><span>本月攻击</span><strong>12,480</strong></div>
            <div class="kpi-card"><span>高危漏洞</span><strong>146</strong></div>
            <div class="kpi-card"><span>待处置告警</span><strong>92</strong></div>
          </div>
        `;
      }
      return `
        <article class="dashboard-widget ${widget.large ? "dashboard-widget-large" : ""}">
          <div class="dashboard-widget-head">
            <strong>${widget.title}</strong>
            <span class="status-pill">${widget.type}</span>
          </div>
          <div class="chart-surface">${content}</div>
        </article>
      `;
    })
    .join("");
}

function init() {
  bindGlobalNav();
  bindCapabilityTabs();
  renderCapabilityPage();
  bindWorkbench();
  renderWorkbenchResults("combined");
  bindOutlineActions();
  renderOutlinePage();
  syncReportOutlineOptions();
  renderReportPage();
  bindReportActions();
  renderDashboardPage();
  setPage(appState.currentPage);
}

init();
