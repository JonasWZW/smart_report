# Plan Graph 设计说明

## 目标

`plan_graph` 用来解决 domain agent 之间存在依赖关系的执行问题。

当前 graph 的一次性规划和并发执行模式，适合相互独立的数据查询；但在网络安全报表场景里，后续查询经常依赖前置查询结果。例如先通过攻击分析域拿到被攻击资产，再基于资产 ID 调用资产风险域和漏洞管理域。

因此 `plan_graph` 采用 `plan + executor + validator + re-plan` 的结构，用确定性的队列状态控制整体流程。

## 核心流程

```text
START
  -> plan
  -> executor
  -> validator
  -> re_plan
      -> execute: executor
      -> replan: re_plan
      -> analyze: analyze
      -> finish: END
      -> interrupt: END
      -> fail: END
```

re_plan 节点是整个 graph 的决策中心，接管了原 executor 的 summarizer 功能和 insert_before 判定逻辑：

1. 先判断是否应 END（validator 已拦截硬错误）
2. summarizer 评估 objective 是否达成
3. 根据 StepSummary 决策：success / insert_before / fail

## 流程图

```mermaid
graph TD
    START([START]) --> PLAN[plan]
    EXECUTOR[executor] --> VALIDATOR[validator]
    ANALYZE[analyze] --> END([END])

    PLAN -. next_action=execute .-> EXECUTOR
    PLAN -. next_action=finish,interrupt,fail .-> END

    VALIDATOR -. next_action=execute .-> EXECUTOR
    VALIDATOR -. next_action=replan .-> REPLAN
    VALIDATOR -. next_action=analyze .-> ANALYZE
    VALIDATOR -. next_action=finish,interrupt,fail .-> END

    REPLAN -. next_action=execute .-> EXECUTOR
    REPLAN -. next_action=analyze .-> ANALYZE
    REPLAN -. next_action=finish,interrupt,fail .-> END
```

## 状态设计

Graph state 只保留调度必须的信息。原始工具返回、详细调用轨迹和调试日志不应该无限制堆进 state。

```python
class GraphState(TypedDict):
    user_input: str
    plan_queue: list[PlanStep]
    finished_steps: list[PlanStep]
    current_step: PlanStep | None
    plan_result: dict[str, PlanExecutionResult]
    need_analysis: bool
    next_action: NextAction
    final_answer: str | None
    errors: list[str]
```

字段含义：

- `user_input`：用户原始需求。
- `plan_queue`：待执行计划队列，re_plan 可以有限制的插入。
- `finished_steps`：已完成计划队列，保存已完成的 `PlanStep`，不保存执行结果。
- `current_step`：当前被选择出来执行的计划步骤。
- `plan_result`：每个计划步骤的执行结果，key 为 `step_id`。
- `need_analysis`：由 planner 设置，决定队列清空后是否进入 analyze。
- `next_action`：图的流转控制字段，只能取固定枚举值。
- `final_answer`：最终回答或最终分析结果。
- `errors`：不可恢复错误或关键异常摘要。

## PlanStep

Planner 不加载完整 tool 参数和返回 schema，因此 PlanStep 不应该指定真实工具参数。

```python
class PlanStep(TypedDict):
    step_id: str
    domain_id: str
    objective: str
    depends_on: list[str]
    status: Literal["pending", "running", "success", "failed", "skipped"]
    insertion_attempts: NotRequired[int]  # insert_before 尝试次数，防无限循环
    is_insertion: NotRequired[bool]       # 是否为插入步骤，插入步骤不再允许二次插入
```

字段含义：

- `step_id`：计划步骤唯一标识。
- `domain_id`：需要调用的能力域。
- `objective`：该步骤要完成的业务目标。
- `depends_on`：依赖的前置步骤列表。
- `status`：当前步骤状态。
- `insertion_attempts`：insert_before 已尝试次数，最多 1 次，防止二次补充仍不足导致无限循环。
- `is_insertion`：标记是否为 insert_before 生成的补充步骤，插入步骤失败不允许再嵌套插入。

依赖关系只通过 `depends_on` 表达。Executor 执行当前步骤时，根据 `depends_on` 从 `plan_result` 读取前置结果，拼成上下文传给对应 domain agent。

