"""数据压缩工具——把大数据结构压缩为紧凑文本，减少 LLM 上下文占用。"""

from __future__ import annotations

import json
from typing import Any


def compact_tool_results(tool_results: list[dict[str, Any]], max_preview_rows: int = 10) -> str:
    """将完整 tool_results 压缩为紧凑文本，每条 tool 逐行展示，大数据截断。

    格式示例:
        bcm::get_attack_top | row_count 5
        [device_name, attack_count, attack_type]
        [Firewall-01, 320, DDoS]
        [Router-03, 280, SQLi]
        ...
        (5行, 仅展示前3行)
    """
    if not tool_results:
        return "无工具调用结果。"

    blocks: list[str] = []
    for result in tool_results:
        tool_name = result.get("tool_name") or "unknown"
        domain_id = result.get("domain_id") or "unknown"
        dataframe = result.get("dataframe", {})

        if not isinstance(dataframe, dict):
            summary = result.get("summary") or f"{tool_name} 返回非结构化数据。"
            blocks.append(f"{domain_id}::{tool_name} | 非结构化数据\n{summary}")
            continue

        columns = [column.get("name") for column in dataframe.get("columns", []) if isinstance(column, dict)]
        rows = dataframe.get("rows", [])
        row_count = dataframe.get("row_count", len(rows) if isinstance(rows, list) else 0)

        if row_count == 0:
            blocks.append(f"{domain_id}::{tool_name} | row_count 0\n[]\n[]")
            continue

        header = f"{domain_id}::{tool_name} | row_count {row_count}"
        columns_line = json.dumps(columns, ensure_ascii=False)
        row_lines: list[str] = []
        preview_rows = rows[:max_preview_rows] if isinstance(rows, list) else []
        for row in preview_rows:
            row_lines.append(json.dumps(row, ensure_ascii=False, default=str))

        if row_count > max_preview_rows:
            row_lines.append(f"...({row_count}行, 仅展示前{max_preview_rows}行)")

        block_lines = [header, columns_line] + row_lines
        blocks.append("\n".join(block_lines))

    return "\n\n".join(blocks)


def compact_description(description: Any, *, max_length: int = 300) -> str:
    """压缩 tool 描述，避免 prompt 被无关细节撑大。"""
    text = " ".join(str(description or "").split())
    if len(text) <= max_length:
        return text
    return f"{text[:max_length].rstrip()}..."