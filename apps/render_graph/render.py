"""Render node: 合并 decide_render + enrich_section 为一次 LLM 调用。

输出 SectionResult，包含：展示决策 + 字段绑定 + 人可读内容 + 样式偏好。
消除了 Decision → Hint → Spec → Patch → Enrichment 的多层机械转换。
"""

from __future__ import annotations

import os
from typing import Any

from langchain.chat_models import init_chat_model

from apps.config import get_settings
from apps.logger import get_logger
from apps.render_graph.schemas import (
    DataResult,
    SectionResult,
    shape_to_chart_type,
    _safe_number,
)

LOGGER = get_logger("render_graph.render")

_ATTACK_PALETTE = ["#B42318", "#F79009", "#F04438", "#FDB022", "#7A271A"]
_COMPLIANCE_PALETTE = ["#175CD3", "#12B76A", "#039855", "#36BFFA", "#0BA5EC"]
_NEUTRAL_PALETTE = ["#344054", "#667085", "#98A2B3", "#D0D5DD", "#101828"]
_VISUAL_CHART_TYPES = {"line", "bar", "stacked_line", "stacked_bar", "heatmap", "pie", "funnel"}
_TABLE_INTENT_KEYWORDS = ("表格", "明细", "清单", "列表", "详情", "原始数据")
_TREND_KEYWORDS = ("趋势", "变化", "走势", "按天", "按小时", "每日", "每小时", "timeline", "trend")
_RANKING_KEYWORDS = ("top", "排行", "排名", "最多", "最少", "最高", "最低", "对比", "比较", "rank")
_COMPOSITION_KEYWORDS = ("占比", "比例", "构成", "分布", "结构", "pie", "share", "ratio")
_GROUP_KEYWORDS = ("按类型", "按等级", "按状态", "按来源", "按区域", "按业务", "分类", "分组", "各类", "严重等级")
_HEATMAP_KEYWORDS = ("热力", "7x24", "时段", "小时分布", "星期", "矩阵", "二维分布", "高峰时段", "heatmap")
_FUNNEL_KEYWORDS = ("漏斗", "转化", "流转", "阶段", "链路", "闭环", "处置流程", "funnel", "conversion")
_CHART_SELECTION_GUIDE = """
- line: 时间序列趋势；字段通常是 时间/日期维度 + 数值指标。
- stacked_line: 分组时间序列趋势；字段通常是 时间维度 + 分组/系列字段 + 数值指标。
- bar: 类目排行或横向对比；字段通常是 类目维度 + 数值指标。
- stacked_bar: 类目对比且需要看组成；字段通常是 类目维度 + 分组/系列字段 + 数值指标。
- heatmap: 两个维度上的强弱分布；字段通常是 X 维度 + Y 维度 + 数值指标。
- pie: 少量分类的占比结构；字段通常是 分类维度 + 数值指标，分类数建议 2-8 个。
- funnel: 有顺序的阶段/流程转化；字段通常是 阶段维度 + 数值指标。
- table: 明细清单、原始记录。仅在用户明确要表格/明细时优先使用。
- kpi: 单行单指标。
""".strip()


