const SAMPLE_DATA_RESULT = {
  dataResultId: "dr_attack_trend_mock",
  shape: "time_series",
  fields: [
    { name: "date", type: "date", role: "dimension" },
    { name: "attack_count", type: "number", role: "metric" },
    { name: "severity", type: "string", role: "series" },
  ],
  rows: [
    { date: "2026-04-01", attack_count: 320, severity: "中" },
    { date: "2026-04-08", attack_count: 510, severity: "高" },
    { date: "2026-04-16", attack_count: 1620, severity: "高" },
    { date: "2026-04-22", attack_count: 940, severity: "中" },
    { date: "2026-04-28", attack_count: 760, severity: "中" },
  ],
  meta: {
    isMock: true,
    timeRange: "本月",
    sourceCapability: "attack_trend",
  },
};

const STAGE_META = {
  render_plan: {
    step: "Step 1",
    title: "RenderPlan",
    desc: "根据 prompt + dataResult 生成图表类型、title、goal、字段绑定建议",
  },
  option_patch: {
    step: "Step 3",
    title: "OptionPatch",
    desc: "在受控白名单内生成 ECharts option 补丁",
  },
  analysis: {
    step: "Step 5",
    title: "Analysis",
    desc: "基于数据生成一句分析结论",
  },
};

let chartInstance = null;

function qs(selector) {
  return document.querySelector(selector);
}

function formatJson(value) {
  return JSON.stringify(value, null, 2);
}

function setCodeBlock(selector, value) {
  const node = qs(selector);
  node.textContent = typeof value === "string" ? value : formatJson(value);
}

function setStatus(text) {
  qs("#run-status").textContent = text;
}

function getStageMeta(stage) {
  return STAGE_META[stage] || { step: "Unknown", title: stage, desc: "未定义阶段" };
}

function renderFlowSummary(traces) {
  const container = qs("#flow-summary");
  container.innerHTML = "";
  const traceMap = new Map((traces || []).map((trace) => [trace.stage, trace]));
  const stages = ["render_plan", "option_patch", "analysis"];

  stages.forEach((stage) => {
    const meta = getStageMeta(stage);
    const trace = traceMap.get(stage);
    const usedLLM = trace ? trace.usedLLM : false;
    const fallbackReason = trace?.fallbackReason || "-";

    const card = document.createElement("article");
    card.className = "flow-card";
    card.innerHTML = `
      <h3>${meta.step} - ${meta.title}</h3>
      <p>${meta.desc}</p>
      <div class="trace-meta">
        <span class="tag ${usedLLM ? "success" : ""}">LLM调用: ${usedLLM ? "是" : "否"}</span>
        <span class="tag">状态: ${trace ? "已执行" : "未执行"}</span>
      </div>
      <p>Fallback: ${fallbackReason}</p>
    `;
    container.appendChild(card);
  });
}

function resetSample() {
  qs("#render-hint-input").value = "";
  qs("#data-result-input").value = formatJson(SAMPLE_DATA_RESULT);
}

function parseJsonInput(selector, label) {
  const raw = qs(selector).value.trim();
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch (err) {
    throw new Error(`${label} 不是合法 JSON: ${err.message}`);
  }
}

function buildPayload() {
  const renderHint = parseJsonInput("#render-hint-input", "renderHint");
  const dataResult = parseJsonInput("#data-result-input", "dataResult");
  if (!dataResult) {
    throw new Error("dataResult 不能为空");
  }
  const payload = {
    prompt: qs("#prompt-input").value.trim(),
    outputPreference: qs("#output-preference").value,
    dataResult,
  };
  if (renderHint) {
    payload.renderHint = renderHint;
  }
  return payload;
}

function renderChart(option, tableRows) {
  const host = qs("#chart-host");
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
  host.innerHTML = "";

  if (!window.echarts || option?.type === "table") {
    host.appendChild(renderTable(tableRows || []));
    return;
  }

  chartInstance = window.echarts.init(host);
  chartInstance.setOption(option);
}

