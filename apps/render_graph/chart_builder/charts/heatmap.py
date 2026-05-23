from apps.render_graph.schemas import DataResult, RenderSpec
from apps.render_graph.chart_builder.utils import ordered_unique, safe_number


def build_heatmap_option(data_result: DataResult, render_spec: RenderSpec) -> dict[str, object]:
    x_values = ordered_unique([str(row.get(render_spec.xField, "")) for row in data_result.rows if row.get(render_spec.xField) is not None])
    y_values = ordered_unique(
        [str(row.get(render_spec.categoryField, "")) for row in data_result.rows if row.get(render_spec.categoryField) is not None]
    )
    max_value = max((safe_number(row.get(render_spec.valueField)) for row in data_result.rows), default=0)
    return {
        "title": {"text": render_spec.title, "left": "center"},
        "tooltip": {"position": "top"},
        "grid": {"left": 72, "right": 96, "top": 88, "bottom": 48, "containLabel": True},
        "dataset": {"source": data_result.rows},
        "xAxis": {"type": "category", "name": render_spec.xField, "data": x_values},
        "yAxis": {"type": "category", "name": render_spec.categoryField, "data": y_values},
        "visualMap": {
            "min": 0,
            "max": max(max_value, 1),
            "orient": "vertical",
            "left": "right",
            "top": "middle",
            "calculable": True,
        },
        "series": [
            {
                "type": "heatmap",
                "encode": {"x": render_spec.xField, "y": render_spec.categoryField, "value": render_spec.valueField},
                "label": {"show": False},
                "emphasis": {"itemStyle": {"shadowBlur": 8, "shadowColor": "rgba(0, 0, 0, 0.25)"}},
            }
        ],
    }
