"""Select report display candidates from prepared data results.

Plan execution may intentionally fetch overlapping evidence so later steps have
enough context. This module keeps raw execution output intact and only decides
which prepared datasets should become report blocks.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from apps.config import get_settings
from apps.logger import get_logger
from apps.render_graph.schemas import DataResult

LOGGER = get_logger("render_graph.display_candidates")

DisplayAction = Literal["render", "reuse", "merge", "keep_related", "suppress"]
PlannerCallable = Callable[["DisplayCandidateCluster"], "DisplayCandidatePlan"]

_INSERTION_STEP_RE = re.compile(r"^(?P<origin>.+)_pre_\d+$")
_MAX_SAMPLE_ROWS = 3


class DisplayCandidateDecision(BaseModel):
    """LLM decision for one prepared dataset."""

    datasetId: str = Field(description="The datasetId from the candidate card.")
    action: DisplayAction = Field(description="How this dataset should be handled for report display.")
    targetDatasetId: str | None = Field(default=None, description="Target dataset for reuse/merge/suppress if any.")
    reason: str = Field(default="", description="Short reason grounded in objectives and fields.")


class DisplayCandidatePlan(BaseModel):
    """LLM display plan for a small candidate cluster."""

    decisions: list[DisplayCandidateDecision] = Field(default_factory=list)


@dataclass(frozen=True)
class DisplayCandidateCard:
    """Compact context sent to the display planner."""

    datasetId: str
    stepId: str
    domainId: str
    objective: str
    isInsertion: bool
    sourceTools: list[str]
    rowCount: int
    fields: list[str]
    metricFields: list[str]
    sampleRows: list[dict[str, Any]]

    def to_prompt_dict(self) -> dict[str, Any]:
        return {
            "datasetId": self.datasetId,
            "stepId": self.stepId,
            "domainId": self.domainId,
            "objective": self.objective,
            "isInsertion": self.isInsertion,
            "sourceTools": self.sourceTools,
            "rowCount": self.rowCount,
            "fields": self.fields,
            "metricFields": self.metricFields,
            "sampleRows": self.sampleRows,
        }


@dataclass(frozen=True)
class DisplayCandidateCluster:
    """A small set of datasets worth comparing."""

    reason: str
    user_input: str
    cards: list[DisplayCandidateCard]

    def to_prompt_payload(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "userInput": self.user_input,
            "candidates": [card.to_prompt_dict() for card in self.cards],
        }


@dataclass
class _Candidate:
    step_id: str
    step: dict[str, Any]
    data_result: DataResult
    order: int
    suppressed_by: str | None = None
    action: str | None = None
    reason: str | None = None

    @property
    def dataset_id(self) -> str:
        return self.data_result.dataResultId

    @property
    def is_suppressed(self) -> bool:
        return self.suppressed_by is not None


def select_display_data_results(
    finished_steps: list[dict[str, Any]],
    data_groups: dict[str, list[DataResult]],
    *,
    user_input: str = "",
    planner: PlannerCallable | None = None,
) -> tuple[dict[str, list[DataResult]], dict[str, list[dict[str, str]]]]:
    """Return DataResults that should be rendered as report blocks.

    Processing order:
    1. exact duplicate data is reused deterministically;
    2. related candidate clusters are built from same-step, same-domain
       dependency paths, and insertion families;
    3. LLM display decisions are validated before suppressing anything.
    """
    candidates = _flatten_candidates(finished_steps, data_groups)
    LOGGER.info(
        "展示候选选择开始: step_count={} candidate_count={} step_ids={}",
        len(finished_steps),
        len(candidates),
        [str(step.get("step_id") or "") for step in finished_steps],
    )
    if not candidates:
        LOGGER.info("展示候选选择结束: 无候选数据，直接返回。")
        return data_groups, {}

    candidate_by_id = {candidate.dataset_id: candidate for candidate in candidates}
    _suppress_exact_duplicates(candidates)
    _suppress_same_source_entity_overlaps(candidates)

    semantic_planner = planner or _configured_llm_planner()
    if semantic_planner is not None:
        clusters = _build_candidate_clusters(
            finished_steps=finished_steps,
            candidates=[candidate for candidate in candidates if not candidate.is_suppressed],
            user_input=user_input,
        )
        for cluster in clusters:
            active_ids = {
                card.datasetId
                for card in cluster.cards
                if not candidate_by_id[card.datasetId].is_suppressed
            }
            if len(active_ids) < 2:
                continue
            active_cluster = DisplayCandidateCluster(
                reason=cluster.reason,
                user_input=cluster.user_input,
                cards=[card for card in cluster.cards if card.datasetId in active_ids],
            )
            LOGGER.info(
                "展示候选 LLM 簇开始: reason={} dataset_ids={}",
                active_cluster.reason,
                [card.datasetId for card in active_cluster.cards],
            )
            try:
                plan = semantic_planner(active_cluster)
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("展示候选 LLM 规划失败，跳过该候选簇: reason={} error={}", cluster.reason, exc)
                continue
            LOGGER.info(
                "展示候选 LLM 簇结果: reason={} decisions={}",
                active_cluster.reason,
                [decision.model_dump() for decision in plan.decisions],
            )
            _apply_validated_plan(plan, active_cluster, candidate_by_id)
    else:
        LOGGER.info("展示候选 LLM 未启用，仅执行完全重复数据复用。")

    return _build_selection_result(finished_steps, data_groups, candidates)


def _flatten_candidates(
    finished_steps: list[dict[str, Any]],
    data_groups: dict[str, list[DataResult]],
) -> list[_Candidate]:
    candidates: list[_Candidate] = []
    order = 0
    for step in finished_steps:
        step_id = str(step.get("step_id") or "")
        for data_result in data_groups.get(step_id, []):
            candidates.append(_Candidate(step_id=step_id, step=step, data_result=data_result, order=order))
            order += 1
    return candidates


def _suppress_exact_duplicates(candidates: list[_Candidate]) -> None:
    by_fingerprint: dict[str, list[_Candidate]] = {}
    for candidate in candidates:
        by_fingerprint.setdefault(_data_fingerprint(candidate.data_result), []).append(candidate)

    for duplicate_group in by_fingerprint.values():
        if len(duplicate_group) < 2:
            continue
        winner = max(duplicate_group, key=_candidate_priority)
        LOGGER.info(
            "展示候选完全重复: winner={} duplicates={}",
            winner.dataset_id,
            [
                {
                    "datasetId": candidate.dataset_id,
                    "stepId": candidate.step_id,
                    "sourceTools": _source_tools(candidate.data_result),
                    "rowCount": candidate.data_result.rowCount,
                }
                for candidate in duplicate_group
            ],
        )
        for candidate in duplicate_group:
            if candidate is winner:
                continue
            candidate.suppressed_by = winner.dataset_id
            candidate.action = "reuse"
            candidate.reason = "exact_duplicate"


def _suppress_same_source_entity_overlaps(candidates: list[_Candidate]) -> None:
    """Suppress later candidates that repeat the same source-tool/entity slice.

    This handles cross-step expansions that keep the same entity set but add
    more rows/details from the same tool chain. We keep the earliest narrative
    occurrence and suppress later repeats.
    """
    grouped: dict[tuple[str, tuple[str, ...], tuple[str, tuple[str, ...]]], list[_Candidate]] = {}
    for candidate in candidates:
        if candidate.is_suppressed:
            continue
        source_tools = tuple(_source_tools(candidate.data_result))
        if not source_tools:
            continue
        entity_signature = _entity_signature(candidate.data_result)
        if entity_signature is None:
            continue
        key = (
            str(candidate.step.get("domain_id") or ""),
            source_tools,
            entity_signature,
        )
        grouped.setdefault(key, []).append(candidate)

    for duplicate_group in grouped.values():
        if len(duplicate_group) < 2:
            continue
        winner = max(duplicate_group, key=_candidate_priority)
        LOGGER.info(
            "展示候选同源重复: winner={} duplicates={}",
            winner.dataset_id,
            [
                {
                    "datasetId": candidate.dataset_id,
                    "stepId": candidate.step_id,
                    "sourceTools": _source_tools(candidate.data_result),
                    "rowCount": candidate.data_result.rowCount,
                    "entitySignature": _entity_signature(candidate.data_result),
                }
                for candidate in duplicate_group
            ],
        )
        for candidate in duplicate_group:
            if candidate is winner:
                continue
            candidate.suppressed_by = winner.dataset_id
            candidate.action = "reuse"
            candidate.reason = "same_source_entity_overlap"


def _configured_llm_planner() -> PlannerCallable | None:
    if os.getenv("SMART_REPORT_DISABLE_LLM") == "1":
        return None
    settings = get_settings()
    if not settings.model:
        return None

    def planner(cluster: DisplayCandidateCluster) -> DisplayCandidatePlan:
        model = init_chat_model(settings.model, temperature=0, **settings.init_chat_model_kwargs())
        structured_model = model.with_structured_output(DisplayCandidatePlan)
        prompt = _build_planner_prompt(cluster)
        LOGGER.info("展示候选 LLM prompt: reason={}\n{}", cluster.reason, prompt)
        raw_plan = structured_model.invoke([HumanMessage(content=prompt)])
        plan = DisplayCandidatePlan.model_validate(raw_plan) if isinstance(raw_plan, dict) else raw_plan
        LOGGER.info(
            "展示候选 LLM raw_result: reason={} result={}",
            cluster.reason,
            plan.model_dump() if hasattr(plan, "model_dump") else plan,
        )
        return plan

    return planner


def _build_planner_prompt(cluster: DisplayCandidateCluster) -> str:
    payload = cluster.to_prompt_payload()
    return (
        "你是网络安全报表的展示编排器。你只决定这些候选数据集在报告里是否需要单独展示。\n"
        "不要根据执行步骤数量机械保留图表，要判断每个候选是否给用户带来新增展示价值。\n\n"
        "动作定义:\n"
        "- render: 单独展示。\n"
        "- keep_related: 与其他候选相关，但仍应单独展示。\n"
        "- reuse: 与 targetDatasetId 完全或高度重合，复用目标展示。\n"
        "- merge: 信息可合并到 targetDatasetId 的展示中，不单独出图。\n"
        "- suppress: 没有新增展示价值，不展示。仅用于同一目标下的字段子集或纯重复。\n\n"
        "判断原则:\n"
        "1. 有独有核心指标的数据集通常要 render/keep_related，不能被 suppress。\n"
        "2. 不同 step objective 表达不同分析意图时，除非确实没有新增字段或指标，否则应 keep_related。\n"
        "3. insertion step 可以降低展示优先级，但不能仅因为是 insertion 就删除。\n"
        "4. 跨 step 发生重复或包含关系时，优先保留更早出现的数据集，后续数据集复用或合并到前序展示。\n"
        "5. 字段更丰富的数据集可以承载字段子集数据集的展示，但不能破坏前后行文顺序。\n"
        "6. 只基于下面的候选摘要判断，不要编造字段或数据。\n\n"
        f"候选簇:\n{json.dumps(payload, ensure_ascii=False, indent=2, default=str)}\n\n"
        "请返回结构化 DisplayCandidatePlan。"
    )


def _build_candidate_clusters(
    *,
    finished_steps: list[dict[str, Any]],
    candidates: list[_Candidate],
    user_input: str,
) -> list[DisplayCandidateCluster]:
    candidate_ids_by_step: dict[str, list[str]] = {}
    candidate_by_id = {candidate.dataset_id: candidate for candidate in candidates}
    for candidate in candidates:
        candidate_ids_by_step.setdefault(candidate.step_id, []).append(candidate.dataset_id)

    raw_clusters: list[tuple[str, set[str]]] = []

    for step_id, dataset_ids in candidate_ids_by_step.items():
        if len(dataset_ids) > 1:
            raw_clusters.append((f"same_step:{step_id}", set(dataset_ids)))

    raw_clusters.extend(_same_domain_dependency_clusters(finished_steps, candidate_ids_by_step))
    raw_clusters.extend(_insertion_family_clusters(finished_steps, candidate_ids_by_step))

    clusters: list[DisplayCandidateCluster] = []
    seen: set[frozenset[str]] = set()
    raw_clusters.sort(key=lambda item: len(item[1]), reverse=True)
    seen_supersets: list[set[str]] = []
    for reason, dataset_ids in raw_clusters:
        dataset_ids = {dataset_id for dataset_id in dataset_ids if dataset_id in candidate_by_id}
        if len(dataset_ids) < 2:
            continue
        if any(dataset_ids <= seen_set for seen_set in seen_supersets):
            continue
        key = frozenset(dataset_ids)
        if key in seen:
            continue
        seen.add(key)
        seen_supersets.append(set(dataset_ids))
        cards = [_candidate_card(candidate_by_id[dataset_id]) for dataset_id in sorted(dataset_ids)]
        clusters.append(DisplayCandidateCluster(reason=reason, user_input=user_input, cards=cards))

    LOGGER.info(
        "展示候选簇构建完成: cluster_count={} clusters={}",
        len(clusters),
        [{"reason": cluster.reason, "dataset_ids": [card.datasetId for card in cluster.cards]} for cluster in clusters],
    )
    return clusters


def _same_domain_dependency_clusters(
    finished_steps: list[dict[str, Any]],
    candidate_ids_by_step: dict[str, list[str]],
) -> list[tuple[str, set[str]]]:
    steps_by_id = {str(step.get("step_id") or ""): step for step in finished_steps}
    step_ids = [step_id for step_id in steps_by_id if step_id in candidate_ids_by_step]
    edges_by_domain: dict[str, dict[str, set[str]]] = {}

    for idx, left_id in enumerate(step_ids):
        left_step = steps_by_id[left_id]
        left_domain = str(left_step.get("domain_id") or "")
        if not left_domain:
            continue
        for right_id in step_ids[idx + 1:]:
            right_step = steps_by_id[right_id]
            if str(right_step.get("domain_id") or "") != left_domain:
                continue
            if _has_dependency_path(left_id, right_id, steps_by_id) or _has_dependency_path(right_id, left_id, steps_by_id):
                graph = edges_by_domain.setdefault(left_domain, {})
                graph.setdefault(left_id, set()).add(right_id)
                graph.setdefault(right_id, set()).add(left_id)

    clusters: list[tuple[str, set[str]]] = []
    for domain_id, graph in edges_by_domain.items():
        visited: set[str] = set()
        for step_id in graph:
            if step_id in visited:
                continue
            component = _connected_component(step_id, graph, visited)
            if len(component) < 2:
                continue
            dataset_ids = {dataset_id for member in component for dataset_id in candidate_ids_by_step.get(member, [])}
            clusters.append((f"same_domain_dependency:{domain_id}:{','.join(sorted(component))}", dataset_ids))
    return clusters


def _connected_component(start_step_id: str, graph: dict[str, set[str]], visited: set[str]) -> set[str]:
    component: set[str] = set()
    stack = [start_step_id]
    while stack:
        step_id = stack.pop()
        if step_id in visited:
            continue
        visited.add(step_id)
        component.add(step_id)
        stack.extend(neighbor for neighbor in graph.get(step_id, set()) if neighbor not in visited)
    return component


def _insertion_family_clusters(
    finished_steps: list[dict[str, Any]],
    candidate_ids_by_step: dict[str, list[str]],
) -> list[tuple[str, set[str]]]:
    step_ids = {str(step.get("step_id") or "") for step in finished_steps}
    family_steps: dict[str, set[str]] = {}
    for step_id in step_ids:
        match = _INSERTION_STEP_RE.match(step_id)
        if not match:
            continue
        origin_step_id = match.group("origin")
        members = {step_id}
        if origin_step_id in step_ids:
            members.add(origin_step_id)
        for other_step_id in step_ids:
            other_match = _INSERTION_STEP_RE.match(other_step_id)
            if other_match and other_match.group("origin") == origin_step_id:
                members.add(other_step_id)
        if len(members) > 1:
            family_steps.setdefault(origin_step_id, set()).update(members)

    clusters: list[tuple[str, set[str]]] = []
    for origin_step_id, members in family_steps.items():
        dataset_ids = {dataset_id for step_id in members for dataset_id in candidate_ids_by_step.get(step_id, [])}
        clusters.append((f"insertion_family:{origin_step_id}", dataset_ids))
    return clusters


def _has_dependency_path(source_step_id: str, target_step_id: str, steps_by_id: dict[str, dict[str, Any]]) -> bool:
    stack = [target_step_id]
    visited: set[str] = set()
    while stack:
        step_id = stack.pop()
        if step_id in visited:
            continue
        visited.add(step_id)
        step = steps_by_id.get(step_id)
        if not step:
            continue
        dependencies = [str(dep) for dep in step.get("depends_on", [])]
        if source_step_id in dependencies:
            return True
        stack.extend(dep for dep in dependencies if dep not in visited)
    return False


def _candidate_card(candidate: _Candidate) -> DisplayCandidateCard:
    data_result = candidate.data_result
    return DisplayCandidateCard(
        datasetId=data_result.dataResultId,
        stepId=candidate.step_id,
        domainId=str(candidate.step.get("domain_id") or ""),
        objective=str(candidate.step.get("objective") or ""),
        isInsertion=_is_insertion_step(candidate.step),
        sourceTools=_source_tools(data_result),
        rowCount=data_result.rowCount,
        fields=[field.name for field in data_result.fields],
        metricFields=list(data_result.metricFields),
        sampleRows=data_result.rows[:_MAX_SAMPLE_ROWS],
    )


def _apply_validated_plan(
    plan: DisplayCandidatePlan,
    cluster: DisplayCandidateCluster,
    candidate_by_id: dict[str, _Candidate],
) -> None:
    cluster_ids = {card.datasetId for card in cluster.cards}
    for decision in plan.decisions:
        candidate = candidate_by_id.get(decision.datasetId)
        if candidate is None or candidate.is_suppressed or decision.datasetId not in cluster_ids:
            continue
        if decision.action in {"render", "keep_related"}:
            continue

        target = candidate_by_id.get(decision.targetDatasetId or "")
        if target is None or target.is_suppressed or target.dataset_id not in cluster_ids:
            LOGGER.info("展示候选决策被拒绝: dataset={} action={} reason=invalid_target", decision.datasetId, decision.action)
            continue

        allowed, validation_reason = _validate_non_render_decision(candidate, target, decision)
        if not allowed:
            LOGGER.info(
                "展示候选决策被保护规则拒绝: dataset={} target={} action={} reason={} llm_reason={}",
                candidate.dataset_id,
                target.dataset_id,
                decision.action,
                validation_reason,
                decision.reason,
            )
            continue

        candidate.suppressed_by = target.dataset_id
        candidate.action = decision.action
        candidate.reason = f"llm_{decision.action}:{decision.reason or validation_reason}"
        LOGGER.info(
            "展示候选决策通过: dataset={} target={} action={} validation={} llm_reason={}",
            candidate.dataset_id,
            target.dataset_id,
            decision.action,
            validation_reason,
            decision.reason,
        )


def _validate_non_render_decision(
    candidate: _Candidate,
    target: _Candidate,
    decision: DisplayCandidateDecision,
) -> tuple[bool, str]:
    if candidate.step_id != target.step_id and candidate.order < target.order:
        return False, "cross_step_decision_must_preserve_narrative_order"

    if _data_fingerprint(candidate.data_result) == _data_fingerprint(target.data_result):
        return True, "exact_duplicate"

    if _unique_metric_fields(candidate.data_result, target.data_result):
        return False, "candidate_has_unique_metric_fields"

    same_objective = _normalized_objective(candidate.step) == _normalized_objective(target.step)
    same_step = candidate.step_id == target.step_id
    subset_of_target = _is_ordered_field_subset(candidate.data_result, target.data_result)

    if decision.action == "suppress" and not (same_step or same_objective):
        return False, "suppress_requires_same_step_or_same_objective"

    if subset_of_target:
        return True, "candidate_is_ordered_field_subset_without_unique_metrics"

    if decision.action in {"reuse", "merge"} and same_objective:
        return True, "same_objective_without_unique_metrics"

    return False, "not_exact_duplicate_or_safe_subset"


def _build_selection_result(
    finished_steps: list[dict[str, Any]],
    data_groups: dict[str, list[DataResult]],
    candidates: list[_Candidate],
) -> tuple[dict[str, list[DataResult]], dict[str, list[dict[str, str]]]]:
    filtered: dict[str, list[DataResult]] = {}
    suppressed: dict[str, list[dict[str, str]]] = {}

    for candidate in candidates:
        if candidate.is_suppressed:
            suppressed.setdefault(candidate.step_id, []).append(
                {
                    "datasetId": candidate.dataset_id,
                    "suppressedBy": candidate.suppressed_by or "",
                    "action": candidate.action or "suppress",
                    "reason": candidate.reason or "",
                }
            )
            LOGGER.info(
                "展示候选去重: step_id={} dataset={} suppressed_by={} action={} reason={}",
                candidate.step_id,
                candidate.dataset_id,
                candidate.suppressed_by,
                candidate.action,
                candidate.reason,
            )
            continue
        filtered.setdefault(candidate.step_id, []).append(candidate.data_result)

    for step in finished_steps:
        step_id = str(step.get("step_id") or "")
        if step_id in data_groups and step_id not in filtered:
            filtered[step_id] = []

    return filtered, suppressed


def _candidate_priority(candidate: _Candidate) -> tuple[int, int, int, int, int]:
    data_result = candidate.data_result
    return (
        -candidate.order,
        0 if _is_insertion_step(candidate.step) else 1,
        len(data_result.fields),
        len(data_result.metricFields),
        len(str(candidate.step.get("objective") or "")),
    )


_ENTITY_SIGNATURE_KEYS = (
    "asset_id",
    "asset_name",
    "cve",
    "ip",
    "severity",
    "status",
    "date",
)


def _entity_signature(data_result: DataResult) -> tuple[str, tuple[str, ...]] | None:
    """Return a compact identity signature for repeat detection."""
    for key in _ENTITY_SIGNATURE_KEYS:
        values: list[str] = []
        for row in data_result.rows:
            value = _normalize_value(row.get(key))
            if value:
                values.append(value)
        unique_values = tuple(sorted(set(values)))
        if len(unique_values) >= 2:
            return key, unique_values
    return None


def _is_insertion_step(step: dict[str, Any]) -> bool:
    return bool(step.get("is_insertion"))


def _data_fingerprint(data_result: DataResult) -> str:
    payload = {
        "fields": [{"name": field.name, "type": field.type, "role": field.role} for field in data_result.fields],
        "rows": data_result.rows,
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)


def _source_tools(data_result: DataResult) -> list[str]:
    names: list[str] = []
    for arg in data_result.arguments:
        tool_name = str(arg.get("_tool_name") or arg.get("tool_name") or "").strip()
        if tool_name and tool_name not in names:
            names.append(tool_name)
    return names if names else ["unknown"]


def _unique_metric_fields(left: DataResult, right: DataResult) -> set[str]:
    return set(left.metricFields) - set(right.metricFields)


def _is_ordered_field_subset(left: DataResult, right: DataResult) -> bool:
    left_fields = [field.name for field in left.fields]
    right_fields = {field.name for field in right.fields}
    if not left_fields or not set(left_fields) < right_fields:
        return False
    if left.rowCount != right.rowCount:
        return False
    for left_row, right_row in zip(left.rows, right.rows):
        for field_name in left_fields:
            if _normalize_value(left_row.get(field_name)) != _normalize_value(right_row.get(field_name)):
                return False
    return True


def _normalized_objective(step: dict[str, Any]) -> str:
    return str(step.get("objective") or "").strip()


def _normalize_value(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()