def render_section(
    *,
    user_input: str,
    step: dict[str, Any],
    step_result: dict[str, Any],
    data_result: DataResult,
    source_tools: list[str],
) -> tuple[SectionResult, list[str]]:
    """一次调用决定展示方式 + 补充人可读内容 + 样式偏好。

    LLM 开关: _llm_enabled() = bool(SMART_REPORT_MODEL) and SMART_REPORT_DISABLE_LLM != "1"
    - LLM 可用 → 一次调用输出 SectionResult
    - LLM 不可用或失败 → 全走规则 fallback
    """
    warnings: list[str] = []
    rule_result = _render_section_with_rules(
        user_input=user_input,
        step=step,
        step_result=step_result,
        data_result=data_result,
        source_tools=source_tools,
    )
    LOGGER.info(
        "[render_section] 规则候选: step_id={} dataset={} displayType={} chartType={} title={} reason={}",
        step.get("step_id"),
        data_result.dataResultId,
        rule_result.displayType,
        rule_result.chartType,
        rule_result.title,
        rule_result.reason,
    )

    if _llm_enabled():
        try:
            prompt_text = _render_section_prompt(
                user_input=user_input,
                step=step,
                step_result=step_result,
                data_result=data_result,
                source_tools=source_tools,
            )
            LOGGER.info(
                "[render_section] LLM prompt: step_id={} dataset={} source_tools={}\n{}",
                step.get("step_id"),
                data_result.dataResultId,
                source_tools,
                prompt_text,
            )
            raw_result = _render_section_with_llm(
                prompt_text=prompt_text,
            )
            LOGGER.info(
                "[render_section] LLM result: step_id={} dataset={} result={}",
                step.get("step_id"),
                data_result.dataResultId,
                raw_result.model_dump(),
            )
            normalized = _normalize_section_result(data_result, raw_result, fallback=rule_result)
            LOGGER.info(
                "[render_section] 最终结果: step_id={} dataset={} displayType={} chartType={} title={} reason={} warnings={}",
                step.get("step_id"),
                data_result.dataResultId,
                normalized.displayType,
                normalized.chartType,
                normalized.title,
                normalized.reason,
                normalized.warnings,
            )
            return (normalized, warnings)
        except Exception as exc:
            warnings.append(f"LLM render section failed: {exc}; used rule fallback.")
            LOGGER.warning("[render_section] LLM failed: {}，使用规则 fallback", exc)

    normalized = _normalize_section_result(data_result, rule_result, fallback=rule_result)
    LOGGER.info(
        "[render_section] 使用规则 fallback: step_id={} dataset={} displayType={} chartType={} title={} reason={}",
        step.get("step_id"),
        data_result.dataResultId,
        normalized.displayType,
        normalized.chartType,
        normalized.title,
        normalized.reason,
    )
    return (normalized, warnings)


# ── 规则 fallback ──────────────────────────────────────────


