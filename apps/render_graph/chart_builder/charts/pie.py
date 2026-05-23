from apps.render_graph.schemas import DataResult, RenderSpec
from apps.render_graph.chart_builder.utils import name_value_data


def build_pie_option(data_result: DataResult, render_spec: RenderSpec) -> dict[str, object]:
    return {
        "title": {"text": render_spec.title, "left": "center"},
        "tooltip": {"trigger": "item"},
        "legend": {"bottom": 0},
        "series": [
            {
                "type": "pie",
                "radius": ["40%", "68%"],
                "data": name_value_data(data_result.rows, render_spec.categoryField, render_spec.valueField),
                "label": {"formatter": "{b}: {d}%"},
            }
        ],
    }