`plan_queue + finished_steps` 共同构成完整计划轨迹。一个步骤完成后，从 `plan_queue` 队头出队，更新状态后追加到 `finished_steps`。

## PlanExecutionResult

```python
class PlanExecutionResult(TypedDict):
    step_id: str
    domain_id: str
    status: Literal["success", "failed", "insufficient_context"]
    summary: str
    tool_results: list[dict[str, Any]]
    error: str | None
    agent_conclusion: NotRequired[str]  # executor 写入的原始 LLM 结论
    validation: NotRequired[StepValidationResult]
    context_require: NotRequired[ContextRequire]
```

`status` 三种取值：

- `"success"`：步骤执行成功，目标达成。
- `"failed"`：步骤执行失败（异常或硬错误）。
- `"insufficient_context"`：步骤有部分数据但目标无法达成，需要补充前置上下文。

**注意**：executor 写入的初始 status 总是 `"success"`，summary 为原始 `agent_conclusion`。re_plan 的 summarizer 评估后，会覆写 `plan_result[step_id]`：objective 未达成时 status 改为 `"insufficient_context"`，summary 改为 `render_step_summary()` 的结构化摘要。

### ContextRequire

当 status 为 `"insufficient_context"` 时，`context_require` 描述缺失的上下文需求：

```python
class ContextRequire(TypedDict):
    gaps: list[str]              # 缺口描述
    suggested_domains: list[str] # 建议的能力域 ID
    suggested_objectives: list[str]  # 对应每个缺口的步骤目标
```

### StepValidationResult

```python
class StepValidationResult(TypedDict):
    step_id: str
    domain_id: str
    status: Literal["passed", "failed", "insufficient_context"]
    valid: bool
    summary: str
    warnings: list[str]
    errors: list[str]
```

## NextAction

```python
NextAction = Literal[
    "execute",
    "validate",
    "replan",
    "analyze",
    "finish",
    "interrupt",
    "fail",
]
```

`next_action` 是 graph 条件边的唯一判断依据，不依赖自然语言文本。

## 节点职责

### plan

输入用户需求、所有 domain 的抽象描述，以及每个 domain 下 tool 的简要描述，生成初始 `plan_queue`。

Planner 只负责生成计划，不负责选择具体 tool 参数，也不直接调用工具。

计划生成后会调用普通调度函数 `prepare_next_step`，把 `plan_queue` 队头设置为 `current_step`，并设置 `next_action = "execute"`。

### prepare_next_step

普通调度函数，不是 LangGraph 节点，不调用 LLM。

从 `plan_queue` 队头选择下一个步骤。如果队头步骤的 `depends_on` 都已出现在 `finished_steps` 中，写入 `current_step`，并设置 `next_action = "execute"`。

如果 `plan_queue` 为空，则进入 `analyze` 或 `finish`。

如果 `plan_queue` 不为空但没有可执行步骤，则进入 `replan`。

### executor

**纯执行节点**

只负责执行 `current_step`：

- 根据 `current_step.domain_id` 找到对应 domain agent
- 将用户需求、当前步骤目标、依赖步骤结果传入 agent
- 收集 agent 的原始执行结果（tool_results + agent_conclusion）
- 写入 `plan_result[step_id]`：status="success"，summary=agent_conclusion（原始 LLM 结论文本）

Executor 不修改计划，不决定下一步，不判断 objective 是否达成。

### validator

**硬错误门（Hard-error gate）。**

只拦截 executor 的硬失败：

- `result.status == "failed"` 或 `result.error` 存在 → 直接路由到 END（fail）
- 正常结果 → 路由到 `re_plan`

Validator 不做 summarizer，不做 objective 评估，不做 insert_before 判断。它只是一层薄拦截，防止 executor 崩溃或硬错误进入决策中心。

### re_plan

**决策中心。** 

三步决策流程：

1. **判断是否应 END**：validator 已拦截硬错误，re_plan 检查 `next_action == "fail"` 时直接返回
2. **summarizer 评估 objective**：调用 LLM 生成 `StepSummary`，包含 `answer`、`key_facts`、`insufficient_context`（bool）、`context_require`（仅当 insufficient_context=True）
3. **根据 StepSummary 决策**：
   - **objective 达成**（insufficient_context=False）：覆写 `plan_result[step_id]` 的 summary 为 `render_step_summary()` 输出，出队到 `finished_steps`，调用 `prepare_next_step`
   - **insufficient_context**：进入 insert_before 流程
   - **硬失败**：出队到 `finished_steps`（status=failed），路由到 END（fail）

