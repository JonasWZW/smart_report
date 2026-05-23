"""提示词模板——所有"构建 LLM 提示词消息"的函数。"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, BaseMessage

from apps.plan_graph.compress import compact_tool_results
from apps.plan_graph.format import (
    format_dependency_context,
    build_analysis_prompt_text,
)
from apps.plan_graph.state import GraphState, PlanExecutionResult, PlanStep, ContextRequire


# ── Executor 提示词 ───────────────────────────────────────────────────────

def build_domain_system_prompt(domain_id: str) -> str:
    """生成能力域 Agent 系统提示词，约束它只处理当前能力域。"""
    return (
        f"你是 {domain_id} 能力域的数据获取 Agent。\n"
        "你只能使用当前绑定的 MCP tools 获取数据。\n"
        "你的输入可能包含前置步骤结果，需要基于这些结果完成当前步骤。\n"
        "不要生成执行计划，不要调用其他能力域，不要编造数据。\n\n"
        "结论要求:\n"
        "1. 只写语义摘要和结论性描述，不要逐行罗列原始数据。\n"
        "2. 描述你获取了什么数据（如返回了多少行、覆盖了哪些字段），以及关键发现。\n"
        "3. 不要在结论中重复完整的字段值列表或大段 JSON 数据。"
    )


def build_executor_prompt(
        user_input: str,
        step: PlanStep,
        dependency_context: dict[str, PlanExecutionResult],
) -> str:
    """把当前计划步骤和依赖结果转换成 domain agent 的执行提示词。"""
    return (
        f"用户原始需求:\n{user_input.strip() or '未提供'}\n\n"
        "当前计划步骤:\n"
        f"- step_id: {step['step_id']}\n"
        f"- domain_id: {step['domain_id']}\n"
        f"- objective: {step['objective']}\n"
        f"- depends_on: {step.get('depends_on', [])}\n\n"
        "前置步骤结果:\n"
        f"{format_dependency_context(dependency_context)}\n\n"
        "执行要求:\n"
        "1. 只围绕当前计划步骤目标选择工具。\n"
        "2. 如果存在前置步骤结果，请直接阅读其中的 summary 和 tool_results dataframe，自行判断可复用的数据。\n"
        "3. 不要编造数据；如果当前能力域工具无法满足目标，请明确说明缺口。\n"
        "4. 最终回答需要简要说明实际调用到的数据。"
    )


# ── Replanner (Summarizer) 提示词 ────────────────────────────────────────

def build_summarizer_prompt_with_compact_tool_results(
        user_input: str,
        step: PlanStep,
        dependency_context: dict[str, PlanExecutionResult],
        agent_conclusion: str,
        compact_data: str,
        domain_catalog: list[dict[str, Any]] | None = None,
        remaining_steps: list[PlanStep] | None = None,
) -> str:
    """构造 summarizer 的结构化总结提示词——包含 agent_conclusion 和紧凑数据锚点。"""
    catalog_text = ""
    if domain_catalog:
        catalog_lines = [f"- {item.get('domain_id')}: {item.get('description')}" for item in domain_catalog]
        catalog_text = "可用能力域:\n" + "\n".join(catalog_lines) + "\n\n"
    remaining_text = ""
    if remaining_steps:
        remaining_lines = [
            f"- step_id: {s['step_id']}, domain_id: {s['domain_id']}, objective: {s['objective']}"
            for s in remaining_steps
        ]
        remaining_text = "后续待执行步骤:\n" + "\n".join(remaining_lines) + "\n\n"
    return (
        "你是网络安全报表系统的数据执行结果总结器。\n"
        "你的职责是基于下面的内容，输出结构化摘要。\n"
        "不要改写、补造或扩展不存在的数据。\n\n"
        f"用户原始需求:\n{user_input.strip() or '未提供'}\n\n"
        "前置步骤结果:\n"
        f"{json.dumps({sid: {'domain_id': r.get('domain_id'), 'status': r.get('status'), 'summary': r.get('summary')} for sid, r in dependency_context.items()}, ensure_ascii=False, indent=2, default=str)}\n\n"
        "当前计划步骤:\n"
        f"- step_id: {step['step_id']}\n"
        f"- domain_id: {step['domain_id']}\n"
        f"- objective: {step['objective']}\n"
        f"- depends_on: {step.get('depends_on', [])}\n\n"
        "当前计划 Agent 结论:\n"
        f"{agent_conclusion}\n\n"
        "当前计划 工具调用紧凑数据:\n"
        f"{compact_data}\n\n"
        f"{remaining_text}"
        f"{catalog_text}"
        "摘要要求:\n"
        "1. answer 必须直接回答 objective，包含具体字段名和数值（趋势数据写时间范围与峰值，Top 数据写名称与排序值），不能只写'已成功获取数据'。可参考 Agent 结论。\n"
        "2. 交叉验证：Agent 结论中声称的数值（如行数、总量、峰值）应与工具调用紧凑数据一致；不一致时以紧凑数据为准。\n"
        "3. 如果没有数据，answer 需要说明返回 0 行。\n"
        "4. 评估 insufficient_context 时，需考虑后续待执行步骤：如果后续步骤已经会获取缺失的数据，当前步骤不需要 insert，设 insufficient_context=False。\n"
        "5. 只有当目标完全无法达成、且后续步骤也无法补充时才设 insufficient_context=True。\n"
        "6. suggested_domains 必须来自可用能力域列表，不要编造不存在的能力域。\n\n"
        "请返回结构化 StepSummary。"
    )


# ── Replanner (Insert) 提示词 ────────────────────────────────────────────

def build_insertion_prompt(
    user_input: str,
    current_step: PlanStep,
    context_require: ContextRequire,
    dependency_context: dict[str, PlanExecutionResult],
    domain_catalog: list[dict[str, Any]],
) -> str:
    """构造让 LLM 生成插入步骤的提示词。"""
    gaps_text = "\n".join(
        f"- [{i}] {gap}" for i, gap in enumerate(context_require.get("gaps", []))
    )
    catalog_text = "\n".join(
        f"- {item.get('domain_id')}: {item.get('description')}" for item in domain_catalog
    )
    dep_context_text = json.dumps(
        {
            step_id: {
                "domain_id": result.get("domain_id"),
                "status": result.get("status"),
                "summary": result.get("summary"),
            }
            for step_id, result in dependency_context.items()
        },
        ensure_ascii=False,
        indent=2,
        default=str,
    )
    return (
        "你是网络安全报表系统的执行计划补充器。\n"
        "当前步骤因上下文不足无法完成目标，需要生成补充步骤来获取缺失数据。\n\n"
        f"用户原始需求:\n{user_input.strip()}\n\n"
        f"当前步骤:\n"
        f"- step_id: {current_step['step_id']}\n"
        f"- domain_id: {current_step['domain_id']}\n"
        f"- objective: {current_step['objective']}\n\n"
        f"上下文缺口:\n{gaps_text}\n\n"
        f"已完成的依赖步骤结果:\n{dep_context_text}\n\n"
        f"可用能力域:\n{catalog_text}\n\n"
        "要求:\n"
        "1. 每个缺口生成一个补充步骤，最多 3 个。\n"
        "2. domain_id 必须来自可用能力域列表。\n"
        "3. objective 必须明确描述要获取什么数据来解决对应缺口。\n"
        "4. 如果缺口数量超过 3，只补充最重要的 3 个。\n"
        "5. gap_index 指明该步骤对应 context_require.gaps 列表中的第几个缺口。\n\n"
        "请返回结构化 InsertionPlan。"
    )


# ── Planner 提示词 ────────────────────────────────────────────────────────

def build_plan_messages(user_input: str, catalog_text: str) -> list[BaseMessage]:
    """构造让 LLM 输出 PlannerOutput 的提示词消息。"""
    system = (
        "你是网络安全报表系统的执行计划生成器。\n"
        "你的职责是把用户需求拆成能力域级别的有序执行计划。\n"
        "只规划需要调用哪个能力域以及步骤依赖，不要生成具体 tool 参数。\n"
        "如果后续步骤需要使用前置步骤的结果，请通过 depends_on 表达依赖。\n"
        "如果用户要求分析、评估、总结、生成报告、给出处置建议，need_analysis 应为 true；如果只是查询原始数据，need_analysis 应为 false。\n"
        "step_id 必须唯一，建议使用 step_1、step_2 这种稳定命名。\n"
        "domain_id 必须来下面提供的能力域。\n\n"
        f"当前能力域和 tool 摘要:\n{catalog_text}"
    )
    human = (
        "用户需求:\n"
        f"{user_input.strip()}\n\n"
        "请返回结构化 PlannerOutput。"
    )
    return [SystemMessage(content=system), HumanMessage(content=human)]


# ── Analyzer 提示词 ────────────────────────────────────────────────────────

def build_analysis_messages(state: GraphState) -> list[BaseMessage]:
    """构造让 LLM 生成 FinalAnalysis 的提示词消息——使用结构化文本上下文。"""
    system = (
        "你是网络安全运营报告的最终分析器。\n"
        "你需要基于下面提供的用户需求、各步骤执行摘要和工具调用数据，生成面向用户的最终回答。\n\n"
        "上下文说明:\n"
        "- '用户需求' 是用户原始输入，你的回答必须围绕它。\n"
        "- '步骤摘要' 是每个步骤的执行结论，包含语义层面的关键发现。\n"
        "- '工具数据' 是每个步骤调用的 MCP tool 返回的真实数据锚点，包含具体数值。\n"
        "- 摘要中的数值应与工具数据一致；不一致时以工具数据为准。\n\n"
        "输出要求:\n"
        "1. answer 必须直接回答用户需求，不能只写'已完成查询'。\n"
        "2. key_findings 必须包含具体对象、数量、时间范围或趋势变化，不能是空泛描述。\n"
        "3. 如果数据不足导致无法得出结论，应在 answer 中如实说明，不能编造数据。\n"
        "4. next_steps 给出建议后续关注的事项。\n"
    )
    prompt_text = build_analysis_prompt_text(state)
    human = f"{prompt_text}\n\n请返回结构化 FinalAnalysis。"
    return [SystemMessage(content=system), HumanMessage(content=human)]