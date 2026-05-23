"""Plan Graph 的最小调度状态定义。"""

from __future__ import annotations

from typing import Any, Literal, NotRequired, TypedDict


NextAction = Literal[
    "execute",
    "replan",
    "analyze",
    "finish",
    "interrupt",
    "fail",
]
PlanStepStatus = Literal["pending", "running", "success", "failed", "skipped"]
PlanResultStatus = Literal["success", "failed"]

NEXT_ACTIONS: tuple[NextAction, ...] = (
    "execute",
    "replan",
    "analyze",
    "finish",
    "interrupt",
    "fail",
)

PLAN_STEP_STATUSES: tuple[PlanStepStatus, ...] = (
    "pending",
    "running",
    "success",
    "failed",
    "skipped",
)

PLAN_RESULT_STATUSES: tuple[PlanResultStatus, ...] = (
    "success",
    "failed",
)


class ContextRequire(TypedDict):
    """当步骤执行结果不足以满足目标时，描述缺失的上下文需求。"""

    gaps: list[str]
    suggested_domains: list[str]
    suggested_objectives: list[str]


class PlanStep(TypedDict):
    """一个能力域级别的执行计划，不绑定具体 tool 参数。"""

    step_id: str
    domain_id: str
    objective: str
    depends_on: list[str]
    status: PlanStepStatus
    insertion_attempts: NotRequired[int]
    is_insertion: NotRequired[bool]


class PlanExecutionResult(TypedDict):
    """一个计划步骤执行后的结果。"""

    step_id: str
    domain_id: str
    status: PlanResultStatus
    summary: str
    tool_results: list[dict[str, Any]]
    error: str | None
    agent_conclusion: NotRequired[str]
    context_require: NotRequired[ContextRequire]


class GraphState(TypedDict, total=False):
    """Plan Graph 共享状态，只保留流程调度和依赖解析需要的信息。"""

    user_input: str
    plan_queue: list[PlanStep]
    finished_steps: list[PlanStep]
    current_step: PlanStep | None
    plan_result: dict[str, PlanExecutionResult]
    need_analysis: bool
    next_action: NextAction
    final_answer: str | None
    errors: list[str]