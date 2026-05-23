"""Plan Graph 的最终分析节点。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from inspect import isawaitable
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.messages import BaseMessage
from pydantic import BaseModel, Field

from apps.config import get_settings
from apps.logger import get_logger
from apps.plan_graph.helper import build_final_answer
from apps.plan_graph.prompt import build_analysis_messages
from apps.plan_graph.state import GraphState

LOGGER = get_logger("plan_graph.analyzer")


class FinalAnalysis(BaseModel):
    """面向用户的最终分析结果。"""

    answer: str = Field(description="直接回答用户需求的最终结论，需包含具体数值或对象。")
    key_findings: list[str] = Field(default_factory=list, description="基于真实数据得到的关键发现，必须包含具体数值或对象。")
    next_steps: list[str] = Field(default_factory=list, description="建议用户后续关注或补充的事项。")


Finalizer = Callable[[GraphState], Awaitable[FinalAnalysis] | FinalAnalysis]


def get_analyzer_model(model: Any | None = None) -> Any:
    """从入参或 .env 配置创建最终分析模型。"""
    if model is not None and not isinstance(model, str):
        LOGGER.debug("使用注入的 analyzer 模型实例")
        return model

    settings = get_settings()
    model_name = model or settings.model
    if not model_name:
        raise ValueError("请在 .env 配置 SMART_REPORT_MODEL。")

    LOGGER.info("创建最终分析模型: model={}", model_name)
    return init_chat_model(model_name, **settings.init_chat_model_kwargs())


def render_final_analysis(analysis: FinalAnalysis) -> str:
    """把结构化最终分析结果渲染成用户可读文本。"""
    lines = [analysis.answer.strip()]

    findings = [item.strip() for item in analysis.key_findings if item.strip()]
    next_steps = [item.strip() for item in analysis.next_steps if item.strip()]

    if findings:
        lines.append("关键发现:")
        lines.extend(f"- {item}" for item in findings)
    if next_steps:
        lines.append("建议动作:")
        lines.extend(f"- {item}" for item in next_steps)

    return "\n".join(line for line in lines if line)


def default_local_analysis(state: GraphState) -> FinalAnalysis:
    """没有模型配置时的本地兜底分析。"""
    finished_steps = state.get("finished_steps", [])
    if not finished_steps:
        return FinalAnalysis(answer="未执行任何计划步骤。")

    key_findings = [
        f"{step['step_id']}({step['domain_id']}): {state.get('plan_result', {}).get(step['step_id'], {}).get('summary', '无摘要。')}"
        for step in finished_steps
    ]
    return FinalAnalysis(
        answer=f"已完成 {len(finished_steps)} 个计划步骤，以下为基于已获取数据的汇总。",
        key_findings=key_findings,
    )


async def generate_final_analysis(
    state: GraphState,
    *,
    model: Any | None = None,
) -> FinalAnalysis:
    """调用 LLM 生成最终分析，缺少模型配置时退回本地摘要。"""
    if not get_settings().model and model is None:
        LOGGER.info("未配置最终分析模型，使用本地兜底分析。")
        return default_local_analysis(state)

    llm = get_analyzer_model(model)
    structured_llm = llm.with_structured_output(FinalAnalysis)
    msg_list = build_analysis_messages(state)
    for msg in msg_list:
        LOGGER.warning(msg.pretty_repr())
    raw_analysis = await structured_llm.ainvoke(msg_list)
    analysis = FinalAnalysis.model_validate(raw_analysis) if isinstance(raw_analysis, dict) else raw_analysis
    LOGGER.info("最终分析完成: answer={}", render_final_analysis(analysis))
    return analysis


async def run_analyze_node(
    state: GraphState,
    *,
    finalizer: Finalizer | None = None,
) -> GraphState:
    """执行最终分析节点，生成面向用户的 final_answer。"""
    try:
        LOGGER.info(
            "进入最终分析节点: finished_count={} plan_result_count={}",
            len(state.get("finished_steps", [])),
            len(state.get("plan_result", {})),
        )

        maybe_analysis = finalizer(state) if finalizer else generate_final_analysis(state)
        analysis = await maybe_analysis if isawaitable(maybe_analysis) else maybe_analysis
        final_answer = render_final_analysis(analysis)
        LOGGER.info("最终分析节点完成: final_answer={}", final_answer)
        return {
            "final_answer": final_answer,
            "next_action": "finish",
        }
    except Exception as exc:  # noqa: BLE001 - 最终分析失败时返回可解释兜底结果
        LOGGER.opt(exception=True).error("最终分析节点执行失败，退回本地执行摘要。")
        fallback = build_final_answer(state)
        return {
            "final_answer": fallback,
            "next_action": "finish",
            "errors": [*state.get("errors", []), f"最终分析失败: {exc}"],
        }


async def analyze_node(state: GraphState) -> GraphState:
    """默认最终分析节点入口。"""
    return await run_analyze_node(state)