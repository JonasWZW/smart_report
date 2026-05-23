"""攻击分析能力域 mock FastMCP server。"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from apps.mcp_servers.common import (
    ALERT_RULES,
    ASSETS,
    ATTACK_TYPES,
    REGIONS,
    SEVERITIES,
    clamp_int,
    columns,
    data_result,
    date_points,
    normalize_filter,
    run_server,
)

DOMAIN_ID = "attack_analysis"
DEFAULT_PORT = 9101

mcp = FastMCP(
    name="mock-attack-analysis",
    instructions="Mock MCP server for attack events, trends, sources, targets, and geo distribution.",
)


@mcp.tool(tags={DOMAIN_ID})
def get_attack_trend(days: int = 7, severity: str = "all") -> dict[str, Any]:
    """按天获取攻击事件趋势数据。"""
    days = clamp_int(days, default=7)
    severity = normalize_filter(severity, set(SEVERITIES) | {"all"})
    rows = []
    for index, point in enumerate(date_points(days)):
        multiplier = 1 if severity == "all" else SEVERITIES.index(severity) + 2
        rows.append(
            {
                "date": point.isoformat(),
                "attack_count": 180 + (index * 17 + multiplier * 23) % 310,
                "blocked_count": 130 + (index * 13 + multiplier * 19) % 260,
            }
        )
    return data_result(
        rows=rows,
        columns=columns(("date", "date"), ("attack_count", "number"), ("blocked_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_top_attack_sources(days: int = 7, top_n: int = 5) -> dict[str, Any]:
    """获取攻击源 IP 排行数据。"""
    days = clamp_int(days, default=7)
    top_n = clamp_int(top_n, default=5, maximum=20)
    rows = [
        {
            "source_ip": f"203.0.{index + 10}.{42 + index}",
            "region": REGIONS[index % len(REGIONS)],
            "attack_count": 640 - index * 43,
            "primary_attack_type": ATTACK_TYPES[index % len(ATTACK_TYPES)],
        }
        for index in range(top_n)
    ]
    return data_result(
        rows=rows,
        columns=columns(
            ("source_ip", "string"),
            ("region", "string"),
            ("attack_count", "number"),
            ("primary_attack_type", "string"),
        ),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_top_attacked_assets(days: int = 7, top_n: int = 5) -> dict[str, Any]:
    """获取受攻击资产排行数据。"""
    days = clamp_int(days, default=7)
    top_n = clamp_int(top_n, default=5, maximum=len(ASSETS))
    ranked = sorted(ASSETS, key=lambda item: item["risk_score"], reverse=True)[:top_n]
    rows = [
        {
            "asset_id": asset["asset_id"],
            "asset_name": asset["asset_name"],
            "ip": asset["ip"],
            "department": asset["department"],
            "attack_count": 360 - index * 31,
            "risk_score": asset["risk_score"],
        }
        for index, asset in enumerate(ranked)
    ]
    return data_result(
        rows=rows,
        columns=columns(
            ("asset_id", "string"),
            ("asset_name", "string"),
            ("ip", "string"),
            ("department", "string"),
            ("attack_count", "number"),
            ("risk_score", "number"),
        ),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_attack_type_distribution(days: int = 7) -> dict[str, Any]:
    """获取攻击类型分布数据。"""
    days = clamp_int(days, default=7)
    rows = [
        {"attack_type": attack_type, "attack_count": 420 - index * 46}
        for index, attack_type in enumerate(ATTACK_TYPES)
    ]
    return data_result(
        rows=rows,
        columns=columns(("attack_type", "string"), ("attack_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_geo_attack_distribution(days: int = 7, top_n: int = 8) -> dict[str, Any]:
    """获取攻击来源地域分布数据。"""
    days = clamp_int(days, default=7)
    top_n = clamp_int(top_n, default=8, maximum=len(REGIONS))
    rows = [
        {"region": region, "attack_count": 520 - index * 39, "blocked_rate": round(0.92 - index * 0.03, 2)}
        for index, region in enumerate(REGIONS[:top_n])
    ]
    return data_result(
        rows=rows,
        columns=columns(("region", "string"), ("attack_count", "number"), ("blocked_rate", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def search_attack_events(days: int = 7, severity: str = "high", limit: int = 20) -> dict[str, Any]:
    """获取攻击事件明细数据。"""
    days = clamp_int(days, default=7)
    limit = clamp_int(limit, default=20, maximum=50)
    severity = normalize_filter(severity, set(SEVERITIES) | {"all"}, default="high")
    points = date_points(days)
    rows = []
    for index in range(limit):
        asset = ASSETS[index % len(ASSETS)]
        rows.append(
            {
                "event_id": f"atk-{days}-{index + 1:04d}",
                "event_time": points[index % len(points)].isoformat(),
                "severity": severity if severity != "all" else SEVERITIES[index % len(SEVERITIES)],
                "asset_id": asset["asset_id"],
                "asset_name": asset["asset_name"],
                "source_ip": f"198.51.{index % 100}.{80 + index}",
                "attack_type": ATTACK_TYPES[index % len(ATTACK_TYPES)],
                "rule_name": ALERT_RULES[index % len(ALERT_RULES)],
                "status": "blocked" if index % 4 else "investigating",
            }
        )
    return data_result(
        rows=rows,
        columns=columns(
            ("event_id", "string"),
            ("event_time", "date"),
            ("severity", "string"),
            ("asset_id", "string"),
            ("asset_name", "string"),
            ("source_ip", "string"),
            ("attack_type", "string"),
            ("rule_name", "string"),
            ("status", "string"),
        ),
    )


if __name__ == "__main__":
    run_server(mcp, port=DEFAULT_PORT)