def _render_section_with_rules(
    *,
    user_input: str,
    step: dict[str, Any],
    step_result: dict[str, Any],
    data_result: DataResult,
    source_tools: list[str],
) -> SectionResult:
    """纯规则推断，零 LLM 调用。合并了原 decide_render_rules + enrich_section_rules。"""
    # ── 决策部分 ──
    metric_fields = data_result.metricFields
    dimension_fields = data_result.dimensionFields
    series_fields = data_result.seriesFields
    row_count = data_result.rowCount

    base_title = str(step.get("objective") or _title_for_source(data_result)).strip()[:70]
    summary = str(step_result.get("summary") or "").strip()
    arguments_desc = _describe_arguments(data_result.arguments)

    # 空数据 → text
    if row_count == 0 or not data_result.fields:
        return SectionResult(
            datasetId=data_result.dataResultId,
            displayType="text",
            title=base_title,
            description=summary or "无结构化数据可供绘图。",
            reason="数据为空或没有结构化字段。",
        )

    # 单行单指标 → kpi
    if row_count == 1 and len(metric_fields) == 1 and len(dimension_fields) <= 1:
        return SectionResult(
            datasetId=data_result.dataResultId,
            displayType="kpi",
            title=base_title,
            description=_kpi_description(summary, data_result),
            categoryField=dimension_fields[0] if dimension_fields else None,
            valueField=metric_fields[0],
            reason="单指标数据更适合 KPI 卡片展示。",
        )

    # 无 metric → table/text
    if not metric_fields:
        display_type = "table" if row_count > 1 else "text"
        return SectionResult(
            datasetId=data_result.dataResultId,
            displayType=display_type,
            chartType="table" if display_type == "table" else None,
            title=base_title,
            description=summary or f"该步骤返回 {row_count} 条明细数据，适合表格查看。",
            reason="缺少数值指标字段，改为明细/文本展示。",
        )

    # 推断 chartType
    prompt_context = " ".join(
        item for item in [
            user_input.strip(),
            str(step.get("objective") or "").strip(),
            summary,
            "、".join(source_tools),
            arguments_desc,
        ] if item
    )
    chart_type, chart_reason = _infer_chart_type_from_context(
        prompt=prompt_context,
        data_shape=data_result.shape,
        row_count=row_count,
        metric_fields=metric_fields,
        dimension_fields=dimension_fields,
        series_fields=series_fields,
    )

    series_field = series_fields[0] if series_fields else None
    # 修正规则
    if chart_type == "pie" and row_count > 8:
        chart_type = "bar"
    if chart_type == "heatmap" and len(dimension_fields) + len(series_fields) < 2:
        chart_type = "bar"
    if chart_type == "stacked_bar" and not series_field:
        chart_type = "bar"
    if chart_type == "stacked_line" and not series_field:
        chart_type = "line"

    if chart_type == "text":
        return SectionResult(
            datasetId=data_result.dataResultId,
            displayType="text",
            title=base_title,
            description=summary or "该数据集不适合通用图表。",
            reason=chart_reason,
        )
    if chart_type == "table":
        return SectionResult(
            datasetId=data_result.dataResultId,
            displayType="table",
            chartType="table",
            title=base_title,
            description=summary or f"该步骤返回 {row_count} 条明细数据。",
            reason=chart_reason,
        )

    # chart 类型 → 字段绑定 + 样式偏好
    title_with_args = f"{base_title}{arguments_desc}" if arguments_desc else base_title
    palette = _palette_for_context(prompt_context)
    chart_facts = _build_chart_facts(data_result, chart_type, series_field)
    description = _chart_description(summary, data_result, chart_type, chart_facts, arguments_desc)
    annotations = _chart_annotations(chart_facts)

    # 样式偏好
    style_prefs: dict[str, Any] = {}
    if chart_type in {"bar", "stacked_bar"}:
        style_prefs["axisLabelRotate"] = 30 if _max_label_length(data_result, _first_dimension_field(data_result)) >= 10 else 0
        style_prefs["showValueLabel"] = True
        style_prefs["highlight"] = "top3"
    elif chart_type in {"line", "stacked_line"}:
        style_prefs["smooth"] = row_count <= 20
        style_prefs["enableDataZoom"] = row_count > 20
        style_prefs["highlight"] = "max"
    elif chart_type in {"pie", "funnel"}:
        style_prefs["showValueLabel"] = True
    if chart_type in {"stacked_bar", "stacked_line", "pie"}:
        style_prefs["legendShow"] = True

    field_bindings = _field_bindings_for_chart_type(data_result, chart_type, series_field)
    return SectionResult(
        datasetId=data_result.dataResultId,
        displayType="chart",
        chartType=chart_type,
        title=title_with_args[:80],
        description=description,
        annotations=annotations[:3],
        colorPalette=palette,
        reason=chart_reason,
        **field_bindings,
        **style_prefs,
    )


# ── LLM 版本 ──────────────────────────────────────────────


def _render_section_with_llm(
    *,
    prompt_text: str,
) -> SectionResult:
    model = _chat_model(temperature=0)
    structured_model = model.with_structured_output(SectionResult)
    return structured_model.invoke(prompt_text)


# ── 配置 ──────────────────────────────────────────────────


def _llm_enabled() -> bool:
    if os.getenv("SMART_REPORT_DISABLE_LLM") == "1":
        return False
    return bool(get_settings().model)


def _chat_model(temperature: float):
    settings = get_settings()
    model_name = settings.model
    if not model_name:
        raise ValueError("请在 .env 配置 SMART_REPORT_MODEL。")
    return init_chat_model(
        model_name,
        temperature=temperature,
        **settings.init_chat_model_kwargs(),
    )


# ── Prompt ─────────────────────────────────────────────────


