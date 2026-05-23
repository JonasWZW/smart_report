"""Plan Graph 的计划步骤执行节点。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from inspect import isawaitable
from typing import Any

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage

from apps.config import get_settings
from apps.logger import get_logger
from apps.mcp_client import DomainToolRegistry
from apps.plan_graph.format import (
    build_dependency_context,
    collect_tool_results,
    dependency_context_log_rows,
    extract_agent_conclusion,
    normalize_dataframe_payload,
    tool_result_log_rows,
)
from apps.plan_graph.helper import (
    apply_step_result,
    build_failed_result,
    build_success_result,
    find_missing_dependency_results,
)
from apps.plan_graph.prompt import build_domain_system_prompt, build_executor_prompt
from apps.plan_graph.state import GraphState, PlanStep

LOGGER = get_logger("plan_graph.executor")
_DOMAIN_REGISTRY = DomainToolRegistry()
_DOMAIN_AGENT_CACHE: dict[str, Any] = {}

AgentGetter = Callable[[str], Awaitable[Any] | Any]


def get_executor_model() -> Any:
    """从 .env 配置创建 executor 内部 domain agent 使用的模型。"""
    settings = get_settings()
    model_name = settings.model_for_domain_agent()
    if not model_name:
        raise ValueError("请在 .env 配置 SMART_REPORT_MODEL 或 SMART_REPORT_DOMAIN_AGENT_MODEL。")
    LOGGER.info("创建 Plan Graph executor 模型: model={}", model_name)
    return init_chat_model(model_name, **settings.init_chat_model_kwargs())


async def get_domain_agent(domain_id: str, registry: DomainToolRegistry | None = None) -> Any:
    """按能力域懒加载 Agent，并缓存已绑定 MCP tools 的 Agent。"""
    if registry is None and domain_id in _DOMAIN_AGENT_CACHE:
        LOGGER.debug("复用 Plan Graph 能力域 Agent: domain={}", domain_id)
        return _DOMAIN_AGENT_CACHE[domain_id]

    domain_registry = registry or _DOMAIN_REGISTRY
    LOGGER.info("创建 Plan Graph 能力域 Agent: domain={}", domain_id)
    tools = await domain_registry.load_tools(domain_id)
    LOGGER.info("能力域 tools 已加载: domain={} tools={}", domain_id, [tool.name for tool in tools])
    agent = create_agent(
        get_executor_model(),
        tools=tools,
        system_prompt=build_domain_system_prompt(domain_id),
        name=f"plan_domain.{domain_id}",
    )
    if registry is None:
        _DOMAIN_AGENT_CACHE[domain_id] = agent
    LOGGER.info("Plan Graph 能力域 Agent 创建完成: domain={} tool_count={}", domain_id, len(tools))
    return agent


async def sync_domain_agents(registry: DomainToolRegistry | None = None) -> dict[str, list[str]]:
    """根据当前配置增量同步 agent cache，上线创建、下线移除。"""
    domain_registry = registry or _DOMAIN_REGISTRY
    current_domains = set(domain_registry.list_domains())
    cached_domains = set(_DOMAIN_AGENT_CACHE.keys())

    added = current_domains - cached_domains
    removed = cached_domains - current_domains

    for domain_id in removed:
        LOGGER.info("移除已下线能力域 Agent: domain={}", domain_id)
        _DOMAIN_AGENT_CACHE.pop(domain_id, None)

    for domain_id in added:
        LOGGER.info("上线新能力域 Agent: domain={}", domain_id)
        await get_domain_agent(domain_id, registry)

    LOGGER.info("能力域 Agent cache 同步完成: added={} removed={} total={}", list(added), list(removed),
                len(_DOMAIN_AGENT_CACHE))
    return {"added": list(added), "removed": list(removed)}


async def run_executor_node(
        state: GraphState,
        *,
        agent_getter: AgentGetter | None = None,
        registry: DomainToolRegistry | None = None,
) -> GraphState:
    """执行 current_step，收集原始执行结果，不做 summarizer。"""
    current_step = state.get("current_step")
    if current_step is None:
        error = "executor 缺少 current_step，无法执行计划步骤。"
        LOGGER.warning(error)
        return {"next_action": "fail", "errors": [*state.get("errors", []), error]}

    missing_dependencies = find_missing_dependency_results(state, current_step)
    if missing_dependencies:
        error = f"计划步骤 {current_step['step_id']} 缺少依赖结果: {missing_dependencies}"
        LOGGER.warning(error)
        return apply_step_result(state, build_failed_result(current_step, error))

    try:
        LOGGER.info(
            "开始执行 PlanStep: step_id={} domain={} objective={} depends_on={}",
            current_step["step_id"],
            current_step["domain_id"],
            current_step["objective"],
            current_step.get("depends_on", []),
        )
        dependency_context = build_dependency_context(state, current_step)
        LOGGER.info(
            "PlanStep 依赖上下文: step_id={} dependency_count={} dependencies={}",
            current_step["step_id"],
            len(dependency_context),
            dependency_context_log_rows(dependency_context),
        )
        get_agent = agent_getter or (lambda domain_id: get_domain_agent(domain_id, registry))
        maybe_agent = get_agent(current_step["domain_id"])
        agent = await maybe_agent if isawaitable(maybe_agent) else maybe_agent
        LOGGER.info(
            "调用能力域 Agent: step_id={} domain={}",
            current_step["step_id"],
            current_step["domain_id"],
        )
        response = await agent.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content=build_executor_prompt(
                            state.get("user_input", ""),
                            current_step,
                            dependency_context,
                        )
                    )
                ]
            }
        )
        from langchain_core.messages.base import BaseMessage
        messages: list[BaseMessage] = response.get("messages", []) if isinstance(response, dict) else []
        LOGGER.info(
            "能力域 Agent 返回消息: step_id={} domain={} message_count={}",
            current_step["step_id"],
            current_step["domain_id"],
            len(messages),
        )

        for message in messages:
            LOGGER.warning(message.pretty_repr())

        tool_results = collect_tool_results(messages, domain_id=current_step["domain_id"])
        LOGGER.info(
            "提取 tool 结果完成: step_id={} domain={} tool_results={}",
            current_step["step_id"],
            current_step["domain_id"],
            tool_result_log_rows(tool_results),
        )
        agent_conclusion = extract_agent_conclusion(messages)
        result = build_success_result(
            current_step,
            tool_results=tool_results,
            agent_conclusion=agent_conclusion,
        )
        LOGGER.info(
            "PlanStep 执行完成: step_id={} domain={} tool_call_count={} result_status={}",
            current_step["step_id"],
            current_step["domain_id"],
            len(tool_results),
            result["status"],
        )
        return apply_step_result(state, result)
    except Exception as exc:  # noqa: BLE001
        LOGGER.opt(exception=True).error(
            "PlanStep 执行失败: step_id={} domain={}",
            current_step["step_id"],
            current_step["domain_id"],
        )
        return apply_step_result(state, build_failed_result(current_step, str(exc)))


def create_executor_node(
        *,
        agent_getter: AgentGetter | None = None,
        registry: DomainToolRegistry | None = None,
) -> Any:
    """创建可直接挂到 LangGraph 的 executor 节点。"""

    async def node(state: GraphState) -> GraphState:
        return await run_executor_node(
            state,
            agent_getter=agent_getter,
            registry=registry,
        )

    return node


async def executor_node(state: GraphState) -> GraphState:
    """默认 executor 节点入口。"""
    return await run_executor_node(state)
