"""Render Graph: 3-node LangGraph workflow for report rendering.

Nodes:
  1. prepare  — 遍历 finished_steps，按 tool_name 分组，生成 DataResult 列表
  2. render   — 一次 LLM 调用决定展示方式 + 内容 + 样式，生成 SectionResult
  3. assemble — 组装 reportSections 输出
"""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from apps.logger import get_logger
from apps.render_graph.display_candidates import select_display_data_results
from apps.render_graph.prepare import prepare_data_results
from apps.render_graph.render import render_section
from apps.render_graph.schemas import DataResult, RenderSpec, SectionResult, StepBlock, StepSection, _safe_number

LOGGER = get_logger("render_graph.workflow")


def _merge_sections(
    left: dict[str, list[SectionResult]] | None,
    right: dict[str, list[SectionResult]] | None,
) -> dict[str, list[SectionResult]]:
    merged: dict[str, list[SectionResult]] = {}
    for source in (left or {}, right or {}):
        for step_id, step_sections in source.items():
            merged.setdefault(step_id, []).extend(step_sections)
    return merged


def _merge_errors(left: list[str] | None, right: list[str] | None) -> list[str]:
    return list(left or []) + list(right or [])


class RenderGraphState(TypedDict, total=False):
    """Render Graph 共享状态。"""
    # 输入（来自 plan_graph 的 GraphState）
    user_input: str
    finished_steps: list[dict[str, Any]]
    plan_result: dict[str, dict[str, Any]]

    # 中间状态
    data_groups: dict[str, list[DataResult]]         # step_id → DataResult 列表
    suppressed_data_results: dict[str, list[dict[str, str]]]
    sections: Annotated[dict[str, list[SectionResult]], _merge_sections]          # step_id → SectionResult 列表

    # 输出
    report_sections: list[dict[str, Any]]
    errors: Annotated[list[str], _merge_errors]


class RenderStepState(TypedDict, total=False):
    """Send fan-out 渲染单个 step 使用的状态。"""

    user_input: str
    step: dict[str, Any]
    step_result: dict[str, Any]
    data_results: list[DataResult]
    suppressed: bool


# ── Node: prepare ──────────────────────────────────────────


def prepare_node(state: RenderGraphState) -> dict:
    """遍历 finished_steps，按 tool_name 分组生成 DataResult 列表。"""
    LOGGER.info(
        "prepare_node 开始: user_input={} finished_count={} step_ids={}",
        state.get("user_input", "")[:120],
        len(state.get("finished_steps", [])),
        [step.get("step_id") for step in state.get("finished_steps", [])],
    )
    data_groups = prepare_data_results(
        finished_steps=state.get("finished_steps", []),
        plan_result=state.get("plan_result", {}),
    )
    LOGGER.info(
        "prepare_node 数据准备完成: step_count={} dataset_count={} rows={}",
        len(data_groups),
        sum(len(results) for results in data_groups.values()),
        _data_group_summary_rows(data_groups),
    )
    display_groups, suppressed = select_display_data_results(
        finished_steps=state.get("finished_steps", []),
        data_groups=data_groups,
        user_input=state.get("user_input", ""),
    )
    LOGGER.info(
        "prepare_node 完成: step_count={} suppressed_count={}",
        len(display_groups),
        sum(len(items) for items in suppressed.values()),
    )
    LOGGER.info("prepare_node 展示候选完成: display_rows={} suppressed={}", _data_group_summary_rows(display_groups), suppressed)
    return {"data_groups": display_groups, "suppressed_data_results": suppressed, "errors": []}


# ── Node: render ───────────────────────────────────────────


def route_render_steps(state: RenderGraphState) -> list[Send] | str:
    """Fan out each successful step render through LangGraph Send."""
    sends: list[Send] = []
    data_groups = state.get("data_groups", {})
    plan_result = state.get("plan_result", {})
    suppressed_data_results = state.get("suppressed_data_results", {})

    for step in state.get("finished_steps", []):
        step_id = str(step.get("step_id") or "")
        result = plan_result.get(step_id)
        if not result or result.get("status") != "success":
            LOGGER.info(
                "route_render_steps: 跳过非 success step step_id={} result_status={}",
                step_id,
                result.get("status") if result else None,
            )
            continue
        LOGGER.info(
            "route_render_steps: 发送渲染任务 step_id={} domain={} dataset_ids={} suppressed={}",
            step_id,
            step.get("domain_id"),
            [data_result.dataResultId for data_result in data_groups.get(step_id, [])],
            bool(suppressed_data_results.get(step_id)),
        )
        sends.append(
            Send(
                "render_step",
                {
                    "user_input": state.get("user_input", ""),
                    "step": step,
                    "step_result": result,
                    "data_results": data_groups.get(step_id, []),
                    "suppressed": bool(suppressed_data_results.get(step_id)),
                },
            )
        )

    if not sends:
        LOGGER.info("route_render_steps: 无可渲染 step，直接 assemble")
        return "assemble"

    LOGGER.info("route_render_steps: fan-out 渲染 step_count={}", len(sends))
    return sends


