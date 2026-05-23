"""Plan Graph 的硬错误拦截节点。"""

from __future__ import annotations

from apps.logger import get_logger
from apps.plan_graph.state import GraphState

LOGGER = get_logger("plan_graph.validator")


async def run_validator_node(state: GraphState) -> GraphState:
    """拦截 executor 的硬错误；正常结果放行到 re_plan。"""
    current_step = state.get("current_step")
    if current_step is None:
        error = "validator 缺少 current_step，无法校验计划步骤。"
        LOGGER.warning(error)
        return {"next_action": "fail", "errors": [*state.get("errors", []), error]}

    step_id = current_step["step_id"]
    result = state.get("plan_result", {}).get(step_id)

    if result is None:
        error = f"计划步骤 {step_id} 缺少执行结果。"
        LOGGER.warning(error)
        return {"next_action": "fail", "errors": [*state.get("errors", []), error]}

    if result.get("status") == "failed" or result.get("error"):
        error = result.get("error") or f"计划步骤 {step_id} 执行失败。"
        LOGGER.warning("PlanStep 硬错误拦截: step_id={} error={}", step_id, error)
        return {"next_action": "fail", "errors": [*state.get("errors", []), error]}

    LOGGER.info("PlanStep 校验放行: step_id={} status={}", step_id, result.get("status"))
    return {"next_action": "replan"}


async def validator_node(state: GraphState) -> GraphState:
    """默认 validator 节点入口。"""
    return await run_validator_node(state)