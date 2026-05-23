from apps.render_graph.schemas import DataResult, RenderSpec


def build_bar_option(data_result: DataResult, render_spec: RenderSpec) -> dict[str, object]:
    return {
        "title": {"text": render_spec.title, "left": "center"},
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "grid": {"left": 72, "right": 32, "top": 80, "bottom": 48, "containLabel": True},
        "dataset": {"source": data_result.rows},
        "xAxis": {"type": "category", "name": render_spec.categoryField},
        "yAxis": {"type": "value", "name": render_spec.valueField},
        "series": [
            {
                "type": "bar",
                "barMaxWidth": 42,
                "encode": {"x": render_spec.categoryField, "y": render_spec.valueField},
            }
        ],
    }
