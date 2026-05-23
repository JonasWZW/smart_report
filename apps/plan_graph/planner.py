"""Plan Graph 的计划生成节点。"""

from __future__ import annotations

from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field, field_validator

from apps.config import get_settings
from apps.logger import get_logger
from apps.mcp_client import DomainToolRegistry
from apps.plan_graph.compress import compact_description
from apps.plan_graph.helper import format_domain_catalog
from apps.plan_graph.prompt import build_plan_messages
from apps.plan_graph.scheduler import prepare_next_step
from apps.plan_graph.state import GraphState, PlanStep

LOGGER = get_logger("plan_graph.planner")
_DOMAIN_REGISTRY = DomainToolRegistry()


class ToolBrief(BaseModel):
    """供 planner 使用的 tool 简要信息，不包含完整参数 schema。"""

    name: str = Field(description="工具名称。")
    description: str = Field(default="", description="工具能力摘要。")


def tool_to_brief(tool: Any) -> ToolBrief:
    """把 LangChain tool 转成 planner 需要的轻量描述。"""
    return ToolBrief(
        name=str(getattr(tool, "name", "")).strip(),
        description=compact_description(getattr(tool, "description", "")),
    )


class DomainCatalogItem(BaseModel):
    """供 planner 使用的能力域目录项。"""

    domain_id: str = Field(description="能力域 ID。")
    description: str = Field(description="能力域整体描述。")
    tools: list[ToolBrief] = Field(default_factory=list, description="该能力域下的 tool 简要信息。")


