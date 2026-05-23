from apps.render_graph.schemas import DataResult


def build_table_option(data_result: DataResult) -> dict[str, object]:
    return {
        "type": "table",
        "columns": [field.name for field in data_result.fields],
        "rows": data_result.rows,
    }