function renderTable(rows) {
  const wrap = document.createElement("div");
  if (!rows.length) {
    wrap.textContent = "无数据";
    return wrap;
  }
  const columns = Object.keys(rows[0]);
  const table = document.createElement("table");
  table.style.width = "100%";
  table.style.borderCollapse = "collapse";
  table.style.fontSize = "12px";

  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  columns.forEach((column) => {
    const th = document.createElement("th");
    th.textContent = column;
    th.style.textAlign = "left";
    th.style.border = "1px solid #d9e0e7";
    th.style.padding = "6px";
    th.style.background = "#f8fafc";
    headRow.appendChild(th);
  });
  thead.appendChild(headRow);
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    columns.forEach((column) => {
      const td = document.createElement("td");
      td.textContent = String(row[column] ?? "");
      td.style.border = "1px solid #d9e0e7";
      td.style.padding = "6px";
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  wrap.appendChild(table);
  return wrap;
}

function renderTrace(traces) {
  const container = qs("#trace-list");
  container.innerHTML = "";

  if (!traces || !traces.length) {
    const empty = document.createElement("article");
    empty.className = "trace-card";
    empty.innerHTML = "<h3>暂无 trace</h3><p>请先执行一次请求。</p>";
    container.appendChild(empty);
    return;
  }

  (traces || []).forEach((trace) => {
    const meta = getStageMeta(trace.stage);
    const card = document.createElement("article");
    card.className = "trace-card";
    card.innerHTML = `
      <h3>${meta.step} - ${meta.title} (${trace.stage})</h3>
      <p class="card-desc">${meta.desc}</p>
      <div class="trace-meta">
        <span class="tag ${trace.usedLLM ? "success" : ""}">LLM调用: ${trace.usedLLM ? "是" : "否"}</span>
        <span class="tag">LLM可用: ${trace.llmEnabled ? "是" : "否"}</span>
        <span class="tag">model: ${trace.model || "-"}</span>
      </div>
      <p><strong>Fallback原因:</strong> ${trace.fallbackReason || "-"}</p>
      <h4>Prompt</h4>
      <pre class="code-block"></pre>
      <h4>Raw Response</h4>
      <pre class="code-block"></pre>
      <h4>Parsed Response</h4>
      <pre class="code-block"></pre>
    `;

    const blocks = card.querySelectorAll(".code-block");
    blocks[0].textContent = trace.prompt || "";
    blocks[1].textContent = trace.rawResponse || "";
    blocks[2].textContent =
      typeof trace.parsedResponse === "string"
        ? trace.parsedResponse
        : formatJson(trace.parsedResponse || {});

    container.appendChild(card);
  });
}

async function runDebug() {
  try {
    const payload = buildPayload();
    setCodeBlock("#request-view", payload);
    setStatus("请求中...");

    const baseUrl = qs("#api-base-url").value.trim().replace(/\/$/, "");
    const response = await fetch(`${baseUrl}/api/render/debug`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const body = await response.text();
      throw new Error(`HTTP ${response.status}: ${body}`);
    }

    const data = await response.json();
    setCodeBlock("#intent-view", data.intent || {});
    setCodeBlock("#render-plan-view", data.renderPlan || {});
    setCodeBlock("#render-spec-view", data.renderSpec || {});
    setCodeBlock("#option-patch-view", data.optionPatch || {});
    setCodeBlock("#chart-option-view", data.chartOption || {});
    setCodeBlock("#analysis-view", data.analysis || "");
    setCodeBlock("#warnings-view", data.warnings || []);
    renderFlowSummary(data.llmTrace || []);
    renderTrace(data.llmTrace || []);
    renderChart(data.chartOption, data.dataResult?.rows || []);
    setStatus("执行成功");
  } catch (err) {
    setStatus(`执行失败: ${err.message}`);
  }
}

function init() {
  resetSample();
  qs("#run-debug-btn").addEventListener("click", runDebug);
  qs("#reset-sample-btn").addEventListener("click", () => {
    resetSample();
    setStatus("已重置示例");
  });
  window.addEventListener("resize", () => {
    if (chartInstance) {
      chartInstance.resize();
    }
  });

  setCodeBlock("#request-view", {});
  setCodeBlock("#intent-view", {});
  setCodeBlock("#render-plan-view", {});
  setCodeBlock("#render-spec-view", {});
  setCodeBlock("#option-patch-view", {});
  setCodeBlock("#chart-option-view", {});
  setCodeBlock("#analysis-view", "");
  setCodeBlock("#warnings-view", []);
  renderFlowSummary([]);
  renderTrace([]);
}

init();
