# -*- coding: utf-8 -*-
"""Plan Graph 的 re-plan 节点——真正的决策中心。

re_plan 接管了原 executor 的 summarizer 功能：
1. 先判断是否应 END（validator 已拦截硬错误）
2. 调 summarizer 评估 objective 是否达成
3. 根据 StepSummary 决策：success / insert_before / fail
"""

from __future__ import annotations

from collections.abc import Callable
from inspect import isawaitable, signature
from typing import Any, cast

from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field, model_validator

from apps.config import get_settings
from apps.logger import get_logger
from apps.mcp_client import DomainToolRegistry
from apps.plan_graph.executor import _DOMAIN_REGISTRY
from apps.plan_graph.compress import compact_tool_results
from apps.plan_graph.format import (
    build_dependency_context,
    build_tool_facts,
)
from apps.plan_graph.helper import (
    ShouldAnalyze,
    assert_current_step_is_queue_head,
    build_final_answer,
    decide_next_action,
    dependencies_satisfied,
    fail_state,
    generate_insertion_step_id,
    get_finished_step_ids,
    move_current_step_to_finished,
    update_step_status,
)
from apps.plan_graph.prompt import (
    build_insertion_prompt,
    build_summarizer_prompt_with_compact_tool_results,
)
from apps.plan_graph.state import (
    ContextRequire,
    GraphState,
    NextAction,
    PlanExecutionResult,
    PlanStep,
    PlanStepStatus,
)

LOGGER = get_logger("plan_graph.replanner")

_MAX_INSERTIONS = 3


# ── StepSummary & ContextRequireOutput ────────────────────────────────────

class ContextRequireOutput(BaseModel):
    """当步骤因数据缺失无法完成目标时，描述缺口及建议补充方案。"""

    gaps: list[str] = Field(
        description="当前步骤无法满足目标的具体数据缺口描述。",
    )
    suggested_domains: list[str] = Field(
        description="建议的能力域 ID 列表，用于补充缺失上下文。必须来自已注册能力域。",
    )
    suggested_objectives: list[str] = Field(
        description="与 suggested_domains 对应的补充步骤目标描述，每个缺口一个目标。",
    )


class StepSummary(BaseModel):
    """计划步骤执行后的结构化摘要。"""

    answer: str = Field(description="面向当前计划步骤目标的直接回答，需包含具体数值、字段名和关键发现，不能只是说明已获取数据。")
    insufficient_context: bool = Field(
        default=False,
        description="是否因数据缺失导致当前步骤目标无法完成。True 时需同时填写 context_require。",
    )
    context_require: ContextRequireOutput | None = Field(
        default=None,
        description="仅当 insufficient_context=True 时填写，描述缺口及建议补充方案。",
    )

    @model_validator(mode="after")
    def _sync_insufficient_context(self) -> StepSummary:
        """当 context_require 有内容时，自动将 insufficient_context 设为 True。"""
        if self.context_require and self.context_require.gaps:
            self.insufficient_context = True
        return self


# ── Summarizer ────────────────────────────────────────────────────────────

def render_step_summary(summary: StepSummary) -> str:
    """把结构化 StepSummary 合成为写入 plan_result 的摘要文本。"""
    lines = [summary.answer.strip()]
    if summary.context_require and summary.context_require.gaps:
        lines.append("数据缺口:")
        lines.extend(summary.context_require.gaps)
        lines.append("需要补充上下文:")
        for gap in summary.context_require.gaps:
            lines.append(f"- {gap}")
    return "\n".join(line for line in lines if line)


def default_local_summary(tool_results: list[dict[str, Any]], agent_conclusion: str) -> StepSummary:
    """无 LLM summarizer 时的本地兜底摘要。"""
    if not tool_results and not agent_conclusion:
        return StepSummary(
            answer="未获取到工具数据。",
            insufficient_context=True,
            context_require=ContextRequireOutput(
                gaps=["当前步骤没有产生 tool_results。"],
                suggested_domains=[],
                suggested_objectives=[],
            ),
        )

    facts = [fact for result in tool_results for fact in build_tool_facts(result)]
    answer = agent_conclusion or f"已基于 {len(tool_results)} 次工具调用获取到结构化数据。"
    if not agent_conclusion and not facts:
        answer = "工具调用完成，但未提取到可用于回答的结构化数据事实。"
    if facts and not agent_conclusion:
        answer += "\n关键数据:\n" + "\n".join(facts)
    return StepSummary(answer=answer)


