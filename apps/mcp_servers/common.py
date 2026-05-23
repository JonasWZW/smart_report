"""网络安全 mock MCP server 共享数据和统一返回结构。"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from apps.logger import get_logger

LOGGER = get_logger("mcp_servers")
MOCK_TODAY = date(2026, 5, 6)

ASSETS: list[dict[str, Any]] = [
    {
        "asset_id": "asset-web-001",
        "asset_name": "portal-web-01",
        "ip": "10.20.1.11",
        "department": "online_banking",
        "business": "customer_portal",
        "criticality": "critical",
        "risk_score": 91,
        "exposure": "internet",
    },
    {
        "asset_id": "asset-api-002",
        "asset_name": "open-api-gateway",
        "ip": "10.20.2.18",
        "department": "platform",
        "business": "api_gateway",
        "criticality": "critical",
        "risk_score": 88,
        "exposure": "internet",
    },
    {
        "asset_id": "asset-db-003",
        "asset_name": "core-db-primary",
        "ip": "10.20.3.21",
        "department": "data_center",
        "business": "core_database",
        "criticality": "critical",
        "risk_score": 84,
        "exposure": "internal",
    },
    {
        "asset_id": "asset-vpn-004",
        "asset_name": "remote-access-vpn",
        "ip": "10.20.4.9",
        "department": "infrastructure",
        "business": "remote_access",
        "criticality": "high",
        "risk_score": 79,
        "exposure": "internet",
    },
    {
        "asset_id": "asset-mail-005",
        "asset_name": "mail-security-gateway",
        "ip": "10.20.5.17",
        "department": "office_it",
        "business": "mail_security",
        "criticality": "high",
        "risk_score": 73,
        "exposure": "dmz",
    },
    {
        "asset_id": "asset-edr-006",
        "asset_name": "edr-manager",
        "ip": "10.20.6.5",
        "department": "security_ops",
        "business": "endpoint_security",
        "criticality": "high",
        "risk_score": 68,
        "exposure": "internal",
    },
    {
        "asset_id": "asset-oa-007",
        "asset_name": "oa-app-01",
        "ip": "10.20.7.34",
        "department": "office_it",
        "business": "office_automation",
        "criticality": "medium",
        "risk_score": 62,
        "exposure": "internal",
    },
    {
        "asset_id": "asset-waf-008",
        "asset_name": "edge-waf-cluster",
        "ip": "10.20.8.3",
        "department": "security_ops",
        "business": "edge_protection",
        "criticality": "high",
        "risk_score": 58,
        "exposure": "internet",
    },
]

ATTACK_TYPES = ["sql_injection", "credential_stuffing", "xss", "rce_probe", "bot_scan", "bruteforce"]
SEVERITIES = ["critical", "high", "medium", "low"]
REGIONS = ["Beijing", "Shanghai", "Guangzhou", "Singapore", "Frankfurt", "Virginia", "Tokyo", "Seoul"]
ALERT_RULES = [
    "Multiple failed logins",
    "Webshell behavior",
    "Abnormal outbound traffic",
    "Suspicious PowerShell",
    "Privilege escalation",
    "Malware beacon",
]
VULN_CVES = [
    ("CVE-2026-1001", "Remote command execution in web middleware", "critical"),
    ("CVE-2026-1042", "Authentication bypass in VPN gateway", "critical"),
    ("CVE-2026-1314", "SQL injection in legacy report module", "high"),
    ("CVE-2026-1468", "Privilege escalation in endpoint agent", "high"),
    ("CVE-2026-1777", "Sensitive information disclosure", "medium"),
    ("CVE-2026-1888", "Outdated TLS configuration", "medium"),
]


def clamp_int(value: int | None, *, default: int, minimum: int = 1, maximum: int = 90) -> int:
    """把整数参数限制在指定范围内。"""
    if value is None:
        return default
    return max(minimum, min(int(value), maximum))


def normalize_filter(value: str | None, allowed: set[str], default: str = "all") -> str:
    """规范化字符串过滤条件，不合法时使用默认值。"""
    if not value:
        return default
    normalized = value.strip().lower()
    return normalized if normalized in allowed else default


def date_points(days: int) -> list[date]:
    """生成 mock 查询窗口内的日期列表。"""
    count = clamp_int(days, default=7, minimum=1, maximum=90)
    start = MOCK_TODAY - timedelta(days=count - 1)
    return [start + timedelta(days=offset) for offset in range(count)]


def mock_time_range(days: int) -> dict[str, str]:
    """生成 mock 查询窗口的开始和结束日期。"""
    points = date_points(days)
    return {
        "start_date": points[0].isoformat(),
        "end_date": points[-1].isoformat(),
    }


def pick_assets(department: str = "all") -> list[dict[str, Any]]:
    """按部门过滤 mock 资产。"""
    if department == "all":
        return list(ASSETS)
    return [asset for asset in ASSETS if asset["department"] == department]


def columns(*items: tuple[str, str]) -> list[dict[str, str]]:
    """生成统一的列描述结构。"""
    return [{"name": name, "type": field_type} for name, field_type in items]


def to_dataframe_rows(rows: list[dict[str, Any]], result_columns: list[dict[str, str]]) -> list[list[Any]]:
    """按 columns 顺序把 list[dict] 转换为 DataFrame 二维数组。"""
    column_names = [column["name"] for column in result_columns]
    return [[row.get(column_name) for column_name in column_names] for row in rows]


def data_result(
    *,
    rows: list[dict[str, Any]],
    columns: list[dict[str, str]],
) -> dict[str, Any]:
    """生成 MCP tool 返回的 DataFrame 本体，只包含 SQL 查询级别的结构化数据。"""
    dataframe_rows = to_dataframe_rows(rows, columns)
    LOGGER.debug("生成 MCP 数据结果: row_count={}", len(rows))
    return {
        "columns": columns,
        "rows": dataframe_rows,
        "row_count": len(rows),
        "empty": len(rows) == 0,
    }


def run_server(mcp, *, port: int) -> None:
    """按指定端口启动 FastMCP HTTP server。"""
    LOGGER.info("启动 mock MCP server: name={} host=127.0.0.1 port={}", getattr(mcp, "name", "unknown"), port)
    mcp.run(transport="http", host="127.0.0.1", port=port)
