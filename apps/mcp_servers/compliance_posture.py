"""合规态势能力域 mock FastMCP server。"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from apps.mcp_servers.common import clamp_int, columns, data_result, date_points, run_server

DOMAIN_ID = "compliance_posture"
DEFAULT_PORT = 9105

mcp = FastMCP(
    name="mock-compliance-posture",
    instructions="Mock MCP server for baseline checks, security score, policy violations, and KPI posture.",
)


@mcp.tool(tags={DOMAIN_ID})
def get_security_score() -> dict[str, Any]:
    """获取整体安全评分和分项评分数据。"""
    rows = [
        {"dimension": "attack_defense", "score": 86, "weight": 0.25},
        {"dimension": "asset_security", "score": 78, "weight": 0.20},
        {"dimension": "vulnerability_management", "score": 74, "weight": 0.20},
        {"dimension": "alert_response", "score": 82, "weight": 0.20},
        {"dimension": "compliance", "score": 88, "weight": 0.15},
    ]
    return data_result(
        rows=rows,
        columns=columns(("dimension", "string"), ("score", "number"), ("weight", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_baseline_check_summary() -> dict[str, Any]:
    """获取基线检查结果汇总数据。"""
    rows = [
        {"status": "passed", "check_count": 814},
        {"status": "warning", "check_count": 96},
        {"status": "failed", "check_count": 37},
        {"status": "not_applicable", "check_count": 51},
    ]
    return data_result(
        rows=rows,
        columns=columns(("status", "string"), ("check_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_policy_violation_trend(days: int = 30) -> dict[str, Any]:
    """获取策略违规趋势数据。"""
    days = clamp_int(days, default=30)
    rows = [
        {"date": point.isoformat(), "violation_count": 24 + index % 12, "fixed_count": 18 + (index * 2) % 9}
        for index, point in enumerate(date_points(days))
    ]
    return data_result(
        rows=rows,
        columns=columns(("date", "date"), ("violation_count", "number"), ("fixed_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_department_risk_ranking(top_n: int = 10) -> dict[str, Any]:
    """获取部门风险排行数据。"""
    top_n = clamp_int(top_n, default=10, maximum=10)
    rows = [
        {"department": "online_banking", "risk_score": 89, "failed_check_count": 18},
        {"department": "platform", "risk_score": 84, "failed_check_count": 15},
        {"department": "data_center", "risk_score": 81, "failed_check_count": 12},
        {"department": "infrastructure", "risk_score": 76, "failed_check_count": 9},
        {"department": "office_it", "risk_score": 69, "failed_check_count": 7},
        {"department": "security_ops", "risk_score": 63, "failed_check_count": 5},
    ][:top_n]
    return data_result(
        rows=rows,
        columns=columns(("department", "string"), ("risk_score", "number"), ("failed_check_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_compliance_gap_details(limit: int = 20) -> dict[str, Any]:
    """获取合规差距明细数据。"""
    limit = clamp_int(limit, default=20, maximum=50)
    controls = ["password_policy", "log_retention", "host_hardening", "network_acl", "backup_verification"]
    rows = []
    for index in range(limit):
        rows.append(
            {
                "gap_id": f"gap-{index + 1:04d}",
                "control": controls[index % len(controls)],
                "severity": "high" if index % 4 == 0 else "medium",
                "owner": ["online_banking", "platform", "data_center", "office_it"][index % 4],
                "due_date": "2026-05-30",
                "status": "open" if index % 3 else "in_progress",
            }
        )
    return data_result(
        rows=rows,
        columns=columns(
            ("gap_id", "string"),
            ("control", "string"),
            ("severity", "string"),
            ("owner", "string"),
            ("due_date", "date"),
            ("status", "string"),
        ),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_security_kpi_summary(days: int = 30) -> dict[str, Any]:
    """获取安全运营 KPI 汇总数据。"""
    days = clamp_int(days, default=30)
    rows = [
        {"kpi": "asset_coverage_rate", "value": 0.97},
        {"kpi": "edr_online_rate", "value": 0.94},
        {"kpi": "critical_patch_sla_rate", "value": 0.86},
        {"kpi": "alert_close_rate", "value": 0.91},
        {"kpi": "baseline_pass_rate", "value": 0.88},
    ]
    return data_result(
        rows=rows,
        columns=columns(("kpi", "string"), ("value", "number")),
    )


if __name__ == "__main__":
    run_server(mcp, port=DEFAULT_PORT)
