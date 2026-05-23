"""格式转换工具——数据结构之间的格式转换、提取和组装。"""

from __future__ import annotations

import json
from typing import Any

from apps.plan_graph.compress import compact_tool_results, compact_description
from apps.plan_graph.state import GraphState, PlanExecutionResult, PlanStep

# ── Payload 解析 ──────────────────────────────────────────────────────────

def parse_tool_payload(content: Any) -> Any:
    """把 MCP tool 返回内容尽量解析成 JSON，解析失败则保留原始文本。"""
    if isinstance(content, list) and content and isinstance(content[0], dict) and "text" in content[0]:
        return parse_tool_payload(content[0]["text"])
    if isinstance(content, str):
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {"raw": content}
    return content


def normalize_dataframe_payload(payload: Any) -> dict[str, Any]:
    """把 tool payload 规范化为 DataFrame 结构（只含 columns/rows/row_count/empty）。"""
    if isinstance(payload, dict) and isinstance(payload.get("dataframe"), dict):
        dataframe = dict(payload["dataframe"])
        dataframe.setdefault("row_count", len(dataframe.get("rows", [])))
        dataframe.setdefault("empty", dataframe.get("row_count", 0) == 0)
        return dataframe
    if isinstance(payload, dict) and "columns" in payload and "rows" in payload:
        dataframe = dict(payload)
        dataframe.setdefault("row_count", len(dataframe.get("rows", [])))
        dataframe.setdefault("empty", dataframe["row_count"] == 0)
        return dataframe
    if isinstance(payload, dict) and isinstance(payload.get("data_result"), dict):
        data_result = payload["data_result"]
        return {
            "columns": data_result.get("columns", []),
            "rows": data_result.get("rows", []),
            "row_count": data_result.get("row_count", len(data_result.get("rows", []))),
            "empty": data_result.get("empty", len(data_result.get("rows", [])) == 0),
        }
    return {"columns": [], "rows": [], "row_count": 0, "empty": True}


# ── Agent 消息提取 ────────────────────────────────────────────────────────

def collect_tool_results(messages: list[Any], domain_id: str | None = None) -> list[dict[str, Any]]:
    """从 Agent 消息中提取 tool call，并在执行层补充上下文信息。"""
    tool_calls: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    for message in messages:
        for call in getattr(message, "tool_calls", []) or []:
            call_id = call.get("id")
            if call_id:
                tool_call_info = {
                    "tool_name": call.get("name"),
                    "arguments": call.get("args") or {},
                }
                if domain_id is not None:
                    tool_call_info["domain_id"] = domain_id
                tool_calls[call_id] = tool_call_info

    for message in messages:
        if getattr(message, "type", None) != "tool":
            continue
        call_id = getattr(message, "tool_call_id", None)
        result = dict(tool_calls.get(call_id, {"tool_call_id": call_id}))
        dataframe = normalize_dataframe_payload(parse_tool_payload(getattr(message, "content", "")))
        result["status"] = "success"
        result["dataframe"] = dataframe
        results.append(result)
    return results


def extract_agent_conclusion(messages: list[Any]) -> str:
    """从 Agent 消息中提取最后一条 AI message 的内容作为 agent_conclusion。"""
    from langchain_core.messages import AIMessage
    for message in reversed(messages):
        if isinstance(message, AIMessage) and message.content:
            return message.content
    return ""


# ── DataFrame 事实提取 ────────────────────────────────────────────────────

def dataframe_rows_as_dicts(columns: list[Any], rows: Any) -> list[dict[str, Any]]:
    """把 DataFrame rows 转成 dict，便于生成摘要事实。"""
    if not isinstance(rows, list):
        return []
    result: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, list):
            continue
        item = {
            str(column): row[index]
            for index, column in enumerate(columns)
            if column is not None and index < len(row)
        }
        result.append(item)
    return result


def build_tool_facts(tool_result: dict[str, Any]) -> list[str]:
    """基于真实 tool dataframe 构造数据事实列表。"""
    tool_name = tool_result.get("tool_name") or "tool"
    dataframe = tool_result.get("dataframe", {})
    if not isinstance(dataframe, dict):
        return [tool_result.get("summary") or f"{tool_name} 返回非结构化数据。"]

    rows = dataframe.get("rows", [])
    columns = [column.get("name") for column in dataframe.get("columns", []) if isinstance(column, dict)]
    row_count = dataframe.get("row_count", len(rows) if isinstance(rows, list) else 0)
    if not rows:
        return [f"{tool_name} 返回 0 行数据。"]

    facts = [f"{tool_name} 返回 {row_count} 行数据，字段为 {columns}。"]
    row_dicts = dataframe_rows_as_dicts(columns, rows)
    facts.extend(build_numeric_facts(tool_name, row_dicts))
    preview_rows = row_dicts[:3]
    if preview_rows:
        facts.append(f"{tool_name} 前 {len(preview_rows)} 行样例为 {preview_rows}。")
    return facts


