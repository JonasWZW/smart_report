"""读取业务注册的 MCP 配置，并转换为 LangChain MCP adapter 连接配置。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apps.logger import get_logger

DEFAULT_MCP_CONFIG_PATH = Path(__file__).resolve().parent / "mcp.json"
LOGGER = get_logger("mcp_client.config")


@dataclass(frozen=True)
class MCPServerSpec:
    """mcp.json 中单个能力域 server 的业务注册信息。"""

    server_id: str
    description: str
    config: dict[str, Any]


def load_mcp_config(path: str | Path = DEFAULT_MCP_CONFIG_PATH) -> dict[str, Any]:
    """读取并校验符合 Smart Report 约定的 mcp.json 配置。"""
    config_path = Path(path)
    LOGGER.debug("开始读取 MCP 配置: path={}", config_path)
    with config_path.open("r", encoding="utf-8") as file:
        config = json.load(file)
    if "mcpServers" not in config or not isinstance(config["mcpServers"], dict):
        raise ValueError("MCP config must contain an object field named 'mcpServers'.")
    validate_mcp_server_descriptions(config)
    LOGGER.info("MCP 配置读取完成: path={} server_count={}", config_path, len(config["mcpServers"]))
    return config


def to_langchain_mcp_connections(
    config: dict[str, Any],
    *,
    server_names: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """把 mcpServers 配置转换为 MultiServerMCPClient 连接配置。"""
    selected = set(server_names) if server_names else None
    connections: dict[str, dict[str, Any]] = {}

    for server_name, server_config in config["mcpServers"].items():
        if selected is not None and server_name not in selected:
            continue
        if server_config.get("disabled") is True:
            LOGGER.info("跳过已禁用 MCP server: server={}", server_name)
            continue
        connections[server_name] = normalize_server_config(server_name, server_config)

    LOGGER.debug("MCP 连接配置转换完成: selected={} connection_count={}", server_names, len(connections))
    return connections


def list_mcp_server_names(config: dict[str, Any]) -> list[str]:
    """按配置顺序返回启用的 MCP server ID。"""
    return [spec.server_id for spec in list_mcp_server_specs(config)]


def list_mcp_server_specs(config: dict[str, Any]) -> list[MCPServerSpec]:
    """按配置顺序返回启用的 MCP server 业务注册信息。"""
    specs: list[MCPServerSpec] = []
    for server_id, server_config in config["mcpServers"].items():
        if server_config.get("disabled") is True:
            continue
        specs.append(
            MCPServerSpec(
                server_id=server_id,
                description=server_config["description"],
                config=server_config,
            )
        )
    return specs


def get_mcp_server_descriptions(config: dict[str, Any]) -> dict[str, str]:
    """返回供意图识别使用的能力域描述字典。"""
    return {spec.server_id: spec.description for spec in list_mcp_server_specs(config)}


def validate_mcp_server_descriptions(config: dict[str, Any]) -> None:
    """校验每个启用的 MCP server 都有非空 description。"""
    for server_id, server_config in config["mcpServers"].items():
        if not isinstance(server_config, dict):
            raise ValueError(f"MCP server {server_id!r} config must be an object.")
        if server_config.get("disabled") is True:
            continue
        description = server_config.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"MCP server {server_id!r} must define a non-empty description.")
    LOGGER.debug("MCP server description 校验通过")


def normalize_server_config(server_name: str, server_config: dict[str, Any]) -> dict[str, Any]:
    """把单个 mcpServers 配置规范化为 langchain-mcp-adapters 可识别格式。"""
    transport_type = server_config.get("transport") or server_config.get("type")

    if "command" in server_config:
        return normalize_stdio_config(server_config)

    if transport_type in {"http", "streamable_http"}:
        return normalize_http_config(server_name, server_config)

    if transport_type == "sse":
        return normalize_sse_config(server_name, server_config)

    raise ValueError(
        f"Unsupported MCP server config for {server_name!r}. "
        "Expected command/args, type=http, transport=streamable_http, or transport=sse."
    )


def normalize_stdio_config(server_config: dict[str, Any]) -> dict[str, Any]:
    """规范化 stdio 类型 MCP server 配置。"""
    connection = {
        "transport": "stdio",
        "command": server_config["command"],
        "args": server_config.get("args", []),
    }
    copy_optional_fields(server_config, connection, ["env", "cwd", "encoding", "encoding_error_handler", "session_kwargs"])
    return connection


def normalize_http_config(server_name: str, server_config: dict[str, Any]) -> dict[str, Any]:
    """规范化 HTTP/streamable_http 类型 MCP server 配置。"""
    if "url" not in server_config:
        raise ValueError(f"HTTP MCP server {server_name!r} must define url.")
    LOGGER.debug("规范化 HTTP MCP server: server={} url={}", server_name, server_config["url"])
    connection = {
        "transport": "streamable_http",
        "url": server_config["url"],
    }
    copy_optional_fields(server_config, connection, ["headers", "timeout", "sse_read_timeout", "terminate_on_close", "session_kwargs"])
    return connection


def normalize_sse_config(server_name: str, server_config: dict[str, Any]) -> dict[str, Any]:
    """规范化 SSE 类型 MCP server 配置。"""
    if "url" not in server_config:
        raise ValueError(f"SSE MCP server {server_name!r} must define url.")
    connection = {
        "transport": "sse",
        "url": server_config["url"],
    }
    copy_optional_fields(server_config, connection, ["headers", "timeout", "sse_read_timeout", "session_kwargs"])
    return connection


def copy_optional_fields(source: dict[str, Any], target: dict[str, Any], fields: list[str]) -> None:
    """复制 LangChain adapter 支持的可选连接字段。"""
    for field in fields:
        if field in source:
            target[field] = source[field]
