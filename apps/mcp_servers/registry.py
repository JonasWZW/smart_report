"""mock 网络安全 FastMCP server 注册表。"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import Any

from fastmcp import FastMCP


@dataclass(frozen=True)
class DomainSpec:
    """单个 mock MCP server 的本地启动信息。"""

    domain_id: str
    module: str
    server_attr: str
    default_port: int


DOMAIN_SPECS: dict[str, DomainSpec] = {
    "attack_analysis": DomainSpec(
        domain_id="attack_analysis",
        module="apps.mcp_servers.attack_analysis",
        server_attr="mcp",
        default_port=9101,
    ),
    "asset_risk": DomainSpec(
        domain_id="asset_risk",
        module="apps.mcp_servers.asset_risk",
        server_attr="mcp",
        default_port=9102,
    ),
    "vulnerability_management": DomainSpec(
        domain_id="vulnerability_management",
        module="apps.mcp_servers.vulnerability_management",
        server_attr="mcp",
        default_port=9103,
    ),
    "alert_response": DomainSpec(
        domain_id="alert_response",
        module="apps.mcp_servers.alert_response",
        server_attr="mcp",
        default_port=9104,
    ),
    "compliance_posture": DomainSpec(
        domain_id="compliance_posture",
        module="apps.mcp_servers.compliance_posture",
        server_attr="mcp",
        default_port=9105,
    ),
}


def get_domain_spec(domain_id: str) -> DomainSpec:
    """根据能力域 ID 获取 server 注册信息。"""
    try:
        return DOMAIN_SPECS[domain_id]
    except KeyError as exc:
        known = ", ".join(sorted(DOMAIN_SPECS))
        raise ValueError(f"Unknown domain_id={domain_id!r}. Known domains: {known}") from exc


def get_domain_server(domain_id: str) -> FastMCP[Any]:
    """根据能力域 ID 加载对应的 FastMCP server 实例。"""
    spec = get_domain_spec(domain_id)
    module = import_module(spec.module)
    return getattr(module, spec.server_attr)
