"""Plan Graph 状态美化打印工具。"""

from __future__ import annotations

from typing import Any

from apps.plan_graph.state import GraphState, PlanExecutionResult, PlanStep

_MAX_TEXT_LEN = 200


def _truncate(text: str | None, max_len: int = _MAX_TEXT_LEN) -> str:
    """截断长文本，保留前 max_len 字符。"""
    if text is None:
        return "None"
    if len(text) <= max_len:
        return text
    return f"{text[:max_len].rstrip()}..."


def format_step(step: PlanStep | None) -> str:
    """格式化单个 PlanStep。"""
    if step is None:
        return "None"
    return (
        f"{step['step_id']} | domain={step['domain_id']} | status={step['status']} | "
        f"depends_on={step.get('depends_on', [])} | objective={_truncate(step['objective'])}"
    )


def format_step_list(steps: list[PlanStep]) -> list[str]:
    """格式化 PlanStep 列表。"""
    if not steps:
        return ["  (empty)"]
    return [f"  {index}. {format_step(step)}" for index, step in enumerate(steps, start=1)]


def format_result_brief(result: PlanExecutionResult) -> str:
    """格式化 PlanExecutionResult 的简要信息，只保留状态和结论。"""
    tool_count = len(result.get("tool_results", []))
    return (
        f"{result['step_id']} | domain={result['domain_id']} | status={result['status']} | "
        f"tool_count={tool_count} | error={result.get('error')} | "
        f"summary={_truncate(result.get('summary'))}"
    )


def format_plan_result_brief(plan_result: dict[str, PlanExecutionResult]) -> list[str]:
    """格式化 plan_result 摘要，不展开 tool_results 详情。"""
    if not plan_result:
        return ["  (empty)"]
    return [f"  - {format_result_brief(result)}" for result in plan_result.values()]


def pretty_state(state: GraphState, *, title: str = "PlanGraph State") -> str:
    """美观打印 GraphState 流程决策关键信息，用于日志排查。"""
    lines: list[str] = [
        f"==========++ {title} ++==========",
        f"[next_action]: {state.get('next_action')}",
        f"[need_analysis]: {state.get('need_analysis')}",
        f"[user_input]: {_truncate(state.get('user_input', ''))}",
        f"[current_step]: {format_step(state.get('current_step'))}",
        "[plan_queue]:",
        *format_step_list(state.get("plan_queue", [])),
        "[finished_steps]:",
        *format_step_list(state.get("finished_steps", [])),
        "[plan_result]:",
        *format_plan_result_brief(state.get("plan_result", {})),
        f"[errors]: {state.get('errors', [])}",
        f"[final_answer]: {_truncate(state.get('final_answer'))}",
        "=" * (len(title) + 21),
    ]
    return "\n".join(lines)


def state_brief(state: GraphState) -> dict[str, Any]:
    """把 GraphState 压缩成适合结构化日志的轻量摘要。"""
    return {
        "next_action": state.get("next_action"),
        "need_analysis": state.get("need_analysis", False),
        "current_step": state.get("current_step", {}).get("step_id") if state.get("current_step") else None,
        "plan_queue": [step["step_id"] for step in state.get("plan_queue", [])],
        "finished_steps": [step["step_id"] for step in state.get("finished_steps", [])],
        "plan_result": list(state.get("plan_result", {})),
        "error_count": len(state.get("errors", [])),
    }
