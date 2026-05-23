"""通用工具 + 共享类型——被多处引用的状态操作、结果构造、队列管理。"""

from __future__ import annotations

from typing import Any, cast

from apps.plan_graph.state import (
    ContextRequire,
    GraphState,
    NextAction,
    PlanExecutionResult,
    PlanStep,
    PlanStepStatus,
)


# ── 共享类型 ──────────────────────────────────────────────────────────────

ShouldAnalyze = dict[str, Any] | bool


# ── 步骤状态和队列操作 ────────────────────────────────────────────────────

def get_finished_step_ids(finished_steps: list[PlanStep]) -> set[str]:
    """从已完成步骤队列中提取 step_id 集合。"""
    return {step["step_id"] for step in finished_steps}


def dependencies_satisfied(step: PlanStep, finished_steps: list[PlanStep]) -> bool:
    """判断步骤依赖是否都已经完成。"""
    finished_step_ids = get_finished_step_ids(finished_steps)
    return all(dependency in finished_step_ids for dependency in step.get("depends_on", []))


def update_step_status(step: PlanStep, status: PlanStepStatus) -> PlanStep:
    """复制 PlanStep 并更新执行状态。"""
    updated = dict(step)
    updated["status"] = status
    return cast(PlanStep, updated)


def mark_step_running(step: PlanStep) -> PlanStep:
    """复制计划步骤并标记为 running。"""
    return update_step_status(step, "running")


def assert_current_step_is_queue_head(state: GraphState) -> str | None:
    """校验 current_step 是否为 plan_queue 队头，返回错误信息。"""
    current_step = state.get("current_step")
    plan_queue = state.get("plan_queue", [])
    if current_step is None:
        return "re_plan 缺少 current_step，无法移动计划队列。"
    if not plan_queue:
        return f"re_plan 发现计划队列为空，但 current_step={current_step['step_id']} 仍存在。"
    if plan_queue[0]["step_id"] != current_step["step_id"]:
        return (
            "re_plan 队列状态不一致: "
            f"current_step={current_step['step_id']} queue_head={plan_queue[0]['step_id']}"
        )
    return None


def move_current_step_to_finished(state: GraphState, status: PlanStepStatus) -> GraphState:
    """把 plan_queue 队头出队，并追加到 finished_steps。"""
    current_step = state["current_step"]
    plan_queue = list(state.get("plan_queue", []))
    finished_steps = list(state.get("finished_steps", []))
    finished_steps.append(update_step_status(current_step, status))

    return {
        "plan_queue": plan_queue[1:],
        "finished_steps": finished_steps,
        "current_step": None,
    }


def generate_insertion_step_id(original_step_id: str, index: int) -> str:
    """生成插入步骤的唯一 ID。"""
    return f"{original_step_id}_pre_{index}"


# ── 依赖检查 ──────────────────────────────────────────────────────────────

def find_missing_dependency_results(state: GraphState, step: PlanStep) -> list[str]:
    """找出当前步骤声明依赖但 plan_result 中不存在的步骤。"""
    plan_result = state.get("plan_result", {})
    return [
        dependency_id
        for dependency_id in step.get("depends_on", [])
        if dependency_id not in plan_result
    ]


# ── 结果构造 ──────────────────────────────────────────────────────────────

def build_success_result(
        step: PlanStep,
        *,
        tool_results: list[dict[str, Any]],
        agent_conclusion: str,
) -> PlanExecutionResult:
    """构造成功的计划步骤执行结果。"""
    return {
        "step_id": step["step_id"],
        "domain_id": step["domain_id"],
        "status": "success",
        "summary": agent_conclusion,
        "tool_results": tool_results,
        "error": None,
        "agent_conclusion": agent_conclusion,
    }


def build_failed_result(step: PlanStep, error: str) -> PlanExecutionResult:
    """构造失败的计划步骤执行结果。"""
    return {
        "step_id": step["step_id"],
        "domain_id": step["domain_id"],
        "status": "failed",
        "summary": "",
        "tool_results": [],
        "error": error,
    }


def apply_step_result(state: GraphState, result: PlanExecutionResult) -> GraphState:
    """把执行结果写入 plan_result，流转到 validator。"""
    plan_result = dict(state.get("plan_result", {}))
    plan_result[result["step_id"]] = result
    errors = list(state.get("errors", []))
    if result.get("error"):
        errors.append(result["error"] or "")
    return {
        "plan_result": plan_result,
        "errors": errors,
    }


# ── 决策 ────────────────────────────────────────────────────────────────────

def decide_next_action(
    state: GraphState,
    *,
    should_analyze: ShouldAnalyze | None = None,
) -> NextAction:
    """根据剩余队列和依赖状态决定下一步动作。"""
    plan_queue = state.get("plan_queue", [])
    if not plan_queue:
        next_action: NextAction = "analyze" if should_analyze and should_analyze(state) else "finish"
        return next_action

    next_step = plan_queue[0]
    if dependencies_satisfied(next_step, state.get("finished_steps", [])):
        return "execute"
    return "replan"


def fail_state(state: GraphState, error: str) -> GraphState:
    """构造 re_plan 失败状态。"""
    return {
        "next_action": "fail",
        "errors": [*state.get("errors", []), error],
    }


def needs_final_analysis(state: GraphState, should_analyze: ShouldAnalyze | None = None) -> bool:
    """判断计划完成后是否需要进入最终分析节点。"""
    if should_analyze is not None:
        return should_analyze(state)
    return bool(state.get("need_analysis"))


# ── 本地兜底回答 ──────────────────────────────────────────────────────────

def build_final_answer(state: GraphState) -> str:
    """在没有分析节点时，基于计划执行结果生成简单最终回答。"""
    finished_steps = state.get("finished_steps", [])
    plan_result = state.get("plan_result", {})
    if not finished_steps:
        return "未执行任何计划步骤。"

    lines: list[str] = []
    for step in finished_steps:
        result = plan_result.get(step["step_id"])
        if result is None:
            lines.append(f"{step['step_id']}({step['domain_id']}): 无执行结果。")
            continue
        if result.get("status") == "success":
            summary = result.get("summary") or "已完成。"
            lines.append(f"{step['step_id']}({step['domain_id']}): {summary}")
        else:
            error = result.get("error") or "未知错误。"
            lines.append(f"{step['step_id']}({step['domain_id']}): 失败，原因: {error}")
    return "\n".join(lines)


# ── Planner 目录格式化 ────────────────────────────────────────────────────

def format_domain_catalog(catalog: list[Any]) -> str:
    """把能力域目录格式化为 planner prompt。"""
    blocks: list[str] = []
    for item in catalog:
        domain_id = item.domain_id if hasattr(item, "domain_id") else item.get("domain_id")
        description = item.description if hasattr(item, "description") else item.get("description")
        tools = item.tools if hasattr(item, "tools") else item.get("tools", [])
        tool_lines = [
            f"  - {tool.name}: {tool.description or '无描述'}" if hasattr(tool, "name")
            else f"  - {tool.get('name')}: {tool.get('description', '无描述')}"
            for tool in tools
            if (hasattr(tool, "name") and tool.name) or (isinstance(tool, dict) and tool.get("name"))
        ]
        tools_text = "\n".join(tool_lines) if tool_lines else "  - 暂无 tool 摘要"
        blocks.append(
            f"- {domain_id}: {description}\n"
            f"  tools:\n{tools_text}"
        )
    return "\n".join(blocks)