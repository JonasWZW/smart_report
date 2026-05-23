"""Plan Graph + Render Graph 一体化入口。"""


import argparse
import asyncio
from pathlib import Path
import sys
from typing import Any
from apps.logger import get_logger
from apps.config import DEFAULT_EXPORT_DIR, DEFAULT_PLAN_AND_RENDER_THREAD_ID
from apps.plan_graph.main import run_plan_graph, write_result_file
from apps.render_graph.main import run_render



LOGGER = get_logger("plan_and_render")


async def run_plan_and_render(
        user_input: str,
        *,
        thread_id: str,
        recursion_limit: int = 50,
        output_dir: str | None = None,
) -> dict[str, Any]:
    """先执行 plan graph，再执行 render graph。"""
    normalized_input = user_input.strip()
    if not normalized_input:
        raise ValueError("user_input 不能为空。")

    export_dir = Path(output_dir or DEFAULT_EXPORT_DIR) / thread_id
    result_path = export_dir / "result.json"

    LOGGER.info(
        "run_plan_and_render 开始: thread_id={} recursion_limit={} output_dir={}",
        thread_id,
        recursion_limit,
        export_dir,
    )
    plan_state = await run_plan_graph(
        normalized_input,
        recursion_limit=recursion_limit,
        thread_id=thread_id,
    )
    write_result_file(str(result_path), plan_state)

    render_output = run_render(
        str(result_path),
        output_dir=str(export_dir),
        thread_id=f"render-{thread_id}",
    )

    output: dict[str, Any] = {
        **plan_state,
        "reportSections": render_output.get("reportSections", []),
        "render_errors": render_output.get("errors", []),
        "render_final_answer": render_output.get("final_answer"),
        "result_path": str(result_path),
        "render_result_path": str(export_dir / "render_result.json"),
        "html_path": str(export_dir / "report.html"),
    }
    LOGGER.info(
        "run_plan_and_render 完成: result_path={} render_result_path={} html_path={}",
        output["result_path"],
        output["render_result_path"],
        output["html_path"],
    )
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run Smart Report Plan + Render.")
    parser.add_argument(
        "user_input",
        nargs="?",
        help=f"用户的网络安全数据查询或报表需求。",
    )
    parser.add_argument(
        "--recursion-limit",
        type=int,
        default=200,
        help="LangGraph recursion_limit，默认 200。",
    )
    parser.add_argument(
        "--thread-id",
        default=DEFAULT_PLAN_AND_RENDER_THREAD_ID,
        help="LangGraph checkpointer 使用的 thread_id。",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="输出目录，默认为 plan_graph_exports。",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    asyncio.run(
        run_plan_and_render(
            args.user_input,
            recursion_limit=args.recursion_limit,
            thread_id=args.thread_id,
            output_dir=args.output_dir,
        )
    )


"""
  获取最近7天被攻击最多的Top5资产，并分析这些资产的风险情况。

  查询最近14天攻击事件趋势，分析攻击数量和拦截数量的变化。

  获取最近7天高危漏洞Top10，并分析这些漏洞是否影响高风险资产。

  查询最近30天告警数量趋势，并分析告警是否存在明显增长。

  获取最近7天未闭环的高优先级告警，并给出处置建议。

  查询当前资产暴露面Top10，并分析哪些暴露资产更容易成为攻击目标。

  获取最近30天漏洞修复 SLA 情况，并分析是否存在超期风险。

  查询合规检查失败项Top10，并分析主要合规薄弱点。

  获取最近7天攻击来源国家分布，并分析主要攻击来源区域。

  查询最近7天被攻击最多的资产，然后基于这些资产查询资产风险画像和未修复漏洞，最后给出处置优先级建议。

  查询最近14天钓鱼邮件告警趋势，并分析是否需要加强邮件安全防护。

  获取当前高风险资产清单，并查询这些资产关联的高危漏洞，分析优先修复顺序。

  查询最近30天应急响应工单处理情况，并分析平均响应时长和未完成工单风险。

  获取最近7天攻击类型分布，并分析主要攻击手法是否集中。

  查询最近30天合规基线通过率趋势，并分析是否存在持续下降的风险。

  获取最近7天安全告警Top类型，并结合攻击事件趋势分析当前安全运营压力。

  查询外网暴露资产列表，并分析这些资产的风险等级和建议收敛措施。

  获取最近30天漏洞按严重等级分布，并分析当前漏洞治理压力。

  查询最近7天攻击事件Top源IP，并分析这些源IP是否关联多个攻击目标。

  生成一份最近7天安全运营简报，包含攻击态势、资产风险、漏洞治理、告警响应和合规状态的综合分析。
"""
if __name__ == "__main__":
    import uuid

    uuid_str = str(uuid.uuid4())
    asyncio.run(
        run_plan_and_render(
            " 获取最近7天被攻击最多的Top5资产，并分析这些资产的漏洞情况。",
            thread_id=uuid_str,
            recursion_limit=200,
            output_dir=DEFAULT_EXPORT_DIR,
        )
    )
