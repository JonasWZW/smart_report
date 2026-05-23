from apps.render_graph.schemas import DataResult, RenderSpec


def build_line_option(data_result: DataResult, render_spec: RenderSpec) -> dict[str, object]:
    return {
        "title": {"text": render_spec.title, "left": "center"},
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 36},
        "grid": {"left": 56, "right": 32, "top": 88, "bottom": 56, "containLabel": True},
        "dataset": {"source": data_result.rows},
        "xAxis": {"type": "category", "name": render_spec.xField},
        "yAxis": {"type": "value", "name": render_spec.yField},
        "series": [
            {
                "type": "line",
                "smooth": True,
                "symbolSize": 8,
                "encode": {"x": render_spec.xField, "y": render_spec.yField},
                "markPoint": {"data": [{"type": "max", "name": "峰值"}]},
                "markLine": {"data": [{"type": "average", "name": "平均值"}]},
            }
        ],
    }
