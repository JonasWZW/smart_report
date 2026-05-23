"""按能力域管理业务注册的 MCP tools。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apps.logger import get_logger
from apps.mcp_client.adapter import call_domain_tool, load_domain_tools, load_tools_by_domain
from apps.mcp_client.config import (
    DEFAULT_MCP_CONFIG_PATH,
    MCPServerSpec,
    get_mcp_server_descriptions,
    list_mcp_server_names,
    list_mcp_server_specs,
    load_mcp_config,
)

LOGGER = get_logger("mcp_client.domain_registry")


class DomainToolRegistry:
    """按业务注册的能力域加载 MCP tools。"""

    def __init__(self, config_path: str | Path = DEFAULT_MCP_CONFIG_PATH) -> None:
        """初始化能力域注册表。"""
        self.config_path = Path(config_path)
        LOGGER.debug("初始化能力域注册表: config_path={}", self.config_path)

    def list_domains(self) -> list[str]:
        """返回当前启用的能力域 ID。"""
        domains = list_mcp_server_names(load_mcp_config(self.config_path))
        LOGGER.debug("读取能力域列表: domains={}", domains)
        return domains

    def list_domain_specs(self) -> list[MCPServerSpec]:
        """返回当前启用的能力域注册信息。"""
        return list_mcp_server_specs(load_mcp_config(self.config_path))

    def domain_descriptions(self) -> dict[str, str]:
        """返回供意图识别使用的能力域描述。"""
        descriptions = get_mcp_server_descriptions(load_mcp_config(self.config_path))
        LOGGER.debug("读取能力域描述: domains={}", list(descriptions))
        return descriptions

    async def load_tools(self, domain_id: str, *, tool_name_prefix: bool = False) -> list[Any]:
        """加载单个能力域的 MCP tools。"""
        return await load_domain_tools(domain_id, self.config_path, tool_name_prefix=tool_name_prefix)

    async def load_all(self, *, domain_ids: list[str] | None = None, tool_name_prefix: bool = False) -> dict[str, list[Any]]:
        """按能力域批量加载 MCP tools。"""
        return await load_tools_by_domain(self.config_path, domain_ids=domain_ids, tool_name_prefix=tool_name_prefix)

    async def call_tool(
        self,
        domain_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        tool_name_prefix: bool = False,
    ) -> Any:
        """调用单个能力域中的指定 MCP tool。"""
        return await call_domain_tool(
            domain_id,
            tool_name,
            arguments,
            self.config_path,
            tool_name_prefix=tool_name_prefix,
        )