def render_step_node(state: RenderStepState) -> dict:
    """渲染一个 step，供 Send fan-out 并发调用。"""
    step = state.get("step", {})
    step_id = str(step.get("step_id") or "")
    result = state.get("step_result", {})
    data_results = state.get("data_results", [])
    user_input = state.get("user_input", "")
    LOGGER.info(
        "render_step_node 开始: step_id={} domain={} objective={} dataset_ids={} suppressed={}",
        step_id,
        step.get("domain_id"),
        step.get("objective"),
        [data_result.dataResultId for data_result in data_results],
        bool(state.get("suppressed")),
    )
    errors: list[str] = []
    step_sections = _render_step_sections(
        user_input=user_input,
        step=step,
        result=result,
        data_results=data_results,
        suppressed=bool(state.get("suppressed")),
        errors=errors,
    )
    LOGGER.info("render_step_node 完成: step_id={} section_count={}", step_id, len(step_sections))
    return {"sections": {step_id: step_sections}, "errors": errors}


def render_node(state: RenderGraphState) -> dict:
    """对每个 step 的每个 DataResult 调用 render_section（一次 LLM）。"""
    LOGGER.info("render_node 开始")
    data_groups = state.get("data_groups", {})
    plan_result = state.get("plan_result", {})
    finished_steps = state.get("finished_steps", [])
    user_input = state.get("user_input", "")
    suppressed_data_results = state.get("suppressed_data_results", {})
    errors = list(state.get("errors", []))

    sections: dict[str, list[SectionResult]] = {}

    for step in finished_steps:
        step_id = str(step.get("step_id") or "")
        result = plan_result.get(step_id)
        if not result or result.get("status") != "success":
            continue

        data_results = data_groups.get(step_id, [])
        step_sections = _render_step_sections(
            user_input=user_input,
            step=step,
            result=result,
            data_results=data_results,
            suppressed=bool(suppressed_data_results.get(step_id)),
            errors=errors,
        )

        sections[step_id] = step_sections

    LOGGER.info("render_node 完成: sections_count={}", len(sections))
    return {"sections": sections, "errors": errors}


def _render_step_sections(
    *,
    user_input: str,
    step: dict[str, Any],
    result: dict[str, Any],
    data_results: list[DataResult],
    suppressed: bool,
    errors: list[str],
) -> list[SectionResult]:
    step_id = str(step.get("step_id") or "")
    step_sections: list[SectionResult] = []

    if not data_results:
        if suppressed:
            LOGGER.info("render_step 跳过去重后的空 step: step_id={}", step_id)
            return step_sections
        LOGGER.info("render_step 无 DataResult，生成 text-only section: step_id={}", step_id)
        empty_dr = DataResult(
            dataResultId=f"dr_{step_id}_1",
            shape="table",
            fields=[],
            rows=[],
        )
        section_result, render_warnings = render_section(
            user_input=user_input,
            step=step,
            step_result=result,
            data_result=empty_dr,
            source_tools=_tool_names_from_results(result.get("tool_results", [])),
        )
        errors.extend(render_warnings)
        step_sections.append(section_result)
        LOGGER.info(
            "render_step text-only 完成: step_id={} dataset={} displayType={} title={} warnings={}",
            step_id,
            empty_dr.dataResultId,
            section_result.displayType,
            section_result.title,
            render_warnings,
        )
        return step_sections

    for data_result in data_results:
        LOGGER.info(
            "render_step 渲染 DataResult 开始: step_id={} dataset={} source_tools={} row_count={} shape={}",
            step_id,
            data_result.dataResultId,
            _extract_source_tools_from_data_result(data_result),
            data_result.rowCount,
            data_result.shape,
        )
        section_result, render_warnings = render_section(
            user_input=user_input,
            step=step,
            step_result=result,
            data_result=data_result,
            source_tools=_extract_source_tools_from_data_result(data_result),
        )
        errors.extend(render_warnings)
        step_sections.append(section_result)
        LOGGER.info(
            "render_step 渲染 DataResult 完成: step_id={} dataset={} displayType={} chartType={} title={} warnings={}",
            step_id,
            data_result.dataResultId,
            section_result.displayType,
            section_result.chartType,
            section_result.title,
            render_warnings,
        )

    return step_sections