def get_summarizer_model() -> Any:
    """从 .env 配置创建 summarizer 使用的模型。"""
    settings = get_settings()
    model_name = settings.model_for_domain_agent()
    if not model_name:
        raise ValueError("请在 .env 配置 SMART_REPORT_MODEL 或 SMART_REPORT_DOMAIN_AGENT_MODEL。")
    LOGGER.info("创建 re_plan summarizer 模型: model={}", model_name)
    return init_chat_model(model_name, **settings.init_chat_model_kwargs())


async def summarize_step_result(
        user_input: str,
        step: PlanStep,
        dependency_context: dict[str, PlanExecutionResult],
        tool_results: list[dict[str, Any]],
        agent_conclusion: str,
        domain_catalog: list[dict[str, Any]] | None = None,
        remaining_steps: list[PlanStep] | None = None,
        *,
        model: Any | None = None,
) -> StepSummary:
    """调用 LLM 生成步骤级结构化摘要。"""
    if not tool_results and not agent_conclusion:
        return default_local_summary(tool_results, agent_conclusion)

    llm = model or get_summarizer_model()
    structured_llm = llm.with_structured_output(StepSummary)
    compact_data = compact_tool_results(tool_results)
    prompt = build_summarizer_prompt_with_compact_tool_results(
        user_input, step, dependency_context, agent_conclusion, compact_data,
        domain_catalog, remaining_steps,
    )
    LOGGER.warning(prompt)
    raw_summary = await structured_llm.ainvoke(
        [HumanMessage(content=prompt)]
    )
    summary = StepSummary.model_validate(raw_summary) if isinstance(raw_summary, dict) else raw_summary
    LOGGER.warning(summary)
    return summary


async def summarize_with_configured_model(
        user_input: str,
        step: PlanStep,
        dependency_context: dict[str, PlanExecutionResult],
        tool_results: list[dict[str, Any]],
        agent_conclusion: str,
        domain_catalog: list[dict[str, Any]] | None = None,
        remaining_steps: list[PlanStep] | None = None,
) -> StepSummary:
    """优先使用配置的模型做结构化摘要，缺少配置时退回本地摘要。"""
    LOGGER.info(
        "开始调用结构化 summarizer: step_id={} tool_count={} dependency_count={}",
        step["step_id"],
        len(tool_results),
        len(dependency_context),
    )
    return await summarize_step_result(
        user_input, step, dependency_context, tool_results, agent_conclusion,
        domain_catalog, remaining_steps,
    )


# ── Result builders ───────────────────────────────────────────────────────

def build_success_result_from_summary(
        step: PlanStep,
        summary: StepSummary,
        tool_results: list[dict[str, Any]],
        agent_conclusion: str,
) -> PlanExecutionResult:
    """基于 StepSummary 构造成功结果。"""
    return {
        "step_id": step["step_id"],
        "domain_id": step["domain_id"],
        "status": "success",
        "summary": render_step_summary(summary),
        "tool_results": tool_results,
        "error": None,
        "agent_conclusion": agent_conclusion,
    }


def build_insufficient_context_result_from_summary(
        step: PlanStep,
        summary: StepSummary,
        tool_results: list[dict[str, Any]],
        agent_conclusion: str,
) -> PlanExecutionResult:
    """基于 StepSummary 构造上下文不足结果。"""
    context_require: ContextRequire = {
        "gaps": summary.context_require.gaps,
        "suggested_domains": summary.context_require.suggested_domains,
        "suggested_objectives": summary.context_require.suggested_objectives,
    }
    return {
        "step_id": step["step_id"],
        "domain_id": step["domain_id"],
        "status": "failed",
        "summary": render_step_summary(summary),
        "tool_results": tool_results,
        "error": None,
        "agent_conclusion": agent_conclusion,
        "context_require": context_require,
    }


# ── Insertion ─────────────────────────────────────────────────────────────

class InsertionStepDraft(BaseModel):
    """LLM 生成的插入步骤草稿。"""

    domain_id: str = Field(description="能力域 ID，必须来自已注册能力域。")
    objective: str = Field(description="该步骤要完成的业务目标，用于补充上下文缺口。")
    gap_index: int = Field(description="对应 context_require.gaps 的索引，表明该步骤解决哪个缺口。")