def _render_section_prompt(
    *,
    user_input: str,
    step: dict[str, Any],
    step_result: dict[str, Any],
    data_result: DataResult,
    source_tools: list[str],
) -> str:
    allowed_fields = [field.name for field in data_result.fields]
    arguments_desc = _describe_arguments(data_result.arguments)
    chart_facts_text = _chart_facts_text_for_prompt(data_result)

    return f"""
你是智能报表渲染器。一次决定展示方式、字段绑定、标题描述和样式偏好。

输出要求：
1. displayType 只能是 chart / text / table / kpi。
2. chartType 只能是 line / bar / stacked_line / stacked_bar / heatmap / pie / funnel / table。
3. 字段绑定只能从这些字段中选择或返回 null：{allowed_fields}
4. title 80字以内，需贴合用户需求和数据语义。
5. description 280字以内，基于真实数据，不要编造。
6. annotations 最多3条。
7. colorPalette 3到5个十六进制颜色。
8. 不要编造字段、不要输出 JS、不要输出额外字段。

决策原则：
- 多行数据有维度+指标 → 优先 displayType=chart
- Top/排行/趋势/分布/占比/热力 → 不要选 table（除非用户明确要表格）
- kpi 只用于 rowCount=1 且只有一个核心指标
- table 只用于明细清单、无稳定数值指标

图表选择指南：
{_CHART_SELECTION_GUIDE}

用户需求：{user_input.strip()}
步骤目标：{step.get("objective", "")}
步骤总结：{step_result.get("summary", "")}
来源工具：{source_tools}
调用参数：{arguments_desc}
数据形态：{data_result.shape}
数据字段：{[field.model_dump() for field in data_result.fields]}
数据统计：rowCount={data_result.rowCount}, metrics={data_result.metricFields}, dimensions={data_result.dimensionFields}
关键事实：{chart_facts_text}
样例数据：{_compact_rows(data_result.rows)}
""".strip()


# ── Normalize ──────────────────────────────────────────────


def _normalize_section_result(
    data_result: DataResult,
    result: SectionResult,
    *,
    fallback: SectionResult,
) -> SectionResult:
    """校正 LLM 输出，确保字段合法、displayType 合理。"""
    field_names = {field.name for field in data_result.fields}

    def keep_field(value: str | None, fallback_value: str | None) -> str | None:
        if value and value in field_names:
            return value
        return fallback_value

    display_type = result.displayType
    chart_type = result.chartType
    force_reason: str | None = None

    # chart 但无有效 chartType → 用 fallback
    if display_type == "chart" and not _is_visual_chart_type(chart_type):
        if fallback.displayType == "chart" and _is_visual_chart_type(fallback.chartType):
            chart_type = fallback.chartType
            force_reason = "LLM 返回 chart 但未给出有效图表类型，已使用规则兜底。"
        else:
            display_type = fallback.displayType

    # kpi 但多行 → 降级
    if display_type == "kpi" and len(data_result.rows) != 1:
        display_type = fallback.displayType
        chart_type = fallback.chartType
        force_reason = "KPI 只适合单行指标，多行数据已按规则重新选择。"

    # text/table 但数据可 chart → 提升
    if display_type in {"text", "table"} and fallback.displayType == "chart" and _is_chartable_data_result(data_result):
        display_type = "chart"
        chart_type = fallback.chartType
        force_reason = "数据包含维度和指标，避免降级为纯文本/表格。"

    if display_type == "chart" and not _is_visual_chart_type(chart_type):
        display_type = fallback.displayType
        chart_type = fallback.chartType if fallback.displayType == "chart" else None

    if display_type in {"text", "kpi"}:
        chart_type = None
    elif display_type == "table":
        chart_type = "table"

    reason = result.reason or fallback.reason
    if force_reason:
        reason = _join_reason(reason, force_reason)
        LOGGER.info(
            "[render_section] LLM 输出被规则校正: dataset={} force_reason={} fallback_display={} fallback_chart={}",
            data_result.dataResultId,
            force_reason,
            fallback.displayType,
            fallback.chartType,
        )

    return SectionResult(
        datasetId=result.datasetId or fallback.datasetId,
        displayType=display_type,
        chartType=chart_type,
        title=(result.title or fallback.title)[:80],
        subtitle=result.subtitle or fallback.subtitle,
        description=result.description or fallback.description,
        annotations=result.annotations[:3] or fallback.annotations,
        colorPalette=result.colorPalette or fallback.colorPalette,
        legendShow=result.legendShow if result.legendShow is not None else fallback.legendShow,
        axisLabelRotate=result.axisLabelRotate if result.axisLabelRotate is not None else fallback.axisLabelRotate,
        showValueLabel=result.showValueLabel if result.showValueLabel is not None else fallback.showValueLabel,
        smooth=result.smooth if result.smooth is not None else fallback.smooth,
        enableDataZoom=result.enableDataZoom if result.enableDataZoom is not None else fallback.enableDataZoom,
        highlight=result.highlight or fallback.highlight,
        reason=reason,
        xField=keep_field(result.xField, fallback.xField),
        yField=keep_field(result.yField, fallback.yField),
        categoryField=keep_field(result.categoryField, fallback.categoryField),
        valueField=keep_field(result.valueField, fallback.valueField),
        seriesField=keep_field(result.seriesField, fallback.seriesField),
        warnings=result.warnings + fallback.warnings,
    )


