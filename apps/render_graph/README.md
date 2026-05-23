# Render Graph 说明

`render_graph` 负责把 `plan_graph` 的执行结果转换成最终可展示的 `reportSections`，并导出 HTML 报告。

它不再做计划执行，不参与 `domain_agent` 调用，也不处理 `insert_before` 之类的编排逻辑。它只消费 `finished_steps + plan_result + final_answer`，把每个成功 step 的 dataframe 结果整理成适合展示的 `StepSection` / `StepBlock`。

## 当前流程

当前实现已经改成三段式工作流：

```mermaid
flowchart TD
    START([START]) --> PREPARE[prepare]
    PREPARE --> ROUTE{route_render_steps}
    ROUTE -->|Send step_1| RENDER_STEP[render_step]
    ROUTE -->|Send step_2| RENDER_STEP
    ROUTE -->|Send step_n| RENDER_STEP
    ROUTE -->|无可渲染 step| ASSEMBLE[assemble]
    RENDER_STEP --> ASSEMBLE
    ASSEMBLE --> END([END])
```

### prepare node

```mermaid
flowchart TD
    IN[prepare] --> PREPARE_DATA[prepare_data_results]
    PREPARE_DATA --> SELECT[select_display_data_results]
    SELECT --> DUP1[完全重复去重]
    SELECT --> DUP2[同源同实体集去重]
    SELECT --> DUP3[LLM 语义筛选]
    DUP1 --> OUT[data_groups / suppressed_data_results]
    DUP2 --> OUT
    DUP3 --> OUT
```

### render_step node

```mermaid
flowchart TD
    IN[render_step] --> STEP[读取单个 step]
    STEP --> DATA[读取该 step 的 DataResult 列表]
    DATA --> SECTION[逐个调用 render_section]
    SECTION --> RESULT[生成 SectionResult]
    RESULT --> OUT[返回 sections / errors]
```

### assemble node

```mermaid
flowchart TD
    IN[assemble] --> PAIR[配对 DataResult 和 SectionResult]
    PAIR --> SPEC[生成 RenderSpec]
    SPEC --> OPTION[构建 chartOption]
    OPTION --> BLOCK[组装 StepBlock]
    BLOCK --> SECTION[组装 StepSection]
    SECTION --> REPORT[写入 reportSections]
    REPORT --> OUT[返回 report_sections / errors]
```

核心变化：

1. `prepare` 先把数据标准化成 `DataResult`。
2. `prepare` 再做展示候选筛选，减少重复 block。
3. `render_step` 通过 `Send` 并发渲染各个 step。
4. `assemble` 只负责把结果按 step 组装成最终结构。

## 输入和输出

### 输入

`render_graph` 依赖的最小输入是：

```python
{
    "user_input": str,
    "finished_steps": list[dict[str, Any]],
    "plan_result": dict[str, dict[str, Any]],
    "final_answer": str | None,
}
```

### 输出

CLI 最终写出：

```python
{
    "user_input": str,
    "reportSections": list[dict[str, Any]],
    "errors": list[str],
    "final_answer": str | None,
}
```

`reportSections` 是 HTML 渲染主结构。

## 数据流

### 1. `prepare_data_results`

`apps/render_graph/prepare.py` 负责把 `plan_result[step_id].tool_results` 转成标准 `DataResult`。

它会做这些事：

- 过滤非 `success` step。
- 识别每个 tool 返回的 dataframe。
- 按 `tool_name` 分组。
- 合并同 tool 的多页结果。
- 对重复行做去重。
- 生成 `DataResult.fields`、`rows`、`shape`、`rowCount`、`metricFields` 等派生信息。

### 2. `select_display_data_results`

`apps/render_graph/display_candidates.py` 负责决定哪些 `DataResult` 应该进入展示层。

这一层做两类去重：

- **确定性去重**
  - 完全相同的 `fields + rows` 只保留前置 step。
  - 同 `sourceTools`、同实体集的跨 step 重复，优先保留前置 step。
- **语义去重**
  - 对同 step、同 domain 依赖链、插入分支等小簇数据交给 LLM 判断。
  - LLM 只决定 `render / reuse / merge / keep_related / suppress`。
  - 最终是否真正压掉候选，会经过保护规则校验。

这层的目标不是“消灭所有相似项”，而是：

- 保留前置叙事。
- 避免重复 block。
- 给用户保留必要的上下文连续性。

### 3. `render_step`

`apps/render_graph/workflow.py` 里的 `route_render_steps` 使用 `Send` 把每个 step 分发到 `render_step_node`。

每个 step 渲染时：

- 读取该 step 的 `DataResult` 列表。
- 对每个 `DataResult` 调用 `render_section`。
- 生成 `SectionResult`。

这个阶段仍然支持 LLM，但渲染的核心目标是稳定生成展示语义，不再把大对象日志铺满控制台。

### 4. `assemble`

`assemble_node` 把 `DataResult + SectionResult` 组装成最终 `StepSection` / `StepBlock`。

它负责：

