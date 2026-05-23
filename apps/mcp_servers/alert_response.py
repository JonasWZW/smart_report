"""告警响应能力域 mock FastMCP server。"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from apps.mcp_servers.common import ALERT_RULES, ASSETS, SEVERITIES, clamp_int, columns, data_result, date_points, normalize_filter, run_server

DOMAIN_ID = "alert_response"
DEFAULT_PORT = 9104

mcp = FastMCP(
    name="mock-alert-response",
    instructions="Mock MCP server for alerts, incidents, response metrics, and SLA risk.",
)


@mcp.tool(tags={DOMAIN_ID})
def get_alert_summary(days: int = 7) -> dict[str, Any]:
    """获取告警概览指标数据。"""
    days = clamp_int(days, default=7)
    rows = [
        {"metric": "total_alerts", "value": 1842},
        {"metric": "critical_alerts", "value": 43},
        {"metric": "high_alerts", "value": 218},
        {"metric": "unhandled_alerts", "value": 96},
        {"metric": "closed_alerts", "value": 1619},
    ]
    return data_result(
        rows=rows,
        columns=columns(("metric", "string"), ("value", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_alert_trend(days: int = 7) -> dict[str, Any]:
    """按天获取告警趋势数据。"""
    days = clamp_int(days, default=7)
    rows = [
        {"date": point.isoformat(), "alert_count": 210 + index * 13 % 70, "closed_count": 180 + index * 11 % 60}
        for index, point in enumerate(date_points(days))
    ]
    return data_result(
        rows=rows,
        columns=columns(("date", "date"), ("alert_count", "number"), ("closed_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_alert_status_distribution(days: int = 7) -> dict[str, Any]:
    """获取告警状态分布数据。"""
    days = clamp_int(days, default=7)
    rows = [
        {"status": "new", "alert_count": 68},
        {"status": "investigating", "alert_count": 115},
        {"status": "closed", "alert_count": 1619},
        {"status": "false_positive", "alert_count": 40},
    ]
    return data_result(
        rows=rows,
        columns=columns(("status", "string"), ("alert_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_top_alert_rules(days: int = 7, top_n: int = 5) -> dict[str, Any]:
    """获取触发次数最高的告警规则排行数据。"""
    days = clamp_int(days, default=7)
    top_n = clamp_int(top_n, default=5, maximum=len(ALERT_RULES))
    rows = [
        {"rule_name": rule, "trigger_count": 320 - index * 37, "severity": SEVERITIES[index % len(SEVERITIES)]}
        for index, rule in enumerate(ALERT_RULES[:top_n])
    ]
    return data_result(
        rows=rows,
        columns=columns(("rule_name", "string"), ("trigger_count", "number"), ("severity", "string")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_unhandled_alerts(limit: int = 20, severity: str = "high") -> dict[str, Any]:
    """获取未处理告警明细数据。"""
    limit = clamp_int(limit, default=20, maximum=50)
    severity = normalize_filter(severity, set(SEVERITIES) | {"all"}, default="high")
    rows = []
    for index in range(limit):
        asset = ASSETS[index % len(ASSETS)]
        rows.append(
            {
                "alert_id": f"alt-{index + 1:04d}",
                "severity": severity if severity != "all" else SEVERITIES[index % len(SEVERITIES)],
                "rule_name": ALERT_RULES[index % len(ALERT_RULES)],
                "asset_id": asset["asset_id"],
                "asset_name": asset["asset_name"],
                "status": "new" if index % 3 else "investigating",
                "age_hours": 2 + index * 3,
            }
        )
    return data_result(
        rows=rows,
        columns=columns(
            ("alert_id", "string"),
            ("severity", "string"),
            ("rule_name", "string"),
            ("asset_id", "string"),
            ("asset_name", "string"),
            ("status", "string"),
            ("age_hours", "number"),
        ),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_incident_response_metrics(days: int = 30) -> dict[str, Any]:
    """获取事件响应效率指标数据。"""
    days = clamp_int(days, default=30)
    rows = [
        {"metric": "mttd_minutes", "value": 14},
        {"metric": "mttr_hours", "value": 5.6},
        {"metric": "sla_attainment_rate", "value": 0.93},
        {"metric": "reopened_incident_count", "value": 7},
    ]
    return data_result(
        rows=rows,
        columns=columns(("metric", "string"), ("value", "number")),
    )


if __name__ == "__main__":
    run_server(mcp, port=DEFAULT_PORT)
