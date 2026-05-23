"""Thin orchestration wrapper: plan_graph GraphState → render_graph workflow."""

from __future__ import annotations

from typing import Any

from apps.plan_graph.state import GraphState
from apps.render_graph.workflow import build_render_graph


def build_render_output(
    state: GraphState,
    *,
    render_thread_id: str = "render-graph-default",
) -> list[dict[str, Any]]:
    """从 plan_graph 的 GraphState 调用 render_graph workflow，返回 reportSections。"""
    render_state = {
        "user_input": state.get("user_input", ""),
        "finished_steps": state.get("finished_steps", []),
        "plan_result": state.get("plan_result", {}),
    }
    graph = build_render_graph()
    result = graph.invoke(
        render_state,
        config={"configurable": {"thread_id": render_thread_id}},
    )
    return result.get("report_sections", [])


def build_report_sections(state: GraphState) -> list[dict[str, Any]]:
    return build_render_output(state)