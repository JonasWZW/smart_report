from apps.render_graph.schemas import DataResult, RenderSpec, SectionResult, shape_to_chart_type

from apps.render_graph.chart_builder.utils import first_field, first_numeric_field, second_dimension_field


def build_render_spec_from_section_result(
    data_result: DataResult,
    section_result: SectionResult,
) -> RenderSpec:
    """SectionResult → RenderSpec。

    直接从合并的渲染结果中取字段绑定和 chartType，
    消除了 Decision → Hint → Spec 的多层转换。
    """
    chart_type = section_result.chartType or shape_to_chart_type(data_result.shape)
    title = section_result.title or "智能报表图表"

    if chart_type in {"line", "stacked_line"}:
        return RenderSpec(
            chartType=chart_type,
            title=title,
            xField=section_result.xField or first_field(data_result.fields, role="dimension"),
            yField=section_result.yField or first_field(data_result.fields, role="metric") or first_numeric_field(data_result.fields),
            seriesField=section_result.seriesField or first_field(data_result.fields, role="series"),
        )
    if chart_type in {"bar", "stacked_bar", "pie", "funnel"}:
        return RenderSpec(
            chartType=chart_type,
            title=title,
            categoryField=section_result.categoryField or first_field(data_result.fields, role="dimension"),
            valueField=section_result.valueField or first_field(data_result.fields, role="metric") or first_numeric_field(data_result.fields),
            seriesField=section_result.seriesField or first_field(data_result.fields, role="series"),
        )
    if chart_type == "heatmap":
        x_field = section_result.xField or first_field(data_result.fields, role="dimension")
        return RenderSpec(
            chartType="heatmap",
            title=title,
            xField=x_field,
            categoryField=section_result.categoryField or second_dimension_field(data_result.fields, exclude=x_field),
            valueField=section_result.valueField or first_field(data_result.fields, role="metric") or first_numeric_field(data_result.fields),
        )
    return RenderSpec(chartType="table", title=title)