class InsertionPlan(BaseModel):
    """LLM 生成的插入步骤计划。"""

    insertion_steps: list[InsertionStepDraft] = Field(
        description="需要插入到当前步骤之前的补充步骤列表，最多 3 个。",
    )
    replan_summary: str = Field(description="对补充计划的简要说明。")


def insert_steps_before_current(
    state: GraphState,
    insertion_plan: InsertionPlan,
) -> GraphState | None:
    """在当前步骤之前插入补充步骤。超过上限时返回 None 表示失败。"""
    current_step = state["current_step"]
    plan_queue = list(state.get("plan_queue", []))
    plan_result = dict(state.get("plan_result", {}))
    finished_steps = list(state.get("finished_steps", []))
    finished_step_ids = get_finished_step_ids(finished_steps)

    step_count = len(insertion_plan.insertion_steps)
    if step_count > _MAX_INSERTIONS:
        LOGGER.warning(
            "插入步骤数量超过上限: step_count={} max={} step_id={}",
            step_count, _MAX_INSERTIONS, current_step["step_id"],
        )
        return None

    original_finished_deps = [
        dep for dep in current_step.get("depends_on", [])
        if dep in finished_step_ids
    ]

    insertion_steps: list[PlanStep] = []
    for i, draft in enumerate(insertion_plan.insertion_steps):
        step_id = generate_insertion_step_id(current_step["step_id"], i + 1)
        if i == 0:
            depends_on = list(original_finished_deps)
        else:
            prev_insertion_id = generate_insertion_step_id(current_step["step_id"], i)
            depends_on = [prev_insertion_id] + list(original_finished_deps)
        insertion_step: PlanStep = {
            "step_id": step_id,
            "domain_id": draft.domain_id,
            "objective": draft.objective,
            "depends_on": depends_on,
            "status": "pending",
            "is_insertion": True,
        }
        insertion_steps.append(insertion_step)

    last_insertion_id = generate_insertion_step_id(current_step["step_id"], step_count)
    updated_current = dict(current_step)
    updated_current["depends_on"] = current_step.get("depends_on", []) + [last_insertion_id]
    updated_current["insertion_attempts"] = current_step.get("insertion_attempts", 0) + 1
    updated_current = cast(PlanStep, updated_current)

    if current_step["step_id"] in plan_result:
        del plan_result[current_step["step_id"]]

    remaining_queue = plan_queue[1:] if len(plan_queue) > 1 else []
    new_queue = insertion_steps + [updated_current] + remaining_queue

    LOGGER.info(
        "insert_before 完成: original_step={} insertion_count={} new_queue={}",
        current_step["step_id"],
        step_count,
        [step["step_id"] for step in new_queue],
    )

    return {
        "plan_queue": new_queue,
        "plan_result": plan_result,
        "current_step": None,
        "finished_steps": finished_steps,
    }


async def generate_insertion_steps(
    state: GraphState,
    current_step: PlanStep,
    context_require: ContextRequire,
    *,
    model: Any | None = None,
    registry: DomainToolRegistry | None = None,
) -> InsertionPlan | None:
    """调用 LLM 生成插入步骤。"""
    try:
        from apps.plan_graph.planner import build_domain_catalog, get_planner_model

        catalog = await build_domain_catalog(registry)
        catalog_dicts = [item.model_dump() for item in catalog]
        dependency_context = _build_dependency_context_for_insertion(state, current_step)
        llm = get_planner_model(model)
        structured_llm = llm.with_structured_output(InsertionPlan)
        prompt = build_insertion_prompt(
            state.get("user_input", ""),
            current_step,
            context_require,
            dependency_context,
            catalog_dicts,
        )
        raw_plan = await structured_llm.ainvoke([HumanMessage(content=prompt)])
        plan = InsertionPlan.model_validate(raw_plan) if isinstance(raw_plan, dict) else raw_plan
        LOGGER.info(
            "插入步骤生成完成: step_count={} summary={}",
            len(plan.insertion_steps),
            plan.replan_summary,
        )
        return plan
    except Exception as exc:  # noqa: BLE001
        LOGGER.opt(exception=True).warning("生成插入步骤失败: {}", exc)
        return None


