from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field


ChartType = Literal["line", "bar", "table", "stacked_line", "stacked_bar", "heatmap", "pie", "funnel", "text"]
FieldType = Literal["string", "number", "date"]
FieldRole = Literal["dimension", "metric", "series"]
DataShape = Literal["time_series", "category_rank", "table", "heatmap_matrix", "distribution", "funnel_stage"]
HighlightMode = Literal["none", "max", "top3"]
DisplayType = Literal["chart", "text", "table", "kpi"]


class DataField(BaseModel):
    name: str
    type: FieldType
    role: FieldRole


class DataResult(BaseModel):
    """结构化数据描述 + 统计摘要（原 DataProfile 已合入）。

    rowCount / metricFields / dimensionFields / seriesFields / numericStats
    在 model_post_init 中自动从 fields + rows 计算，不需要外部手动传入。
    """
    dataResultId: str
    shape: DataShape
    fields: list[DataField]
    rows: list[dict[str, Any]]
    arguments: list[dict[str, Any]] = Field(default_factory=list, description="tool 调用参数，供 LLM 生成标题/描述参考")

    # ── 自动计算的统计摘要（原 DataProfile 字段）──
    rowCount: int = 0
    metricFields: list[str] = Field(default_factory=list)
    dimensionFields: list[str] = Field(default_factory=list)
    seriesFields: list[str] = Field(default_factory=list)
    numericStats: dict[str, dict[str, Any]] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        self.rowCount = len(self.rows)
        self.metricFields = [f.name for f in self.fields if f.role == "metric"]
        self.dimensionFields = [f.name for f in self.fields if f.role == "dimension"]
        self.seriesFields = [f.name for f in self.fields if f.role == "series"]
        self.numericStats = self._compute_numeric_stats()

    def _compute_numeric_stats(self) -> dict[str, dict[str, Any]]:
        stats: dict[str, dict[str, Any]] = {}
        for field_name in self.metricFields:
            values = [
                v for v in (_safe_number(row.get(field_name)) for row in self.rows)
                if v is not None
            ]
            if not values:
                continue
            stats[field_name] = {"min": min(values), "max": max(values), "sum": round(sum(values), 2)}
        return stats


class DataGroup(BaseModel):
    """一个 tool 的数据分组 + 调用参数上下文。

    按 tool_name 分组，同一 tool 返回多个 dataframe 时行数据拼接去重。
    """
    tool_name: str
    columns: list[dict[str, str]]
    rows: list[list[Any]]
    arguments: list[dict[str, Any]] = Field(default_factory=list, description="tool 调用参数")


class SectionResult(BaseModel):
    """合并 RenderDecision + SectionEnrichment，一次 LLM 输出完整结构。

    消除了 Decision → Hint → Spec → Patch → Enrichment 的多层转换，
    直接从一次 LLM 调用得到完整的渲染决策 + 人可读内容 + 样式偏好。
    """
    datasetId: str
    displayType: DisplayType
    chartType: ChartType | None = None
    title: str = Field(max_length=80)
    subtitle: str | None = Field(default=None, max_length=80)
    description: str = Field()
    annotations: list[str] = Field(default_factory=list)

    # 字段绑定
    xField: str | None = None
    yField: str | None = None
    categoryField: str | None = None
    valueField: str | None = None
    seriesField: str | None = None

    # 样式偏好（原 OptionPatch）
    colorPalette: list[str] = Field(default_factory=list)
    legendShow: bool | None = None
    axisLabelRotate: int | None = Field(default=None, ge=0, le=60)
    showValueLabel: bool | None = None
    smooth: bool | None = None
    enableDataZoom: bool | None = None
    highlight: HighlightMode = "none"

    # 元信息
    reason: str = Field(default="", max_length=200)
    warnings: list[str] = Field(default_factory=list)


class RenderSpec(BaseModel):
    chartType: ChartType
    title: str
    xField: str | None = None
    yField: str | None = None
    categoryField: str | None = None
    valueField: str | None = None
    seriesField: str | None = None
    fallback: Literal["table"] = "table"


class StepBlock(BaseModel):
    datasetId: str
    datasetIndex: int
    displayType: DisplayType
    sourceTools: list[str]
    dataResult: DataResult
    renderSpec: RenderSpec | None = None
    chartOption: dict[str, Any] = Field(default_factory=dict)
    sectionResult: SectionResult | None = None
    title: str
    subtitle: str | None = None
    description: str
    annotations: list[str] = Field(default_factory=list)
    textContent: str | None = None
    warnings: list[str] = Field(default_factory=list)


class StepSection(BaseModel):
    stepId: str
    domainId: str
    objective: str
    summary: str
    status: str
    blocks: list[StepBlock] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ── 辅助函数 ──────────────────────────────────────────


def shape_to_chart_type(shape: str) -> str:
    """DataShape → ChartType（纯规则推断）。"""
    if shape == "time_series":
        return "line"
    if shape == "category_rank":
        return "bar"
    if shape == "heatmap_matrix":
        return "heatmap"
    if shape == "distribution":
        return "pie"
    if shape == "funnel_stage":
        return "funnel"
    return "table"


def _safe_number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None