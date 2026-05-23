"""Smart Report 的 MCP 配置和 LangChain adapter 集成入口。"""

from apps.mcp_client.adapter import call_domain_tool, load_domain_tools, load_tools_by_domain
from apps.mcp_client.config import (
    MCPServerSpec,
    get_mcp_server_descriptions,
    list_mcp_server_specs,
    load_mcp_config,
    to_langchain_mcp_connections,
)
from apps.mcp_client.domain_registry import DomainToolRegistry

__all__ = [
    "DomainToolRegistry",
    "MCPServerSpec",
    "call_domain_tool",
    "get_mcp_server_descriptions",
    "list_mcp_server_specs",
    "load_domain_tools",
    "load_mcp_config",
    "load_tools_by_domain",
    "to_langchain_mcp_connections",
]