# ── Helpers ────────────────────────────────────────────────


def _describe_arguments(arguments: list[dict[str, Any]]) -> str:
    """把 tool 调用参数转为人可读描述，供 LLM 生成标题/描述参考。"""
    if not arguments:
        return ""
    parts: list[str] = []
    for arg in arguments:
        for key, value in arg.items():
            if str(key).startswith("_"):
                continue
            if value and str(value).strip():
                parts.append(f"{key}={value}")
    return "，参数：" + "、".join(parts) if parts else ""


def _build_chart_facts(
    data_result: DataResult,
    chart_type: str,
    series_field: str | None,
) -> dict[str, Any]:
    """从数据中提取关键事实，供描述/标注生成参考。"""
    facts: dict[str, Any] = {"rowCount": data_result.rowCount}

    if not data_result.rows:
        return facts

    value_field = _first_metric_field(data_result)
    category_field = _first_dimension_field(data_result)

    if chart_type in {"bar", "stacked_bar", "pie", "funnel"} and category_field and value_field:
        ranked = sorted(data_result.rows, key=lambda row: _safe_number(row.get(value_field)), reverse=True)
        top_rows = ranked[:3]
        facts["topItems"] = [
            {"name": str(row.get(category_field, "")), "value": _safe_number(row.get(value_field))}
            for row in top_rows
        ]
        if top_rows:
            facts["topItem"] = facts["topItems"][0]

    if chart_type in {"line", "stacked_line"}:
        x_field = _first_dimension_field(data_result)
        y_field = _first_metric_field(data_result)
        if x_field and y_field:
            first_row = data_result.rows[0]
            last_row = data_result.rows[-1]
            peak_row = max(data_result.rows, key=lambda row: _safe_number(row.get(y_field)))
            facts["trend"] = {
                "start": {"label": first_row.get(x_field), "value": _safe_number(first_row.get(y_field))},
                "end": {"label": last_row.get(x_field), "value": _safe_number(last_row.get(y_field))},
                "peak": {"label": peak_row.get(x_field), "value": _safe_number(peak_row.get(y_field))},
            }

    if chart_type == "heatmap" and value_field:
        peak_row = max(data_result.rows, key=lambda row: _safe_number(row.get(value_field)))
        facts["peakCell"] = peak_row

    if not facts.get("topItems") and not facts.get("trend") and not facts.get("peakCell"):
        metric_name = _first_metric_field(data_result)
        if metric_name:
            facts["primaryMetric"] = metric_name

    return facts