# ── Node: assemble ─────────────────────────────────────────


def assemble_node(state: RenderGraphState) -> dict:
    """组装 reportSections 输出。"""
    LOGGER.info(
        "assemble_node 开始: finished_count={} section_keys={} suppressed_count={} error_count={}",
        len(state.get("finished_steps", [])),
        list(state.get("sections", {}).keys()),
        sum(len(items) for items in state.get("suppressed_data_results", {}).values()),
        len(state.get("errors", [])),
    )
    data_groups = state.get("data_groups", {})
    sections = state.get("sections", {})
    finished_steps = state.get("finished_steps", [])
    plan_result = state.get("plan_result", {})
    suppressed_data_results = state.get("suppressed_data_results", {})
    errors = list(state.get("errors", []))

    from apps.render_graph.chart_builder import build_chart_option, build_render_spec_from_section_result

    report_sections: list[dict[str, Any]] = []

    for step in finished_steps:
        step_id = str(step.get("step_id") or "")
        result = plan_result.get(step_id)
        if not result or result.get("status") != "success":
            continue

        data_results = data_groups.get(step_id, [])
        step_sections = sections.get(step_id, [])
        if not data_results and not step_sections and suppressed_data_results.get(step_id):
            LOGGER.info("assemble_node 跳过去重后的空 section: step_id={}", step_id)
            continue
        LOGGER.info(
            "assemble_node 处理 step: step_id={} domain={} data_count={} section_count={}",
            step_id,
            step.get("domain_id"),
            len(data_results),
            len(step_sections),
        )
        blocks: list[StepBlock] = []

        for idx, (data_result, section_result) in enumerate(
            _pair_data_and_section(data_results, step_sections), start=1
        ):
            source_tools = _extract_source_tools_from_data_result(data_result)
            if source_tools == ["unknown"]:
                source_tools = _tool_names_from_results(result.get("tool_results", []))
            LOGGER.info(
                "assemble_node 组装 block 开始: step_id={} dataset={} index={} source_tools={} section_display={} section_chart={}",
                step_id,
                data_result.dataResultId,
                idx,
                source_tools,
                section_result.displayType,
                section_result.chartType,
            )

            # 构建 RenderSpec 和 chartOption
            render_spec = None
            chart_option: dict[str, Any] = {}
            display_type = section_result.displayType
            block_warnings = list(section_result.warnings)

            if display_type == "chart" and section_result.chartType:
                render_spec = build_render_spec_from_section_result(data_result, section_result)
                chart_option, render_spec, chart_warnings = build_chart_option(
                    data_result, render_spec, section_result,
                )
                block_warnings.extend(chart_warnings)
                # validator 降级 chart→table
                if render_spec.chartType == "table":
                    display_type = "table"

            # table兜底
            if display_type == "table" and not chart_option:
                render_spec = RenderSpec(chartType="table", title=section_result.title)
                chart_option, render_spec, chart_warnings = build_chart_option(
                    data_result, render_spec, section_result,
                )
                block_warnings.extend(chart_warnings)

            # chart无option → text
            if display_type == "chart" and not chart_option:
                display_type = "text"
                LOGGER.warning("chart 降级为 text: datasetId={}", data_result.dataResultId)

            # text内容
            text_content = None
            if display_type != "chart":
                summary = str(result.get("summary") or "")
                text_content = _build_text_content(data_result, summary=summary, fallback=section_result.description)

            block = StepBlock(
                datasetId=data_result.dataResultId,
                datasetIndex=idx,
                displayType=display_type,
                sourceTools=source_tools,
                dataResult=data_result,
                renderSpec=render_spec,
                chartOption=chart_option,
                sectionResult=section_result,
                title=section_result.title,
                subtitle=section_result.subtitle,
                description=section_result.description,
                annotations=section_result.annotations,
                textContent=text_content,
                warnings=block_warnings,
            )
            blocks.append(block)
            LOGGER.info(
                "assemble_node 组装 block 完成: step_id={} dataset={} displayType={} chartType={} title={} warning_count={}",
                step_id,
                block.datasetId,
                block.displayType,
                block.renderSpec.chartType if block.renderSpec else None,
                block.title,
                len(block.warnings),
            )

        section = StepSection(
            stepId=step_id,
            domainId=str(step.get("domain_id") or "unknown"),
            objective=str(step.get("objective") or ""),
            summary=str(result.get("summary") or ""),
            status=str(step.get("status") or result.get("status") or "success"),
            blocks=blocks,
            warnings=[w for b in blocks for w in b.warnings],
        )
        report_sections.append(section.model_dump())
        LOGGER.info(
            "assemble_node section 完成: step_id={} block_count={} warnings={}",
            step_id,
            len(blocks),
            section.warnings,
        )

    LOGGER.info("assemble_node 完成: report_sections={}", len(report_sections))
    return {"report_sections": report_sections, "errors": errors}


