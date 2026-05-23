"""Plan Graph 的命令行运行入口。"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys
from typing import Any

from apps.config import DEFAULT_EXPORT_DIR, DEFAULT_PLAN_THREAD_ID
from apps.logger import get_logger
from apps.plan_graph.state import GraphState
from apps.plan_graph.trace import pretty_state
from apps.plan_graph.workflow import build_graph

LOGGER = get_logger("plan_graph.main")


def build_initial_state(user_input: str) -> GraphState:
    """构造 Plan Graph 的初始状态。"""
    return {
        "user_input": user_input.strip(),
        "plan_queue": [],
        "finished_steps": [],
        "current_step": None,
        "plan_result": {},
        "need_analysis": False,
        "next_action": "execute",
        "final_answer": None,
        "errors": [],
    }


async def run_plan_graph(
        user_input: str,
        *,
        recursion_limit: int = 50,
        thread_id: str = DEFAULT_PLAN_THREAD_ID,
        graph: Any | None = None,
) -> GraphState:
    """执行完整 Plan Graph 流程并返回最终状态。"""
    normalized_input = user_input.strip()
    if not normalized_input:
        raise ValueError("user_input 不能为空。")

    runnable = graph or build_graph()
    LOGGER.info(
        "开始执行 Plan Graph: input_length={} recursion_limit={} thread_id={}",
        len(normalized_input),
        recursion_limit,
        thread_id,
    )
    config = {
        "recursion_limit": recursion_limit,
        "configurable": {"thread_id": thread_id},
    }
    final_state = build_initial_state(normalized_input)
    if hasattr(runnable, "astream"):
        async for part in runnable.astream(
                final_state,
                config=config,
                version="v2",
                stream_mode="updates",
        ):
            if part["type"] == "updates":
                for node_name, state in part["data"].items():
                    LOGGER.info("\n{}", pretty_state(state, title=f"!!!stream_node: {node_name}"))
                    final_state = {**final_state, **state}
    else:
        invoked_state = await runnable.ainvoke(final_state, config=config)
        if isinstance(invoked_state, dict):
            final_state = {**final_state, **invoked_state}
    LOGGER.info(
        "Plan Graph 执行完成: next_action={} finished_count={} error_count={}",
        final_state.get("next_action"),
        len(final_state.get("finished_steps", [])),
        len(final_state.get("errors", [])),
    )
    return final_state


def dump_json(data: Any) -> str:
    """序列化 CLI 输出。"""
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def compact_plan_result(state: GraphState) -> dict[str, Any]:
    """生成不包含 tool payload 的精简执行结果。"""
    plan_result = state.get("plan_result", {})
    finished_steps: list[dict[str, Any]] = []
    for step in state.get("finished_steps", []):
        step_id = step.get("step_id")
        step_result = plan_result.get(step_id, {}) if step_id else {}
        finished_steps.append(
            {
                "step_id": step_id,
                "domain_id": step.get("domain_id") or step_result.get("domain_id"),
                "status": step.get("status") or step_result.get("status"),
                "summary": step_result.get("summary") or step.get("summary"),
            }
        )

    return {
        "next_action": state.get("next_action"),
        "need_analysis": state.get("need_analysis", False),
        "final_answer": state.get("final_answer"),
        "plan_queue": state.get("plan_queue", []),
        "finished_steps": finished_steps,
        "errors": state.get("errors", []),
    }


def write_result_file(path: str, payload: Any) -> None:
    """把执行结果写入 JSON 文件。"""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(dump_json(payload), encoding="utf-8")
    LOGGER.info("执行结果已写入: path={}", output_path)


async def run_cli(
        user_input: str,
        recursion_limit: int,
        thread_id: str = DEFAULT_PLAN_THREAD_ID,
) -> Any:
    """执行 CLI 参数对应的 Plan Graph，并写出 result.json。"""
    LOGGER.info("run_cli 开始: thread_id={}", thread_id)
    plan_state = await run_plan_graph(user_input, recursion_limit=recursion_limit, thread_id=thread_id)

    result_file = Path(DEFAULT_EXPORT_DIR) / thread_id / "result.json"
    write_result_file(str(result_file), plan_state)

    LOGGER.info("run_cli 完成: result_path={} finished_count={} error_count={}", result_file,
                len(plan_state.get("finished_steps", [])), len(plan_state.get("errors", [])))
    return plan_state


def build_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器。"""
    parser = argparse.ArgumentParser(description="Run Smart Report Plan Graph.")
    parser.add_argument(
        "user_input",
        nargs="?",
        help=f"用户的网络安全数据查询或报表需求。",
    )
    parser.add_argument(
        "--recursion-limit",
        type=int,
        default=200,
        help="LangGraph recursion_limit，默认 50。",
    )
    parser.add_argument(
        "--thread-id",
        default=DEFAULT_PLAN_THREAD_ID,
        help="LangGraph checkpointer 使用的 thread_id。",
    )
    return parser


def main() -> None:
    """命令行入口。"""
    parser = build_parser()
    args = parser.parse_args()
    asyncio.run(
        run_cli(
            args.user_input,
            args.recursion_limit,
            args.thread_id,
        )
    )


if __name__ == "__main__":
    # main()
    import uuid

    uuid_str = str(uuid.uuid4())
    play_load = asyncio.run(run_cli("获取最近7天被攻击top5设备，并分析这些设备的资产风险和漏洞情况", 200, uuid_str))
