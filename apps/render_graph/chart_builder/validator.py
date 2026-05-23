from apps.render_graph.schemas import DataField, DataResult, RenderSpec


def validate_render_spec(data_result: DataResult, render_spec: RenderSpec) -> str | None:
    field_map = {field.name: field for field in data_result.fields}

    if render_spec.chartType in {"line", "stacked_line"}:
        missing = _missing_field(field_map, render_spec.xField, render_spec.yField)
        if missing:
            return f"Field '{missing}' does not exist; fell back to table."
        if not _is_numeric_like_field(data_result, field_map, render_spec.yField):
            return f"Field '{render_spec.yField}' does not contain numeric values; fell back to table."
        if render_spec.chartType == "stacked_line":
            missing_series = _missing_field(field_map, render_spec.seriesField)
            if missing_series:
                return f"Field '{missing_series}' does not exist; fell back to table."

    if render_spec.chartType in {"bar", "stacked_bar", "pie", "funnel"}:
        missing = _missing_field(field_map, render_spec.categoryField, render_spec.valueField)
        if missing:
            return f"Field '{missing}' does not exist; fell back to table."
        if not _is_numeric_like_field(data_result, field_map, render_spec.valueField):
            return f"Field '{render_spec.valueField}' does not contain numeric values; fell back to table."
        if render_spec.chartType == "stacked_bar":
            missing_series = _missing_field(field_map, render_spec.seriesField)
            if missing_series:
                return f"Field '{missing_series}' does not exist; fell back to table."

    if render_spec.chartType == "heatmap":
        missing = _missing_field(field_map, render_spec.xField, render_spec.categoryField, render_spec.valueField)
        if missing:
            return f"Field '{missing}' does not exist; fell back to table."
        if not _is_numeric_like_field(data_result, field_map, render_spec.valueField):
            return f"Field '{render_spec.valueField}' does not contain numeric values; fell back to table."

    return None


def _missing_field(field_map: dict[str, DataField], *names: str | None) -> str | None:
    for name in names:
        if not name or name not in field_map:
            return name or ""
    return None


def _is_numeric_like_field(
    data_result: DataResult,
    field_map: dict[str, DataField],
    field_name: str | None,
) -> bool:
    if not field_name or field_name not in field_map:
        return False
    if field_map[field_name].type == "number":
        return True

    checked = False
    for row in data_result.rows:
        value = row.get(field_name)
        if value is None or value == "":
            continue
        checked = True
        if isinstance(value, bool):
            return False
        try:
            float(value)
        except (TypeError, ValueError):
            return False
    return checked or not data_result.rows