# ── Workflow builder ───────────────────────────────────────


def build_render_graph() -> Any:
    """构建 Render Graph 工作流。"""
    builder = StateGraph(RenderGraphState)

    builder.add_node("prepare", prepare_node)
    builder.add_node("render_step", render_step_node)
    builder.add_node("assemble", assemble_node)

    builder.add_edge(START, "prepare")
    builder.add_conditional_edges("prepare", route_render_steps)
    builder.add_edge("render_step", "assemble")
    builder.add_edge("assemble", END)

    graph = builder.compile(checkpointer=InMemorySaver())
    LOGGER.info("Render Graph 工作流构建完成")
    return graph


# ── Helpers ────────────────────────────────────────────────


def _data_group_summary_rows(data_groups: dict[str, list[DataResult]]) -> list[dict[str, Any]]:
    return [
        {
            "step_id": step_id,
            "datasets": [data_result.dataResultId for data_result in data_results],
            "row_counts": [data_result.rowCount for data_result in data_results],
        }
        for step_id, data_results in data_groups.items()
    ]


def _pair_data_and_section(
    data_results: list[DataResult],
    section_results: list[SectionResult],
) -> list[tuple[DataResult, SectionResult]]:
    """将 data_results 和 section_results 按序配对。"""
    pairs: list[tuple[DataResult, SectionResult]] = []
    for i in range(max(len(data_results), len(section_results))):
        # 如果只有 section 没有 data（text-only），构造空 DataResult
        if i < len(data_results) and i < len(section_results):
            pairs.append((data_results[i], section_results[i]))
        elif i < len(section_results):
            # text-only: 空 DataResult
            empty_dr = DataResult(
                dataResultId=f"dr_text_{i+1}",
                shape="table",
                fields=[],
                rows=[],
            )
            pairs.append((empty_dr, section_results[i]))
        else:
            # 有 data 但没 section（理论上不应发生）
            pairs.append((data_results[i], section_results[-1] if section_results else SectionResult(
                datasetId=data_results[i].dataResultId,
                displayType="text",
                title="数据结果",
                description="渲染结果缺失",
            )))
    return pairs


def _tool_names_from_results(tool_results: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for result in tool_results:
        tool_name = str(result.get("tool_name") or "").strip()
        if tool_name and tool_name not in names:
            names.append(tool_name)
    return names


def _extract_source_tools_from_data_result(data_result: DataResult) -> list[str]:
    """从 DataResult 的 arguments 中提取 tool_name。"""
    names: list[str] = []
    for arg in data_result.arguments:
        tool_name = str(arg.get("_tool_name") or arg.get("tool_name") or "").strip()
        if tool_name and tool_name not in names:
            names.append(tool_name)
    return names if names else ["unknown"]


def _build_text_content(data_result: DataResult, *, summary: str, fallback: str) -> str:
    if data_result.rows:
        if len(data_result.rows) == 1:
            row = data_result.rows[0]
            return " | ".join(f"{key}: {value}" for key, value in row.items())
        preview = data_result.rows[:5]
        lines = [" | ".join(f"{key}: {value}" for key, value in row.items()) for row in preview]
        return "\n".join(lines)
    if summary.strip():
        return summary.strip()
    return fallback.strip()