def _chart_facts_text_for_prompt(data_result: DataResult) -> str:
    """为 LLM prompt 提供关键事实的文本摘要。"""
    chart_type = shape_to_chart_type(data_result.shape)
    facts = _build_chart_facts(data_result, chart_type, None)
    if "topItems" in facts:
        items = facts["topItems"]
        return f"排行前3: {', '.join(f'{i['name']}={i['value']}' for i in items)}"
    if "trend" in facts:
        t = facts["trend"]
        return f"趋势: 起始{t['start']['value']}, 结束{t['end']['value']}, 峰值在{t['peak']['label']}={t['peak']['value']}"
    return f"行数={data_result.rowCount}"


def _chart_description(
    summary: str,
    data_result: DataResult,
    chart_type: str,
    chart_facts: dict[str, Any],
    arguments_desc: str,
) -> str:
    base = summary or "该图展示当前步骤的主要结果。"
    if arguments_desc:
        base = f"{base}{arguments_desc}"
    if "topItem" in chart_facts:
        item = chart_facts["topItem"]
        return f"{base} 最高项为 {item['name']}，数值为 {item['value']}."
    if "trend" in chart_facts:
        t = chart_facts["trend"]
        return f"{base} 起始值 {t['start']['value']}, 结束值 {t['end']['value']}, 峰值出现在 {t['peak']['label']}."
    if "peakCell" in chart_facts:
        return f"{base} 热力峰值位于数据矩阵中. "
    return base


def _kpi_description(summary: str, data_result: DataResult) -> str:
    if data_result.metricFields:
        metric_name = data_result.metricFields[0]
        return f"{summary or '关键指标结果.'} {metric_name} 当前值可直接用于运营判断."
    return summary or "关键指标结果."


def _chart_annotations(chart_facts: dict[str, Any]) -> list[str]:
    annotations: list[str] = []
    if "topItems" in chart_facts:
        for item in chart_facts["topItems"][:2]:
            annotations.append(f"{item['name']}：{item['value']}")
    if "trend" in chart_facts:
        peak = chart_facts["trend"].get("peak", {})
        if peak:
            annotations.append(f"峰值出现在 {peak['label']}：{peak['value']}")
    return annotations


def _field_bindings_for_chart_type(
    data_result: DataResult,
    chart_type: str,
    series_field: str | None,
) -> dict[str, str | None]:
    """根据 chartType 返回字段绑定 dict，用于 SectionResult 构造。"""
    if chart_type in {"line", "stacked_line"}:
        return {
            "xField": _first_dimension_field(data_result),
            "yField": _first_metric_field(data_result),
            "seriesField": series_field,
        }
    if chart_type == "heatmap":
        x_field = _first_dimension_field(data_result)
        return {
            "xField": x_field,
            "categoryField": _second_dimension_field(data_result, exclude=x_field),
            "valueField": _first_metric_field(data_result),
        }
    # bar / stacked_bar / pie / funnel
    return {
        "categoryField": _first_dimension_field(data_result),
        "valueField": _first_metric_field(data_result),
        "seriesField": series_field,
    }