def _build_dependency_context_for_insertion(
    state: GraphState,
    current_step: PlanStep,
) -> dict[str, PlanExecutionResult]:
    """为插入步骤构建依赖上下文。"""
    plan_result = state.get("plan_result", {})
    return {
        dependency_id: plan_result[dependency_id]
        for dependency_id in current_step.get("depends_on", [])
        if dependency_id in plan_result
    }


# ── Main re_plan node ────────────────────────────────────────────────────

async def run_replan_node(
    state: GraphState,
    *,
    should_analyze: ShouldAnalyze | None = None,
    insertion_generator: Any | None = None,
    summarizer_fn: Any | None = None,
) -> GraphState:
    """re_plan 决策中心：调 summarizer 评估结果，然后决策 success/insert/fail。"""
    if state.get("next_action") == "fail":
        LOGGER.info("re_plan 收到 fail 信号，终止流程。")
        return {"next_action": "fail"}

    queue_error = assert_current_step_is_queue_head(state)
    if queue_error:
        return fail_state(state, queue_error)

    current_step = state["current_step"]
    step_id = current_step["step_id"]
    result = state.get("plan_result", {}).get(step_id)

    LOGGER.info(
        "进入 re_plan: step_id={} domain={} queue_size={} finished_count={} result_status={}",
        step_id,
        current_step["domain_id"],
        len(state.get("plan_queue", [])),
        len(state.get("finished_steps", [])),
        result.get("status") if result else None,
    )

    dependency_context = build_dependency_context(state, current_step)
    tool_results = result.get("tool_results", []) if result else []
    agent_conclusion = result.get("agent_conclusion", "") if result else ""

    from apps.plan_graph.planner import build_domain_catalog
    domain_catalog_items = await build_domain_catalog(registry=_DOMAIN_REGISTRY, include_tools=False)
    domain_catalog = [item.model_dump() for item in domain_catalog_items]

    plan_queue = state.get("plan_queue", [])
    remaining_steps = list(plan_queue[1:]) if len(plan_queue) > 1 else []

    summarize = summarizer_fn or summarize_with_configured_model
    maybe_summary = _invoke_summarizer(
        summarize,
        state.get("user_input", ""),
        current_step,
        dependency_context,
        tool_results,
        agent_conclusion,
        domain_catalog,
        remaining_steps,
    )
    summary = await maybe_summary if isawaitable(maybe_summary) else maybe_summary
    LOGGER.info(
        "re_plan summarizer 完成: step_id={} insufficient_context={} context_require={}",
        step_id,
        summary.insufficient_context,
        summary.context_require,
    )

    if not summary.insufficient_context:
        plan_result = dict(state.get("plan_result", {}))
        plan_result[step_id] = build_success_result_from_summary(
            current_step, summary, tool_results, agent_conclusion,
        )
        moved_state = {**state, **move_current_step_to_finished(state, "success"), "plan_result": plan_result}
        from apps.plan_graph.scheduler import prepare_next_step
        prepared_state = prepare_next_step(moved_state, should_analyze=should_analyze)
        return prepared_state

    if not summary.context_require or not summary.context_require.gaps:
        return fail_state(state, f"步骤 {step_id} 标记为 insufficient_context 但缺少 context_require。")

    context_require: ContextRequire = {
        "gaps": summary.context_require.gaps,
        "suggested_domains": summary.context_require.suggested_domains,
        "suggested_objectives": summary.context_require.suggested_objectives,
    }
    gap_count = len(context_require.get("gaps", []))

    is_insertion = current_step.get("is_insertion", False)
    insertion_attempts = current_step.get("insertion_attempts", 0)

    if is_insertion:
        error = f"插入步骤 {step_id} 上下文仍不足，插入步骤不允许再次 insert，终止。"
        LOGGER.warning(error)
        plan_result = dict(state.get("plan_result", {}))
        plan_result[step_id] = build_insufficient_context_result_from_summary(
            current_step, summary, tool_results, agent_conclusion,
        )
        moved_state = {**state, **move_current_step_to_finished(state, "failed"), "plan_result": plan_result}
        return {**moved_state, "next_action": "fail", "errors": [*moved_state.get("errors", []), error]}

    if insertion_attempts >= 1:
        error = f"步骤 {step_id} 已尝试补充上下文但仍不足，终止。"
        LOGGER.warning(error)
        plan_result = dict(state.get("plan_result", {}))
        plan_result[step_id] = build_insufficient_context_result_from_summary(
            current_step, summary, tool_results, agent_conclusion,
        )
        moved_state = {**state, **move_current_step_to_finished(state, "failed"), "plan_result": plan_result}
        return {**moved_state, "next_action": "fail", "errors": [*moved_state.get("errors", []), error]}

    if gap_count > _MAX_INSERTIONS:
        error = f"步骤 {step_id} 上下文缺口过多({gap_count})，无法补充。"
        LOGGER.warning(error)
        plan_result = dict(state.get("plan_result", {}))
        plan_result[step_id] = build_insufficient_context_result_from_summary(
            current_step, summary, tool_results, agent_conclusion,
        )
        moved_state = {**state, **move_current_step_to_finished(state, "failed"), "plan_result": plan_result}
        return {**moved_state, "next_action": "fail", "errors": [*moved_state.get("errors", []), error]}

    generator = insertion_generator or generate_insertion_steps
    maybe_plan = generator(state, current_step, context_require)
    insertion_plan = await maybe_plan if isawaitable(maybe_plan) else maybe_plan

    if insertion_plan is None or len(insertion_plan.insertion_steps) > _MAX_INSERTIONS:
        error = f"步骤 {step_id} 无法生成有效的补充步骤。"
        LOGGER.warning(error)
        plan_result = dict(state.get("plan_result", {}))
        plan_result[step_id] = build_insufficient_context_result_from_summary(
            current_step, summary, tool_results, agent_conclusion,
        )
        moved_state = {**state, **move_current_step_to_finished(state, "failed"), "plan_result": plan_result}
        return {**moved_state, "next_action": "fail", "errors": [*moved_state.get("errors", []), error]}

    inserted_state = insert_steps_before_current(state, insertion_plan)
    if inserted_state is None:
        error = f"步骤 {step_id} 插入补充步骤失败。"
        LOGGER.warning(error)
        plan_result = dict(state.get("plan_result", {}))
        plan_result[step_id] = build_insufficient_context_result_from_summary(
            current_step, summary, tool_results, agent_conclusion,
        )
        moved_state = {**state, **move_current_step_to_finished(state, "failed"), "plan_result": plan_result}
        return {**moved_state, "next_action": "fail", "errors": [*moved_state.get("errors", []), error]}

    from apps.plan_graph.scheduler import prepare_next_step

    merged_state = {**state, **inserted_state}
    prepared_state = prepare_next_step(merged_state, should_analyze=should_analyze)
    LOGGER.info(
        "insert_before 完成: original_step={} insertion_count={} next_action={}",
        step_id,
        len(insertion_plan.insertion_steps),
        prepared_state.get("next_action"),
    )
    return prepared_state


