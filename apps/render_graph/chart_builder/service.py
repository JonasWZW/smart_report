from typing import Any, Callable

from apps.render_graph.schemas import DataResult, RenderSpec, SectionResult

from apps.render_graph.chart_builder.charts import (
    build_bar_option,
    build_funnel_option,
    build_heatmap_option,
    build_line_option,
    build_pie_option,
    build_stacked_bar_option,
    build_stacked_line_option,
    build_table_option,
)
from apps.render_graph.chart_builder.patcher import apply_section_style
from apps.render_graph.chart_builder.validator import validate_render_spec


ChartBuilder = Callable[[DataResult, RenderSpec], dict[str, Any]]

_CHART_BUILDERS: dict[str, ChartBuilder] = {
    "line": build_line_option,
    "bar": build_bar_option,
    "stacked_line": build_stacked_line_option,
    "stacked_bar": build_stacked_bar_option,
    "heatmap": build_heatmap_option,
    "pie": build_pie_option,
    "funnel": build_funnel_option,
}

_PATCH_ENABLED_TYPES = {"line", "bar", "stacked_line", "stacked_bar", "heatmap", "pie", "funnel"}


def build_chart_option(
    data_result: DataResult,
    render_spec: RenderSpec,
    section_result: SectionResult | None = None,
) -> tuple[dict[str, Any], RenderSpec, list[str]]:
    """RenderSpec + SectionResult 样式偏好 → ECharts option dict。

    section_result 替代原 OptionPatch，直接从渲染决策+润色结果中取样式偏好。
    """
    if render_spec.chartType == "text":
        return {}, render_spec, []

    warning = validate_render_spec(data_result, render_spec)
    if warning:
        fallback_spec = RenderSpec(chartType="table", title=render_spec.title)
        return build_table_option(data_result), fallback_spec, [warning]

    builder = _CHART_BUILDERS.get(render_spec.chartType)
    if not builder:
        return build_table_option(data_result), render_spec, []

    option = builder(data_result, render_spec)
    if render_spec.chartType in _PATCH_ENABLED_TYPES and section_result:
        option = apply_section_style(option, data_result, render_spec, section_result)
    return option, render_spec, []