def _infer_chart_type_from_context(
    *,
    prompt: str,
    data_shape: str,
    row_count: int,
    metric_fields: list[str],
    dimension_fields: list[str],
    series_fields: list[str],
) -> tuple[str, str]:
    normalized = (prompt or "").lower()
    has_metric = bool(metric_fields)
    has_series = bool(series_fields)
    dimension_count = len(dimension_fields) + len(series_fields)

    if any(keyword in normalized for keyword in _TABLE_INTENT_KEYWORDS):
        return "table", "用户明确要求表格/明细展示。"
    if not has_metric:
        return "table", "缺少数值指标，无法稳定生成图表。"
    if row_count <= 1:
        return "table", "单行数据更适合 KPI 或文本展示。"

    if _contains_any(normalized, _FUNNEL_KEYWORDS) or data_shape == "funnel_stage":
        if dimension_count >= 1:
            return "funnel", "结果表达阶段/流转过程，适合 funnel。"

    if _contains_any(normalized, _HEATMAP_KEYWORDS):
        if dimension_count >= 2:
            return "heatmap", "结果包含两个维度的强弱分布，适合 heatmap。"
        return "bar", "用户关注热力，但数据不足两个维度，降级为 bar。"

    if has_series and (_contains_any(normalized, _TREND_KEYWORDS) or data_shape == "time_series"):
        return "stacked_line", "分组时间序列，适合 stacked_line。"

    if _contains_any(normalized, _TREND_KEYWORDS) or data_shape == "time_series":
        return "line", "时间序列，适合 line。"

    if has_series and (
        "堆叠" in normalized
        or _contains_any(normalized, _GROUP_KEYWORDS)
        or _contains_any(normalized, _COMPOSITION_KEYWORDS)
        or _contains_any(normalized, _RANKING_KEYWORDS)
        or data_shape == "heatmap_matrix"
    ):
        return "stacked_bar", "类目和分组维度，适合 stacked_bar。"

    if _contains_any(normalized, _RANKING_KEYWORDS) or data_shape == "category_rank":
        return "bar", "类目排行/对比，适合 bar。"

    if _contains_any(normalized, _COMPOSITION_KEYWORDS) and 2 <= row_count <= 8:
        return "pie", "少量分类占比，适合 pie。"

    if data_shape == "distribution" and 2 <= row_count <= 8:
        return "pie", "少量分类分布，适合 pie。"

    if data_shape == "heatmap_matrix" and dimension_count >= 2:
        return "heatmap", "两个维度一个指标，适合 heatmap。"

    chart_type = shape_to_chart_type(data_shape)
    return chart_type, f"按数据形态 {data_shape} 选择 {chart_type}。"


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def _compact_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return rows[:8]


def _max_label_length(data_result: DataResult, field_name: str | None) -> int:
    if not field_name:
        return 0
    labels = [str(row.get(field_name, "")) for row in data_result.rows]
    return max((len(label) for label in labels), default=0)


def _first_metric_field(data_result: DataResult) -> str | None:
    for field in data_result.fields:
        if field.role == "metric":
            return field.name
    for field in data_result.fields:
        if field.type == "number":
            return field.name
    return None


def _first_dimension_field(data_result: DataResult) -> str | None:
    for field in data_result.fields:
        if field.role == "dimension":
            return field.name
    for field in data_result.fields:
        if field.type in {"string", "date"}:
            return field.name
    return None


def _second_dimension_field(data_result: DataResult, exclude: str | None) -> str | None:
    for field in data_result.fields:
        if field.name != exclude and field.role in {"dimension", "series"}:
            return field.name
    for field in data_result.fields:
        if field.name != exclude and field.type in {"string", "date"}:
            return field.name
    return None


def _title_for_source(data_result: DataResult) -> str:
    source = str(data_result.fields[0].name if data_result.fields else "").strip()
    return f"{source} 数据图表" if source else "智能报表图表"


def _palette_for_context(text: str) -> list[str]:
    normalized = text.lower()
    if any(kw in normalized for kw in ("attack", "攻击", "alert", "告警", "vuln", "漏洞")):
        return list(_ATTACK_PALETTE)
    if any(kw in normalized for kw in ("compliance", "合规", "risk", "风险")):
        return list(_COMPLIANCE_PALETTE)
    return list(_NEUTRAL_PALETTE)


def _is_visual_chart_type(chart_type: str | None) -> bool:
    return chart_type in _VISUAL_CHART_TYPES


def _is_chartable_data_result(data_result: DataResult) -> bool:
    if len(data_result.rows) <= 1:
        return False
    has_metric = any(field.role == "metric" or field.type == "number" for field in data_result.fields)
    has_dimension = any(field.role in {"dimension", "series"} and field.type != "number" for field in data_result.fields)
    return has_metric and has_dimension and data_result.shape in {
        "time_series", "category_rank", "distribution", "heatmap_matrix", "funnel_stage",
    }


def _join_reason(base: str, extra: str) -> str:
    if not base:
        return extra[:200]
    if extra in base:
        return base[:200]
    return f"{base} {extra}"[:200]
