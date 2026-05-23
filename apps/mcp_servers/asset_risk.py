"""资产风险能力域 mock FastMCP server。"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from apps.mcp_servers.common import ASSETS, clamp_int, columns, data_result, date_points, pick_assets, run_server

DOMAIN_ID = "asset_risk"
DEFAULT_PORT = 9102

mcp = FastMCP(
    name="mock-asset-risk",
    instructions="Mock MCP server for asset inventory, exposure, profile, and risk posture.",
)


@mcp.tool(tags={DOMAIN_ID})
def get_asset_risk_ranking(top_n: int = 10, department: str = "all") -> dict[str, Any]:
    """获取资产风险排行数据。"""
    candidates = pick_assets(department)
    top_n = clamp_int(top_n, default=10, maximum=max(1, len(candidates)))
    rows = sorted(candidates, key=lambda item: item["risk_score"], reverse=True)[:top_n]
    return data_result(
        rows=rows,
        columns=columns(
            ("asset_id", "string"),
            ("asset_name", "string"),
            ("ip", "string"),
            ("department", "string"),
            ("business", "string"),
            ("criticality", "string"),
            ("risk_score", "number"),
            ("exposure", "string"),
        ),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_asset_profile(asset_id: str = "asset-web-001") -> dict[str, Any]:
    """获取单个资产画像数据。"""
    asset = next((item for item in ASSETS if item["asset_id"] == asset_id), ASSETS[0])
    row = {
        **asset,
        "owner": "security-ops",
        "open_ports": "80,443,8443" if asset["exposure"] == "internet" else "22,3306",
        "last_seen": "2026-05-06",
        "edr_status": "online",
        "baseline_status": "warning" if asset["risk_score"] >= 80 else "passed",
    }
    return data_result(
        rows=[row],
        columns=columns(
            ("asset_id", "string"),
            ("asset_name", "string"),
            ("ip", "string"),
            ("department", "string"),
            ("business", "string"),
            ("criticality", "string"),
            ("risk_score", "number"),
            ("exposure", "string"),
            ("owner", "string"),
            ("open_ports", "string"),
            ("last_seen", "date"),
            ("edr_status", "string"),
            ("baseline_status", "string"),
        ),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_external_exposure_summary() -> dict[str, Any]:
    """获取资产暴露面汇总数据。"""
    rows = [
        {"exposure": exposure, "asset_count": sum(1 for item in ASSETS if item["exposure"] == exposure)}
        for exposure in sorted({item["exposure"] for item in ASSETS})
    ]
    return data_result(
        rows=rows,
        columns=columns(("exposure", "string"), ("asset_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_critical_asset_inventory(department: str = "all") -> dict[str, Any]:
    """获取关键资产清单数据。"""
    rows = [asset for asset in pick_assets(department) if asset["criticality"] in {"critical", "high"}]
    return data_result(
        rows=rows,
        columns=columns(
            ("asset_id", "string"),
            ("asset_name", "string"),
            ("ip", "string"),
            ("department", "string"),
            ("business", "string"),
            ("criticality", "string"),
            ("risk_score", "number"),
            ("exposure", "string"),
        ),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_asset_risk_trend(days: int = 30) -> dict[str, Any]:
    """获取资产风险趋势数据。"""
    days = clamp_int(days, default=30)
    rows = [
        {
            "date": point.isoformat(),
            "avg_risk_score": round(64 + (index % 7) * 1.7, 1),
            "high_risk_asset_count": 8 + index % 5,
        }
        for index, point in enumerate(date_points(days))
    ]
    return data_result(
        rows=rows,
        columns=columns(("date", "date"), ("avg_risk_score", "number"), ("high_risk_asset_count", "number")),
    )


@mcp.tool(tags={DOMAIN_ID})
def get_asset_business_distribution() -> dict[str, Any]:
    """获取业务系统维度的资产分布数据。"""
    rows = [{"business": asset["business"], "asset_count": 1, "risk_score": asset["risk_score"]} for asset in ASSETS]
    return data_result(
        rows=rows,
        columns=columns(("business", "string"), ("asset_count", "number"), ("risk_score", "number")),
    )


if __name__ == "__main__":
    run_server(mcp, port=DEFAULT_PORT)
