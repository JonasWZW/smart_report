"""Render Graph 的命令行运行入口。

读取指定路径的 JSON 文件（plan_graph 输出），构建 render graph workflow 生成渲染结果。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from apps.config import DEFAULT_RENDER_THREAD_ID
from apps.logger import get_logger
from apps.render_graph.workflow import build_render_graph

LOGGER = get_logger("render_graph.main")


def load_plan_result(path: str) -> dict[str, Any]:
    """从 JSON 文件加载 plan_graph 输出。"""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"文件不存在: {path}")
    with file_path.open(encoding="utf-8") as f:
        data = json.load(f)
    LOGGER.info("加载 JSON: path={} keys={}", path, list(data.keys()))
    return data


def run_render(
    json_path: str,
    *,
    output_dir: str | None = None,
    thread_id: str = DEFAULT_RENDER_THREAD_ID,
) -> dict[str, Any]:
    """从 JSON 文件运行 render graph workflow。"""
    plan_data = load_plan_result(json_path)

    render_state = {
        "user_input": plan_data.get("user_input", ""),
        "finished_steps": plan_data.get("finished_steps", []),
        "plan_result": plan_data.get("plan_result", {}),
    }
    LOGGER.info(
        "run_render 开始: user_input={} finished_count={} thread_id={}",
        render_state["user_input"][:60],
        len(render_state["finished_steps"]),
        thread_id,
    )

    graph = build_render_graph()
    result = graph.invoke(
        render_state,
        config={"configurable": {"thread_id": thread_id}},
    )

    output: dict[str, Any] = {
        "user_input": render_state["user_input"],
        "reportSections": result.get("report_sections", []),
        "errors": result.get("errors", []),
        "final_answer": plan_data.get("final_answer"),
    }

    # 写入输出文件
    if output_dir is None:
        output_dir = str(Path(json_path).parent)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    json_output = out_path / "render_result.json"
    json_output.write_text(
        json.dumps(output, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    LOGGER.info("JSON 结果已写入: path={}", json_output)

    # HTML 报告
    if output.get("reportSections"):
        from apps.render_graph.export_html_report import export_html_report

        html_output = out_path / "report.html"
        export_html_report(output, html_output)
        LOGGER.info("HTML 报告已导出: path={}", html_output)

    LOGGER.info(
        "run_render 完成: section_count={} error_count={}",
        len(output["reportSections"]),
        len(output["errors"]),
    )
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Render Graph: 从 plan_graph 输出的 JSON 生成渲染结果。",
    )
    parser.add_argument(
        "json_path",
        help="plan_graph 输出的 JSON 文件路径",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="输出目录，默认为 JSON 文件所在目录",
    )
    parser.add_argument(
        "--thread-id",
        default=DEFAULT_RENDER_THREAD_ID,
        help="LangGraph checkpointer 使用的 thread_id",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    run_render(
        args.json_path,
        output_dir=args.output_dir,
        thread_id=args.thread_id,
    )


if __name__ == "__main__":
    # main()
    run_render(
        r".\plan_graph_exports\250ae8b7-4b8e-4e95-8a4d-a08f549cf29f\result.json",
        # output_dir=,
        # thread_id=,
    )