def build_numeric_facts(tool_name: str, row_dicts: list[dict[str, Any]]) -> list[str]:
    """从数值列和日期列生成通用事实。"""
    if not row_dicts:
        return []

    facts: list[str] = []
    date_key = next((key for key in row_dicts[0] if "date" in key.lower() or key.lower() in {"day", "time"}), None)
    if date_key:
        dates = [row.get(date_key) for row in row_dicts if row.get(date_key) is not None]
        if dates:
            facts.append(f"{tool_name} 时间范围为 {dates[0]} 至 {dates[-1]}。")

    numeric_keys = [
        key
        for key, value in row_dicts[0].items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    ]
    for key in numeric_keys[:4]:
        values = [row.get(key) for row in row_dicts if
                  isinstance(row.get(key), (int, float)) and not isinstance(row.get(key), bool)]
        if not values:
            continue
        total = sum(values)
        max_value = max(values)
        max_index = values.index(max_value)
        first_value = values[0]
        last_value = values[-1]
        peak_suffix = ""
        if date_key and max_index < len(row_dicts):
            peak_suffix = f"，峰值出现在 {row_dicts[max_index].get(date_key)}"
        facts.append(f"{key} 合计 {total}，起止值 {first_value}->{last_value}，峰值 {max_value}{peak_suffix}。")
    return facts


def build_tool_fact_summary(tool_result: dict[str, Any]) -> str:
    """基于真实 tool dataframe 构造包含数据事实的本地摘要。"""
    facts = build_tool_facts(tool_result)
    return "；".join(facts) if facts else f"{tool_result.get('tool_name') or 'tool'} 未返回可摘要的数据事实。"


# ── 依赖上下文格式化 ──────────────────────────────────────────────────────

def format_dependency_context(dependency_context: dict[str, PlanExecutionResult]) -> str:
    """把依赖步骤结果格式化成 domain agent 可读的上下文。"""
    if not dependency_context:
        return "无前置步骤结果。"

    compact_context: dict[str, dict[str, Any]] = {}
    for step_id, result in dependency_context.items():
        tool_results = result.get("tool_results", [])
        compact_context[step_id] = {
            "domain_id": result.get("domain_id"),
            "status": result.get("status"),
            "summary": result.get("summary"),
            "tool_results": compact_tool_results(tool_results),
            "error": result.get("error"),
        }
    return json.dumps(compact_context, ensure_ascii=False, indent=2, default=str)


def build_dependency_context(state: GraphState, step: PlanStep) -> dict[str, PlanExecutionResult]:
    """根据当前步骤依赖，从 plan_result 中提取前置步骤执行结果。"""
    plan_result = state.get("plan_result", {})
    return {
        dependency_id: plan_result[dependency_id]
        for dependency_id in step.get("depends_on", [])
        if dependency_id in plan_result
    }


# ── 步骤上下文渲染 ────────────────────────────────────────────────────────

def render_step_context(step: PlanStep, result: PlanExecutionResult | None) -> str:
    """把步骤和执行结果渲染为 LLM 易读的结构化文本段落。"""
    step_id = step["step_id"]
    domain_id = step["domain_id"]
    objective = step["objective"]
    depends_on = step.get("depends_on", [])
    header = f"步骤 {step_id} ({domain_id})"
    dep_text = f", 依赖: {depends_on}" if depends_on else ""

    if result is None:
        return (
            f"{header}{dep_text}:\n"
            f"  目标: {objective}\n"
            f"  状态: {step.get('status', 'unknown')}\n"
            f"  摘要: 无执行结果。\n"
            f"  工具数据: 无工具调用结果。"
        )

    status = result.get("status", "unknown")
    summary = result.get("summary") or "无摘要。"
    tool_data = compact_tool_results(result.get("tool_results", []))
    error = result.get("error")

    lines = [
        f"{header}{dep_text}:",
        f"  目标: {objective}",
        f"  状态: {status}",
        f"  摘要: {summary}",
    ]
    if error:
        lines.append(f"  错误: {error}")
    lines.append(f"  工具数据:\n{tool_data}")
    return "\n".join(lines)


def build_analysis_prompt_text(state: GraphState) -> str:
    """构造最终分析的结构化文本上下文，供 LLM 直接阅读。"""
    user_input = state.get("user_input", "") or "未提供"
    plan_result = state.get("plan_result", {})
    finished_steps = state.get("finished_steps", [])
    errors = state.get("errors", [])

    parts = [
        f"用户需求:\n{user_input}",
    ]

    if finished_steps:
        step_texts = [
            render_step_context(step, plan_result.get(step["step_id"]))
            for step in finished_steps
        ]
        parts.append("已完成的计划步骤:\n\n" + "\n\n".join(step_texts))

    if errors:
        parts.append("执行错误:\n" + "\n".join(f"- {error}" for error in errors))

    return "\n\n".join(parts)


# ── 日志轻量结构 ──────────────────────────────────────────────────────────

def tool_result_log_rows(tool_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把 tool 结果整理成适合日志打印的轻量结构。"""
    rows: list[dict[str, Any]] = []
    for result in tool_results:
        dataframe = result.get("dataframe", {})
        rows.append(
            {
                "tool_name": result.get("tool_name"),
                "status": result.get("status"),
                "row_count": dataframe.get("row_count") if isinstance(dataframe, dict) else None,
                "empty": dataframe.get("empty") if isinstance(dataframe, dict) else None,
            }
        )
    return rows


def dependency_context_log_rows(dependency_context: dict[str, PlanExecutionResult]) -> list[dict[str, Any]]:
    """把依赖上下文整理成适合日志打印的轻量结构。"""
    return [
        {
            "step_id": step_id,
            "domain_id": result.get("domain_id"),
            "status": result.get("status"),
            "summary": result.get("summary"),
            "tool_count": len(result.get("tool_results", [])),
        }
        for step_id, result in dependency_context.items()
    ]