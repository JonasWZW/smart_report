from apps.render_graph.schemas import DataResult, RenderSpec
from apps.render_graph.chart_builder.utils import name_value_data, safe_number


def build_funnel_option(data_result: DataResult, render_spec: RenderSpec) -> dict[str, object]:
    series_data = sorted(
        name_value_data(data_result.rows, render_spec.categoryField, render_spec.valueField),
        key=lambda item: safe_number(item.get("value")),
        reverse=True,
    )
    return {
        "title": {"text": render_spec.title, "left": "center"},
        "tooltip": {"trigger": "item"},
        "legend": {"bottom": 0},
        "series": [
            {
                "type": "funnel",
                "left": "10%",
                "top": 72,
                "bottom": 40,
                "width": "80%",
                "minSize": "10%",
                "maxSize": "100%",
                "sort": "descending",
                "gap": 2,
                "label": {"show": True, "position": "inside"},
                "data": series_data,
            }
        ],
    }
