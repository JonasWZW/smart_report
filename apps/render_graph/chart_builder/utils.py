from collections import defaultdict
from typing import Any

from apps.render_graph.schemas import DataField


def first_field(fields: list[DataField], role: str) -> str | None:
    for field in fields:
        if field.role == role:
            return field.name
    return None


def first_numeric_field(fields: list[DataField]) -> str | None:
    for field in fields:
        if field.type == "number":
            return field.name
    return None


def second_dimension_field(fields: list[DataField], exclude: str | None) -> str | None:
    for field in fields:
        if field.name != exclude and field.role in {"dimension", "series"}:
            return field.name
    for field in fields:
        if field.name != exclude and field.type in {"string", "date"}:
            return field.name
    return None


def ordered_unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def safe_number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def name_value_data(rows: list[dict[str, Any]], category_field: str | None, value_field: str | None) -> list[dict[str, Any]]:
    if not category_field or not value_field:
        return []
    return [{"name": str(row.get(category_field, "")), "value": safe_number(row.get(value_field))} for row in rows]


def stacked_series_data(
    rows: list[dict[str, Any]],
    x_field: str | None,
    value_field: str | None,
    series_field: str | None,
) -> tuple[list[str], list[str], list[tuple[str, list[float]]]]:
    if not x_field or not value_field or not series_field:
        return [], [], []

    x_values = ordered_unique([str(row.get(x_field, "")) for row in rows])
    series_values = ordered_unique([str(row.get(series_field, "")) for row in rows])

    point_map: dict[tuple[str, str], float] = defaultdict(float)
    for row in rows:
        x_val = str(row.get(x_field, ""))
        s_val = str(row.get(series_field, ""))
        point_map[(s_val, x_val)] += safe_number(row.get(value_field))

    series_data: list[tuple[str, list[float]]] = []
    for s_val in series_values:
        values = [point_map.get((s_val, x_val), 0.0) for x_val in x_values]
        series_data.append((s_val, values))
    return x_values, series_values, series_data
