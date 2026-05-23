"""Plan Graph 的原生 LangGraph 工作流组装。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from apps.logger import get_logger
from apps.plan_graph.analyzer import analyze_node
from apps.plan_graph.executor import executor_node
from apps.plan_graph.planner import plan_node
from apps.plan_graph.helper import ShouldAnalyze
from apps.plan_graph.replanner import create_replan_node
from apps.plan_graph.state import GraphState
from apps.plan_graph.validator import validator_node

LOGGER = get_logger("plan_graph.workflow")

Node = Callable[[GraphState], Any]


def should_analyze_default(state: GraphState) -> bool:
    """默认按 planner 写入的 need_analysis 决定是否进入分析节点。"""
    return bool(state.get("need_analysis"))


def route_next_action(state: GraphState) -> str:
    """根据 next_action 路由。"""
    next_action = state.get("next_action")
    LOGGER.info("route_next_action: next_action={}", next_action)
    if next_action == "execute":
        return "executor"
    if next_action == "replan":
        return "re_plan"
    if next_action == "analyze":
        return "analyze"
    if next_action in {"finish", "interrupt", "fail"}:
        return END
    LOGGER.warning("未知 next_action，终止流程: next_action={}", next_action)
    return END


def route_after_replan(state: GraphState) -> str:
    """re_plan 后根据 next_action 路由。"""
    return route_next_action(state)


def build_graph(
    *,
    plan: Node = plan_node,
    executor: Node = executor_node,
    validator: Node = validator_node,
    re_plan: Node | None = None,
    analyze: Node = analyze_node,
    should_analyze: ShouldAnalyze | None = None,
) -> Any:
    """构建 Plan Graph 工作流。"""
    builder = StateGraph(GraphState)
    replan_node = re_plan or create_replan_node(should_analyze=should_analyze)

    builder.add_node("plan", plan)
    builder.add_node("executor", executor)
    builder.add_node("validator", validator)
    builder.add_node("re_plan", replan_node)
    builder.add_node("analyze", analyze)

    builder.add_edge(START, "plan")
    builder.add_conditional_edges("plan", route_next_action)
    builder.add_edge("executor", "validator")
    builder.add_conditional_edges("validator", route_next_action)
    builder.add_conditional_edges("re_plan", route_after_replan)
    builder.add_edge("analyze", END)

    graph = builder.compile(checkpointer=InMemorySaver())
    LOGGER.info("Plan Graph 工作流构建完成")
    return graph