class PlannerStepDraft(BaseModel):
    """LLM 生成的计划步骤草稿，执行状态由系统补充。"""

    step_id: str = Field(description="计划步骤唯一 ID，例如 step_1。")
    domain_id: str = Field(description="需要调用的能力域 ID。")
    objective: str = Field(description="该步骤要完成的业务目标。")
    depends_on: list[str] = Field(default_factory=list, description="依赖的前置 step_id 列表。")

    @field_validator("step_id", "domain_id", "objective")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("depends_on")
    @classmethod
    def normalize_dependencies(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for value in values:
            dependency = value.strip()
            if dependency and dependency not in normalized:
                normalized.append(dependency)
        return normalized


class PlannerOutput(BaseModel):
    """Planner 的结构化输出。"""

    plan_summary: str = Field(description="对执行计划的简短说明。")
    need_analysis: bool = Field(default=False, description="数据获取完成后是否需要进入最终综合分析。")
    steps: list[PlannerStepDraft] = Field(description="按建议执行顺序排列的计划步骤。")

    @field_validator("plan_summary")
    @classmethod
    def strip_summary(cls, value: str) -> str:
        return value.strip()


def plan_step_log_rows(plan: PlannerOutput) -> list[dict[str, Any]]:
    """把计划步骤整理成适合日志打印的轻量结构。"""
    return [
        {
            "step_id": step.step_id,
            "domain_id": step.domain_id,
            "depends_on": step.depends_on,
            "objective": step.objective,
        }
        for step in plan.steps
    ]


def catalog_log_rows(catalog: list[DomainCatalogItem]) -> list[dict[str, Any]]:
    """把能力目录整理成适合日志打印的轻量结构。"""
    return [
        {
            "domain_id": item.domain_id,
            "tool_count": len(item.tools),
            "tools": {tool.name: tool.description for tool in item.tools},
        }
        for item in catalog
    ]


def get_planner_model(model: str | BaseChatModel | Any | None = None) -> Any:
    """从入参或 .env 配置创建 planner 使用的模型。"""
    if model is not None and not isinstance(model, str):
        LOGGER.debug("使用注入的 planner 模型实例")
        return model

    settings = get_settings()
    model_name = model or settings.model_for_intent()
    if not model_name:
        raise ValueError("请在 .env 配置 SMART_REPORT_MODEL 或 SMART_REPORT_INTENT_MODEL。")

    LOGGER.info("创建 planner 模型: model={}", model_name)
    return init_chat_model(model_name, **settings.init_chat_model_kwargs())


async def build_domain_catalog(
        registry: DomainToolRegistry | None = None,
        *,
        include_tools: bool = True,
        require_tools: bool = False,
) -> list[DomainCatalogItem]:
    """读取能力域描述和 tool 简要描述。"""
    domain_registry = registry or _DOMAIN_REGISTRY
    specs = domain_registry.list_domain_specs()
    domain_ids = [spec.server_id for spec in specs]
    tools_by_domain: dict[str, list[Any]] = {}

    if include_tools and domain_ids:
        try:
            tools_by_domain = await domain_registry.load_all(domain_ids=domain_ids)
        except Exception:
            LOGGER.exception("加载能力域 tool 摘要失败: domains={}", domain_ids)
            if require_tools:
                raise

    catalog = [
        DomainCatalogItem(
            domain_id=spec.server_id,
            description=spec.description.strip(),
            tools=[tool_to_brief(tool) for tool in tools_by_domain.get(spec.server_id, [])],
        )
        for spec in specs
    ]
    LOGGER.info("planner 能力目录构建完成: domain_count={} domains={}", len(catalog), catalog_log_rows(catalog))
    return catalog


def validate_planner_output(plan: PlannerOutput, catalog: list[DomainCatalogItem]) -> PlannerOutput:
    """校验 planner 输出是否只引用了已注册能力域和合法依赖。"""
    allowed_domains = {item.domain_id for item in catalog}
    step_ids = [step.step_id for step in plan.steps]
    duplicate_step_ids = sorted({step_id for step_id in step_ids if step_ids.count(step_id) > 1})
    if duplicate_step_ids:
        raise ValueError(f"Planner 返回了重复 step_id: {duplicate_step_ids}")

    known_steps = set(step_ids)
    for step in plan.steps:
        if not step.step_id:
            raise ValueError("Planner 返回了空 step_id。")
        if step.domain_id not in allowed_domains:
            raise ValueError(f"Planner 返回了未知能力域: {step.domain_id}")
        if not step.objective:
            raise ValueError(f"Planner step {step.step_id} 缺少 objective。")
        if step.step_id in step.depends_on:
            raise ValueError(f"Planner step {step.step_id} 不能依赖自己。")
        unknown_dependencies = [dependency for dependency in step.depends_on if dependency not in known_steps]
        if unknown_dependencies:
            raise ValueError(f"Planner step {step.step_id} 依赖未知步骤: {unknown_dependencies}")

    return plan


def planner_output_to_state(user_input: str, plan: PlannerOutput) -> GraphState:
    """把结构化计划转换为 Plan Graph 状态增量。"""
    plan_queue: list[PlanStep] = [
        {
            "step_id": step.step_id,
            "domain_id": step.domain_id,
            "objective": step.objective,
            "depends_on": step.depends_on,
            "status": "pending",
        }
        for step in plan.steps
    ]
    state: GraphState = {
        "user_input": user_input,
        "plan_queue": plan_queue,
        "finished_steps": [],
        "current_step": None,
        "plan_result": {},
        "need_analysis": plan.need_analysis,
        "next_action": "execute" if plan_queue else "finish",
        "final_answer": None,
        "errors": [],
    }
    return prepare_next_step(state)


async def build_initial_plan(
        user_input: str,
        *,
        model: str | BaseChatModel | Any | None = None,
        registry: DomainToolRegistry | None = None,
        domain_catalog: list[DomainCatalogItem] | None = None,
        include_tools: bool = True,
) -> PlannerOutput:
    """调用 LLM 生成初始执行计划。"""
    normalized_input = user_input.strip()
    if not normalized_input:
        return PlannerOutput(plan_summary="", need_analysis=False, steps=[])

    catalog = domain_catalog if domain_catalog is not None else await build_domain_catalog(registry,
                                                                                           include_tools=include_tools)
    LOGGER.info(
        "开始生成 Plan Graph 初始计划: input_length={} domain_count={} domains={}",
        len(normalized_input),
        len(catalog),
        [item.domain_id for item in catalog],
    )
    llm = get_planner_model(model)
    structured_llm = llm.with_structured_output(PlannerOutput)
    catalog_text = format_domain_catalog(catalog)
    from langchain_core.messages import BaseMessage
    msg_list: list[BaseMessage] = build_plan_messages(normalized_input, catalog_text)
    for msg in msg_list:
        LOGGER.warning(msg.pretty_repr())
    raw_plan = await structured_llm.ainvoke(msg_list)
    plan = PlannerOutput.model_validate(raw_plan) if isinstance(raw_plan, dict) else raw_plan
    validated_plan = validate_planner_output(plan, catalog)
    LOGGER.info(
        "初始计划生成完成: summary={} need_analysis={} step_count={} steps={}",
        validated_plan.plan_summary,
        validated_plan.need_analysis,
        len(validated_plan.steps),
        plan_step_log_rows(validated_plan),
    )
    return validated_plan


async def run_plan_node(
        state: GraphState,
        *,
        model: str | BaseChatModel | Any | None = None,
        registry: DomainToolRegistry | None = None,
        domain_catalog: list[DomainCatalogItem] | None = None,
) -> GraphState:
    """执行 plan 节点，生成初始计划队列。"""
    user_input = state.get("user_input", "").strip()
    plan = await build_initial_plan(
        user_input,
        model=model,
        registry=registry,
        domain_catalog=domain_catalog,
    )
    if len(plan.steps) > 6:
        return {"next_action": "fail", "errors": [f"初始生成plan: {len(plan.steps)} >=6 数量过多"]}

    state_delta = planner_output_to_state(user_input, plan)
    LOGGER.info(
        "plan 节点写入状态: queue_size={} next_action={}",
        len(state_delta.get("plan_queue", [])),
        state_delta.get("next_action"),
    )
    return state_delta


def create_plan_node(
        *,
        model: str | BaseChatModel | Any | None = None,
        registry: DomainToolRegistry | None = None,
        domain_catalog: list[DomainCatalogItem] | None = None,
) -> Any:
    """创建可直接挂到 LangGraph 的 plan 节点。"""

    async def node(state: GraphState) -> GraphState:
        return await run_plan_node(
            state,
            model=model,
            registry=registry,
            domain_catalog=domain_catalog,
        )

    return node


async def plan_node(state: GraphState) -> GraphState:
    """默认 plan 节点入口，使用业务注册的 MCP 配置和 .env 模型。"""
    return await run_plan_node(state)