- 生成 `RenderSpec`。
- 构建 `chartOption`。
- 图表失败时降级为 `table` / `text`。
- 生成 `textContent`。
- 把 step 内的多个 block 按顺序放回 `reportSections`。

## 核心结构

### `DataResult`

`DataResult` 是渲染层的标准数据对象。

```python
class DataResult(BaseModel):
    dataResultId: str
    shape: DataShape
    fields: list[DataField]
    rows: list[dict[str, Any]]
    arguments: list[dict[str, Any]]
    rowCount: int
    metricFields: list[str]
    dimensionFields: list[str]
    seriesFields: list[str]
    numericStats: dict[str, dict[str, Any]]
```

它的作用是把 dataframe 的结构、语义和统计摘要统一起来，供规则、LLM 和 chart builder 使用。

### `SectionResult`

`SectionResult` 是单个展示单元的渲染结果。

```python
class SectionResult(BaseModel):
    datasetId: str
    displayType: Literal["chart", "text", "table", "kpi"]
    chartType: ChartType | None
    title: str
    subtitle: str | None
    description: str
    annotations: list[str]
    xField: str | None
    yField: str | None
    categoryField: str | None
    valueField: str | None
    seriesField: str | None
    colorPalette: list[str]
    legendShow: bool | None
    axisLabelRotate: int | None
    showValueLabel: bool | None
    smooth: bool | None
    enableDataZoom: bool | None
    highlight: HighlightMode
    reason: str
    warnings: list[str]
```

### `StepBlock` / `StepSection`

```python
class StepBlock(BaseModel):
    datasetId: str
    datasetIndex: int
    displayType: DisplayType
    sourceTools: list[str]
    dataResult: DataResult
    renderSpec: RenderSpec | None
    chartOption: dict[str, Any]
    sectionResult: SectionResult | None
    title: str
    subtitle: str | None
    description: str
    annotations: list[str]
    textContent: str | None
    warnings: list[str]
```

```python
class StepSection(BaseModel):
    stepId: str
    domainId: str
    objective: str
    summary: str
    status: str
    blocks: list[StepBlock]
    warnings: list[str]
```

`StepSection` 是 HTML 中的一级展示单元，`StepBlock` 是其下的具体图表或文本块。

## 图表选择

当前支持的图表类型：

| chartType | 适用场景 |
|-----------|----------|
| `line` | 时间趋势 |
| `stacked_line` | 分组趋势 |
| `bar` | TopN / 排行 / 类目对比 |
| `stacked_bar` | 类目对比且包含分组 |
| `heatmap` | 双维度强弱分布 |
| `pie` | 少量分类占比 |
| `funnel` | 阶段 / 转化 / 流程 |
| `table` | 明细清单、字段较多或不适合画图 |
| `text` | 没有可结构化展示的数据 |
| `kpi` | 单行单指标 |

图表类型既可以来自规则，也可以来自 LLM 的语义判断。规则负责兜底，LLM 负责语义理解。

## LLM 使用点

当前有两个主要 LLM 入口：

1. `display_candidates.py`
   - 用于判断展示候选的合并、复用、保留和压制。
   - 这是控制重复 block 的关键位置。

2. `render.py`
   - 用于单个 `DataResult` 的展示方式判断和文案补全。
   - LLM 不直接构建 dataframe，也不直接构建 ECharts option。

### 日志策略

当前日志刻意做了收敛：

- 保留流程节点日志。
- 保留 LLM prompt / result 的关键信息。
- 去掉大体积 JSON 的重复打印。
- `debug` 级别适合看完整诊断信息。

## 重复 block 的处理策略

这是当前 `render_graph` 的重点。

现在的策略是分层处理：

1. **完全重复**
   - 相同 `fields + rows` 的数据集只保留前面出现的那个。

2. **同源同实体集重复**
   - 同 `domain`、同 `sourceTools`、同实体集合的候选，优先保留前置 step。
   - 后面 step 如果只是把同一批实体换个方式再讲一遍，通常会被压掉。

3. **语义相似但不完全重复**
   - 同 step 内、同 domain 依赖链、插入分支等情况交给 LLM 判断。
   - 但最终会受保护规则限制，避免误删有独立价值的数据集。

这个策略的目标是：

- 避免 `reportSections.blocks` 重复。
- 保留叙事顺序。
- 让前面的分析先展示，后面的补充尽量复用前文。

## CLI

入口在 `apps/render_graph/main.py`。

```bash
python -m apps.render_graph.main <plan_graph_output.json>
```

执行后会写出：

- `render_result.json`
- `report.html`

默认输出目录是输入 JSON 所在目录，也可以通过 `--output-dir` 指定。

## 与 `plan_graph` 的边界

`plan_graph` 负责：

- 规划。
- 执行 tool。
- 生成 `finished_steps` / `plan_result`。
- 最终分析。

`render_graph` 负责：

- 标准化 dataframe 结果。
- 做展示候选去重。
- 决定展示形式。
- 组装 HTML 展示结构。

两者通过 `finished_steps + plan_result + final_answer` 连接。
