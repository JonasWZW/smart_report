from apps.render_graph.schemas import DataResult, RenderSpec
from apps.render_graph.chart_builder.utils import stacked_series_data


def build_stacked_line_option(data_result: DataResult, render_spec: RenderSpec) -> dict[str, object]:
    x_values, series_values, series_data = stacked_series_data(
        data_result.rows,
        render_spec.xField,
        render_spec.yField,
        render_spec.seriesField,
    )
    return {
        "title": {"text": render_spec.title, "left": "center"},
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 36, "data": series_values},
        "grid": {"left": 56, "right": 32, "top": 88, "bottom": 56, "containLabel": True},
        "xAxis": {"type": "category", "name": render_spec.xField, "data": x_values},
        "yAxis": {"type": "value", "name": render_spec.yField},
        "series": [
            {
                "name": series_name,
                "type": "line",
                "stack": "total",
                "smooth": True,
                "symbolSize": 7,
                "data": values,
            }
            for series_name, values in series_data
        ],
    }


def build_stacked_bar_option(data_result: DataResult, render_spec: RenderSpec) -> dict[str, object]:
    x_values, series_values, series_data = stacked_series_data(
        data_result.rows,
        render_spec.categoryField,
        render_spec.valueField,
        render_spec.seriesField,
    )
    return {
        "title": {"text": render_spec.title, "left": "center"},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "legend": {"top": 36, "data": series_values},
        "grid": {"left": 72, "right": 32, "top": 88, "bottom": 48, "containLabel": True},
        "xAxis": {"type": "category", "name": render_spec.categoryField, "data": x_values},
        "yAxis": {"type": "value", "name": render_spec.valueField},
        "series": [
            {
                "name": series_name,
                "type": "bar",
                "stack": "total",
                "data": values,
            }
            for series_name, values in series_data
        ],
    }