def create_replan_node(*, should_analyze: ShouldAnalyze | None = None, insertion_generator: Any | None = None, summarizer_fn: Any | None = None) -> Any:
    """创建可直接挂到 LangGraph 的 re_plan 节点。"""

    async def node(state: GraphState) -> GraphState:
        return await run_replan_node(state, should_analyze=should_analyze, insertion_generator=insertion_generator, summarizer_fn=summarizer_fn)

    return node


async def replan_node(state: GraphState) -> GraphState:
    """默认 re_plan 节点入口。"""
    return await run_replan_node(state)


def _invoke_summarizer(
    summarizer: Any,
    user_input: str,
    current_step: PlanStep,
    dependency_context: dict[str, PlanExecutionResult],
    tool_results: list[dict[str, Any]],
    agent_conclusion: str,
    domain_catalog: list[dict[str, Any]],
    remaining_steps: list[PlanStep],
) -> Any:
    """兼容旧测试中的 5 参 summarizer，以及新实现中的扩展参数。"""
    try:
        params = signature(summarizer).parameters.values()
        positional_params = [
            param
            for param in params
            if param.kind in {param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD}
        ]
        has_varargs = any(param.kind == param.VAR_POSITIONAL for param in params)
    except (TypeError, ValueError):
        positional_params = []
        has_varargs = True

    if has_varargs or len(positional_params) >= 7:
        return summarizer(
            user_input,
            current_step,
            dependency_context,
            tool_results,
            agent_conclusion,
            domain_catalog,
            remaining_steps,
        )

    return summarizer(
        user_input,
        current_step,
        dependency_context,
        tool_results,
        agent_conclusion,
    )
