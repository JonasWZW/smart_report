"""通过 LangChain MCP adapter 调试业务注册的 MCP tools。"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from apps.logger import get_logger
from apps.mcp_client.adapter import call_domain_tool, call_mcp_tool, load_domain_tools, load_mcp_tools, load_tools_by_domain
from apps.mcp_client.config import DEFAULT_MCP_CONFIG_PATH, list_mcp_server_specs, load_mcp_config, to_langchain_mcp_connections
from apps.mcp_servers.cli import parse_tool_arguments

LOGGER = get_logger("mcp_client.cli")


def print_connections(config_path: str | Path) -> None:
    """打印转换后的 LangChain MCP 连接配置。"""
    LOGGER.info("打印 MCP 连接配置: config_path={}", config_path)
    config = load_mcp_config(config_path)
    connections = to_langchain_mcp_connections(config)
    print(json.dumps(connections, ensure_ascii=False, indent=2))


def print_domains(config_path: str | Path) -> None:
    """打印业务注册的 MCP 能力域及描述。"""
    LOGGER.info("打印 MCP 能力域列表: config_path={}", config_path)
    config = load_mcp_config(config_path)
    rows = [
        {
            "domain_id": spec.server_id,
            "description": spec.description,
            "disabled": spec.config.get("disabled", False),
        }
        for spec in list_mcp_server_specs(config)
    ]
    print(json.dumps(rows, ensure_ascii=False, indent=2))


def serialize_tools(tools) -> list[dict]:
    """把 LangChain tool 对象转换成可打印结构。"""
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "args": getattr(tool, "args", None),
        }
        for tool in tools
    ]


async def print_tools(config_path: str | Path, server_names: list[str] | None) -> None:
    """打印一个或多个 MCP server 暴露的 tools。"""
    LOGGER.info("打印 MCP tools: servers={}", server_names)
    tools = await load_mcp_tools(config_path, server_names=server_names)
    print(json.dumps(serialize_tools(tools), ensure_ascii=False, indent=2))


async def print_domain_tools(config_path: str | Path, domain_id: str, *, prefixed: bool) -> None:
    """打印单个能力域 MCP server 暴露的 tools。"""
    LOGGER.info("打印能力域 MCP tools: domain={} prefixed={}", domain_id, prefixed)
    tools = await load_domain_tools(domain_id, config_path, tool_name_prefix=prefixed)
    print(json.dumps(serialize_tools(tools), ensure_ascii=False, indent=2))


async def print_tools_by_domain(config_path: str | Path, domain_ids: list[str] | None, *, prefixed: bool) -> None:
    """按能力域分组打印 MCP tools。"""
    LOGGER.info("按能力域打印 MCP tools: domains={} prefixed={}", domain_ids, prefixed)
    grouped_tools = await load_tools_by_domain(config_path, domain_ids=domain_ids, tool_name_prefix=prefixed)
    rows = {domain_id: serialize_tools(tools) for domain_id, tools in grouped_tools.items()}
    print(json.dumps(rows, ensure_ascii=False, indent=2))


async def print_tool_result(config_path: str | Path, tool_name: str, arguments: list[str], server_names: list[str] | None) -> None:
    """调用全局 tools 集合中的某个 tool。"""
    LOGGER.info("CLI 调用 MCP tool: tool={} servers={}", tool_name, server_names)
    result = await call_mcp_tool(tool_name, parse_tool_arguments(arguments), config_path, server_names=server_names)
    print(json.dumps(result, ensure_ascii=False, indent=2))


async def print_domain_tool_result(config_path: str | Path, domain_id: str, tool_name: str, arguments: list[str], *, prefixed: bool) -> None:
    """调用指定能力域中的某个 tool。"""
    LOGGER.info("CLI 调用能力域 MCP tool: domain={} tool={} prefixed={}", domain_id, tool_name, prefixed)
    result = await call_domain_tool(domain_id, tool_name, parse_tool_arguments(arguments), config_path, tool_name_prefix=prefixed)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main() -> None:
    """解析 CLI 参数并执行 MCP 调试命令。"""
    parser = argparse.ArgumentParser(description="Load MCP tools through langchain-mcp-adapters.")
    parser.add_argument("--config", default=str(DEFAULT_MCP_CONFIG_PATH))
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("show-connections")
    subparsers.add_parser("list-domains")

    tools_parser = subparsers.add_parser("list-tools")
    tools_parser.add_argument("--server", action="append", dest="servers")

    domain_tools_parser = subparsers.add_parser("list-domain-tools")
    domain_tools_parser.add_argument("domain_id")
    domain_tools_parser.add_argument("--prefixed", action="store_true")

    by_domain_parser = subparsers.add_parser("list-tools-by-domain")
    by_domain_parser.add_argument("--domain", action="append", dest="domains")
    by_domain_parser.add_argument("--prefixed", action="store_true")

    call_parser = subparsers.add_parser("call-tool")
    call_parser.add_argument("tool_name")
    call_parser.add_argument("arguments", nargs="*")
    call_parser.add_argument("--server", action="append", dest="servers")

    domain_call_parser = subparsers.add_parser("call-domain-tool")
    domain_call_parser.add_argument("domain_id")
    domain_call_parser.add_argument("tool_name")
    domain_call_parser.add_argument("arguments", nargs="*")
    domain_call_parser.add_argument("--prefixed", action="store_true")

    args = parser.parse_args()
    if args.command == "show-connections":
        print_connections(args.config)
    elif args.command == "list-domains":
        print_domains(args.config)
    elif args.command == "list-tools":
        asyncio.run(print_tools(args.config, args.servers))
    elif args.command == "list-domain-tools":
        asyncio.run(print_domain_tools(args.config, args.domain_id, prefixed=args.prefixed))
    elif args.command == "list-tools-by-domain":
        asyncio.run(print_tools_by_domain(args.config, args.domains, prefixed=args.prefixed))
    elif args.command == "call-tool":
        asyncio.run(print_tool_result(args.config, args.tool_name, args.arguments, args.servers))
    elif args.command == "call-domain-tool":
        asyncio.run(print_domain_tool_result(args.config, args.domain_id, args.tool_name, args.arguments, prefixed=args.prefixed))


if __name__ == "__main__":
    main()
