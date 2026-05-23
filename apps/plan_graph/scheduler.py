"""Plan Graph 的调度函数——prepare_next_step 决定队列如何推进。"""

from __future__ import annotations

from apps.logger import get_logger
from apps.plan_graph.helper import (
    ShouldAnalyze,
    build_final_answer,
    dependencies_satisfied,
    mark_step_running,
    needs_final_analysis,
)
from apps.plan_graph.state import GraphState, NextAction

LOGGER = get_logger("plan_graph.scheduler")


def prepare_next_step(
    state: GraphState,
    *,
    should_analyze: ShouldAnalyze | None = None,
) -> GraphState:
    """根据 plan_queue 队头准备 executor 需要的 current_step。"""
    plan_queue = state.get("plan_queue", [])
    if not plan_queue:
        next_action: NextAction = "analyze" if needs_final_analysis(state, should_analyze) else "finish"
        update: GraphState = {
            **state,
            "current_step": None,
            "next_action": next_action,
        }
        if next_action == "finish":
            update["final_answer"] = build_final_answer(update)
        return update

    next_step = plan_queue[0]
    if dependencies_satisfied(next_step, state.get("finished_steps", [])):
        update = {
            **state,
            "current_step": mark_step_running(next_step),
            "next_action": "execute",
        }
        LOGGER.info(
            "prepare_next_step: 准备执行 step_id={} domain={} depends_on={}",
            next_step["step_id"],
            next_step["domain_id"],
            next_step.get("depends_on", []),
        )
        return update

    update = {
        **state,
        "current_step": None,
        "next_action": "replan",
    }
    LOGGER.info(
        "prepare_next_step: 队头依赖不满足 step_id={} depends_on={}",
        next_step["step_id"],
        next_step.get("depends_on", []),
    )
    return update