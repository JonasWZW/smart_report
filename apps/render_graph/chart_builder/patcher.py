from apps.render_graph.schemas import DataResult, RenderSpec, SectionResult
from apps.render_graph.chart_builder.utils import safe_number


def apply_section_style(
    option: dict[str, object],
    data_result: DataResult,
    render_spec: RenderSpec,
    section_result: SectionResult,
) -> dict[str, object]:
    """把 SectionResult 的样式偏好应用到 ECharts option（替代原 apply_option_patch）。"""
    if section_result.subtitle:
        option.setdefault("title", {})["subtext"] = section_result.subtitle
    if section_result.colorPalette:
        option["color"] = section_result.colorPalette
    if section_result.legendShow is not None:
        option.setdefault("legend", {})["show"] = section_result.legendShow
    if section_result.axisLabelRotate is not None and render_spec.chartType in {"line", "bar", "stacked_line", "stacked_bar", "heatmap"}:
        option.setdefault("xAxis", {}).setdefault("axisLabel", {})["rotate"] = section_result.axisLabelRotate

    series = option.get("series") or []
    if not series:
        return option

    if section_result.showValueLabel is not None:
        for item in series:
            item["label"] = {"show": section_result.showValueLabel, "position": "top"}
    if render_spec.chartType in {"line", "stacked_line"} and section_result.smooth is not None:
        for item in series:
            item["smooth"] = section_result.smooth
    if render_spec.chartType in {"line", "stacked_line"} and section_result.enableDataZoom:
        option["dataZoom"] = [{"type": "inside"}, {"type": "slider"}]
    if render_spec.chartType in {"bar", "stacked_bar"} and section_result.highlight == "top3":
        series[0]["markPoint"] = {"data": _top_bar_mark_points(data_result, render_spec)}
    elif render_spec.chartType in {"line", "stacked_line"} and section_result.highlight == "max":
        series[0]["markPoint"] = {"data": [{"type": "max", "name": "峰值"}]}
    return option


def _top_bar_mark_points(data_result: DataResult, render_spec: RenderSpec) -> list[dict[str, object]]:
    category_field = render_spec.categoryField
    value_field = render_spec.valueField
    if not category_field or not value_field:
        return []
    sorted_rows = sorted(data_result.rows, key=lambda row: safe_number(row.get(value_field)), reverse=True)
    return [
        {
            "name": str(row.get(category_field)),
            "coord": [row.get(category_field), row.get(value_field)],
            "value": row.get(value_field),
        }
        for row in sorted_rows[:3]
    ]