#### insert_before 逻辑

当 re_plan 检测到 `insufficient_context=True` 时：

**安全门检查**：

- `is_insertion=True`？→ 直接 fail（插入步骤不允许嵌套插入）
- `insertion_attempts >= 1`？→ 直接 fail（已经补过一次还不够，不允许二次插入）
- `gap_count > 3`？→ 直接 fail（缺口太多，不值得补充）

**生成补充步骤**：调用 LLM（`generate_insertion_steps`），把当前步骤的 `context_require`、依赖上下文和域目录喂给 LLM，生成 `InsertionPlan`（每个缺口对应一个补充步骤，最多 3 个）。

```python
class InsertionStepDraft(BaseModel):
    domain_id: str    # 能力域 ID
    objective: str    # 补充步骤目标
    gap_index: int    # 对应 context_require.gaps 的索引

class InsertionPlan(BaseModel):
    insertion_steps: list[InsertionStepDraft]  # 最多 3 个
    replan_summary: str  # 补充计划说明
```

**队列重组**（`insert_steps_before_current`）：

以 p1→p2→p3(depends p2)→p4(depends p3) 为例，p3 发现 p2 上下文不足，需要插入 p3_pre1、p3_pre2：

```
原队列: [p3, p4]

重组后: [p3_pre_1, p3_pre_2, p3, p4]
```

依赖链更新：

- `p3_pre_1` depends_on: `[p2]`（p3 原有的 finished deps）
- `p3_pre_2` depends_on: `[p3_pre_1, p2]`（前一个插入步骤 + 原有 deps）
- `p3`（更新后）depends_on: `[p2, p3_pre_2]`（原有 deps + 最后一个插入步骤）
- `p4` depends_on: `[p3]` 不变（step_id 不变）

同时：

- 清除 `plan_result` 中 p3 的旧结果（确保重新执行）
- p3 的 `insertion_attempts` 设为 1
- 插入步骤的 `is_insertion` 设为 True

重组完成后调用 `prepare_next_step`，队头是 `p3_pre_1`（其 deps 已满足），`next_action="execute"`，流程回到 executor。

**后续执行**：补充步骤走 executor→validator→re_plan 正常流程，逐个完成后 p3 带着更丰富的上下文重新执行。如果仍然 insufficient_context，`insertion_attempts=1` 已到上限，re_plan 直接 fail。

#### 其他 re_plan 分支

- `execute`：当前步骤成功，继续选择下一步。
- `analyze`：计划执行完毕，需要进入综合分析。
- `finish`：计划执行完毕，且不需要额外分析。
- `interrupt`：缺少必须由用户补充的信息。
- `fail`：无法继续。
- `replan`：剩余队头依赖不满足（暂为停止态）。

是否进入 `analyze` 由 `need_analysis` state 字段控制，由 planner 在生成初始计划时设置。

### analyze

当所有计划步骤执行完毕且 `need_analysis=True` 时进入。

- 构建分析上下文：收集所有 `finished_steps` 及其 `plan_result`
- 调用 LLM 生成 `FinalAnalysis`（answer、key_findings、data_gaps、next_steps）
- 渲染为 `final_answer` 文本
- 设置 `next_action="finish"`，路由到 END

## 插入步骤 ID 生成规则

插入步骤 ID 格式为 `{original_step_id}_pre_{index}`，例如 `step_3_pre_1`、`step_3_pre_2`。

## 节点职责对比

| 节点 | 核心职责 | 是否调用 LLM | 是否修改计划 | 是否判断 objective |
|------|---------|-------------|-------------|-------------------|
| plan | 生成初始计划 | 是 | 是（初始化） | 否 |
| executor | 纯执行，收集原始结果 | 否（domain agent 内部会） | 否 | 否 |
| validator | 硬错误拦截 | 否 | 否 | 否 |
| re_plan | summarizer + 决策中心 | 是 | 是（insert_before） | 是 |
| analyze | 综合分析 | 是 | 否 | 否 |
