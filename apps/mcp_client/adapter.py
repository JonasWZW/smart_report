"""Helpers for loading MCP tools through langchain-mcp-adapters."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

from apps.logger import get_logger
from apps.mcp_client.config import (
    DEFAULT_MCP_CONFIG_PATH,
    list_mcp_server_names,
    load_mcp_config,
    to_langchain_mcp_connections,
)

LOGGER = get_logger("mcp_client.adapter")


def build_mcp_client(
    config_path: str | Path = DEFAULT_MCP_CONFIG_PATH,
    *,
    server_names: list[str] | None = None,
    tool_name_prefix: bool = True,
) -> MultiServerMCPClient:
    """Build a LangChain MultiServerMCPClient from mcp.json."""
    config = load_mcp_config(config_path)
    connections = to_langchain_mcp_connections(config, server_names=server_names)
    LOGGER.info(
        "创建 MultiServerMCPClient: config_path={} servers={} tool_name_prefix={}",
        config_path,
        list(connections),
        tool_name_prefix,
    )
    return MultiServerMCPClient(connections, tool_name_prefix=tool_name_prefix)


def build_domain_mcp_client(
    domain_id: str,
    config_path: str | Path = DEFAULT_MCP_CONFIG_PATH,
    *,
    tool_name_prefix: bool = False,
) -> MultiServerMCPClient:
    """Build a client for a single capability domain."""
    return build_mcp_client(config_path, server_names=[domain_id], tool_name_prefix=tool_name_prefix)


async def load_mcp_tools(
    config_path: str | Path = DEFAULT_MCP_CONFIG_PATH,
    *,
    server_names: list[str] | None = None,
    tool_name_prefix: bool = True,
) -> list[Any]:
    """Load LangChain tools from the configured MCP servers."""
    LOGGER.info("开始加载 MCP tools: servers={} prefixed={}", server_names, tool_name_prefix)
    client = build_mcp_client(config_path, server_names=server_names, tool_name_prefix=tool_name_prefix)
    tools = await client.get_tools()
    LOGGER.info("MCP tools 加载完成: servers={} tool_count={}", server_names, len(tools))
    return tools


async def load_domain_tools(
    domain_id: str,
    config_path: str | Path = DEFAULT_MCP_CONFIG_PATH,
    *,
    tool_name_prefix: bool = False,
) -> list[Any]:
    """Load LangChain tools for one capability domain only.

    This is the primary entrypoint for creating a Domain Agent. By default
    tool names are not prefixed because each Domain Agent only receives tools
    from its own domain.
    """
    LOGGER.info("开始加载能力域 MCP tools: domain={} prefixed={}", domain_id, tool_name_prefix)
    client = build_domain_mcp_client(domain_id, config_path, tool_name_prefix=tool_name_prefix)
    tools = await client.get_tools()
    LOGGER.info("能力域 MCP tools 加载完成: domain={} tool_count={}", domain_id, len(tools))
    return tools


async def load_tools_by_domain(
    config_path: str | Path = DEFAULT_MCP_CONFIG_PATH,
    *,
    domain_ids: list[str] | None = None,
    tool_name_prefix: bool = False,
) -> dict[str, list[Any]]:
    """Load configured MCP tools grouped by capability domain."""
    config = load_mcp_config(config_path)
    selected_domain_ids = domain_ids or list_mcp_server_names(config)
    LOGGER.info("按能力域加载 MCP tools: domains={} prefixed={}", selected_domain_ids, tool_name_prefix)
    return {
        domain_id: await load_domain_tools(domain_id, config_path, tool_name_prefix=tool_name_prefix)
        for domain_id in selected_domain_ids
    }


async def call_mcp_tool(
    tool_name: str,
    arguments: dict[str, Any],
    config_path: str | Path = DEFAULT_MCP_CONFIG_PATH,
    *,
    server_names: list[str] | None = None,
    tool_name_prefix: bool = True,
) -> Any:
    """Load configured MCP tools and invoke one LangChain tool by name."""
    LOGGER.info("调用 MCP tool: tool={} servers={} argument_keys={}", tool_name, server_names, list(arguments))
    tools = await load_mcp_tools(config_path, server_names=server_names, tool_name_prefix=tool_name_prefix)
    tool_by_name = {tool.name: tool for tool in tools}
    try:
        tool = tool_by_name[tool_name]
    except KeyError as exc:
        known = ", ".join(sorted(tool_by_name))
        LOGGER.warning("未知 MCP tool: tool={} known={}", tool_name, known)
        raise ValueError(f"Unknown tool_name={tool_name!r}. Known tools: {known}") from exc
    result = await tool.ainvoke(arguments)
    LOGGER.info("MCP tool 调用完成: tool={}", tool_name)
    return result


async def call_domain_tool(
    domain_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    config_path: str | Path = DEFAULT_MCP_CONFIG_PATH,
    *,
    tool_name_prefix: bool = False,
) -> Any:
    """Invoke one tool from a single capability domain."""
    LOGGER.info("调用能力域 MCP tool: domain={} tool={} argument_keys={}", domain_id, tool_name, list(arguments))
    tools = await load_domain_tools(domain_id, config_path, tool_name_prefix=tool_name_prefix)
    tool_by_name = {tool.name: tool for tool in tools}
    try:
        tool = tool_by_name[tool_name]
    except KeyError as exc:
        known = ", ".join(sorted(tool_by_name))
        LOGGER.warning("未知能力域 MCP tool: domain={} tool={} known={}", domain_id, tool_name, known)
        raise ValueError(f"Unknown tool_name={tool_name!r} in domain={domain_id!r}. Known tools: {known}") from exc
    result = await tool.ainvoke(arguments)
    LOGGER.info("能力域 MCP tool 调用完成: domain={} tool={}", domain_id, tool_name)
    return result
