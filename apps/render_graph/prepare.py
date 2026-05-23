"""Prepare node: 从 plan_graph 输出中提取、分组、解析 DataResult。

按 tool_name 分组（而非列结构签名），同一 tool 返回多个 dataframe 时行数据拼接去重。
每个分组保留 arguments（调用参数），供 LLM 生成标题/描述时参考。
"""

from __future__ import annotations

import json
from typing import Any

from apps.logger import get_logger
from apps.render_graph.schemas import (
    DataField,
    DataGroup,
    DataResult,
    DataShape,
    FieldRole,
    FieldType,
    _safe_number,
)

LOGGER = get_logger("render_graph.prepare")


def prepare_data_results(
    finished_steps: list[dict[str, Any]],
    plan_result: dict[str, dict[str, Any]],
) -> dict[str, list[DataResult]]:
    """遍历 finished_steps，为每个 success step 生成 DataResult 列表。

    Returns: step_id → list[DataResult]
    """
    data_groups: dict[str, list[DataResult]] = {}
    skipped = 0

    for step in finished_steps:
        step_id = str(step.get("step_id") or "")
        result = plan_result.get(step_id)
        if not result or result.get("status") != "success":
            skipped += 1
            LOGGER.info("跳过 step {}: status={}", step_id, result.get("status") if result else "missing")
            continue

        groups = _group_dataframes(result.get("tool_results", []))
        LOGGER.info("step {}: dataframe 分组数={}", step_id, len(groups))

        if not groups:
            LOGGER.info("step {}: 无 dataframe 数据", step_id)
            data_groups[step_id] = []
            continue

        data_results = [
            _group_to_data_result(step, group, index=index)
            for index, group in enumerate(groups, start=1)
        ]
        data_groups[step_id] = data_results

    if skipped:
        LOGGER.info("跳过了 {} 个非 success step", skipped)
    return data_groups


def _group_dataframes(tool_results: list[dict[str, Any]]) -> list[DataGroup]:
    """按 tool_name 分组，同 tool 多 dataframe 行数据拼接去重。

    每个 group 保留 arguments，供后续 LLM 生成标题/描述时参考。
    """
    grouped: dict[str, DataGroup] = {}

    for tool_result in tool_results:
        dataframe = tool_result.get("dataframe")
        if not isinstance(dataframe, dict):
            continue

        columns = _normalize_columns(dataframe.get("columns"))
        if not columns:
            continue
        rows = [row for row in dataframe.get("rows", []) if isinstance(row, list)]
        if not rows:
            continue

        tool_name = str(tool_result.get("tool_name") or "unknown")
        if tool_name not in grouped:
            grouped[tool_name] = DataGroup(
                tool_name=tool_name,
                columns=columns,
                rows=[],
                arguments=[],
            )

        group = grouped[tool_name]
        # 拼接行数据（同 tool 可能返回多页结果）
        updated_rows = list(group.rows) + rows
        grouped[tool_name] = DataGroup(
            tool_name=group.tool_name,
            columns=group.columns,
            rows=_dedupe_rows(updated_rows),
            arguments=group.arguments + (_extract_arguments(tool_result)),
        )

    return list(grouped.values())


def _extract_arguments(tool_result: dict[str, Any]) -> list[dict[str, Any]]:
    arguments = tool_result.get("arguments")
    if isinstance(arguments, dict):
        # 注入 tool_name 到 arguments，供下游提取 sourceTools
        enriched = {**arguments, "_tool_name": str(tool_result.get("tool_name") or "unknown")}
        return [enriched]
    return []


def _group_to_data_result(step: dict[str, Any], group: DataGroup, *, index: int) -> DataResult:
    """DataGroup → DataResult（字段推断 + 形态推断）。

    arguments 从 group 传入 DataResult，贯穿到 LLM render 阶段。
    """
    columns = group.columns
    rows_list = group.rows
    rows = _rows_to_dicts(columns, rows_list)
    roles = _infer_field_roles(columns)
    fields = [
        DataField(name=column["name"], type=column["type"], role=roles[idx])
        for idx, column in enumerate(columns)
    ]
    shape = _infer_data_shape(columns, roles, rows)
    return DataResult(
        dataResultId=f"dr_{step['step_id']}_{index}",
        shape=shape,
        fields=fields,
        rows=rows,
        arguments=group.arguments,
    )


def _normalize_columns(columns: Any) -> list[dict[str, str]]:
    if not isinstance(columns, list):
        return []
    normalized: list[dict[str, str]] = []
    for idx, column in enumerate(columns):
        if not isinstance(column, dict):
            continue
        name = str(column.get("name") or f"field_{idx}")
        normalized.append({"name": name, "type": _normalize_field_type(column.get("type"))})
    return normalized


def _normalize_field_type(field_type: Any) -> str:
    normalized = str(field_type or "").strip().lower()
    if normalized in {"number", "date", "string"}:
        return normalized
    if normalized in {"integer", "float", "double", "decimal"}:
        return "number"
    if normalized in {"datetime", "timestamp"}:
        return "date"
    return "string"


def _rows_to_dicts(columns: list[dict[str, str]], rows: list[list[Any]]) -> list[dict[str, Any]]:
    field_names = [column["name"] for column in columns]
    return [
        {field_names[idx]: row[idx] if idx < len(row) else None for idx in range(len(field_names))}
        for row in rows
    ]


def _infer_field_roles(columns: list[dict[str, str]]) -> list[FieldRole]:
    """number→metric, 非number→dimension, 第2个dimension→series。"""
    roles: list[FieldRole] = []
    dimension_indexes: list[int] = []
    for idx, column in enumerate(columns):
        if column["type"] == "number":
            roles.append("metric")
        else:
            roles.append("dimension")
            dimension_indexes.append(idx)
    if len(dimension_indexes) >= 2:
        roles[dimension_indexes[1]] = "series"
    return roles


def _infer_data_shape(
    columns: list[dict[str, str]],
    roles: list[FieldRole],
    rows: list[dict[str, Any]],
) -> DataShape:
    if not rows:
        return "table"
    metric_count = sum(1 for role in roles if role == "metric")
    dimension_count = sum(1 for role in roles if role in {"dimension", "series"})
    if columns and columns[0]["type"] == "date" and metric_count >= 1 and len(rows) > 1:
        return "time_series"
    if dimension_count == 1 and metric_count <= 2 and 2 <= len(rows) <= 10:
        return "distribution"
    if dimension_count >= 2 and metric_count == 1:
        return "heatmap_matrix"
    if metric_count >= 1 and len(rows) > 1:
        return "category_rank"
    return "table"


def _dedupe_rows(rows: list[list[Any]]) -> list[list[Any]]:
    result: list[list[Any]] = []
    seen: set[str] = set()
    for row in rows:
        key = json.dumps(row, ensure_ascii=False, default=str)
        if key in seen:
            continue
        seen.add(key)
        result.append(row)
    return result