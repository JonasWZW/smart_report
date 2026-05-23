"""本地调试单个 mock MCP 能力域 server 的 CLI。"""

from __future__ import annotations

import argparse
import asyncio
import ast
import json
import re
from typing import Any

from fastmcp import Client

from apps.logger import get_logger
from apps.mcp_servers.registry import DOMAIN_SPECS, get_domain_server, get_domain_spec

LOGGER = get_logger("mcp_servers.cli")


async def list_tools(domain_id: str) -> None:
    """打印指定能力域暴露的 tool 列表。"""
    LOGGER.info("列出 mock MCP tools: domain={}", domain_id)
    async with Client(get_domain_server(domain_id)) as client:
        tools = await client.list_tools()
    print(json.dumps([tool.model_dump(mode="json") for tool in tools], ensure_ascii=False, indent=2))


async def call_tool(domain_id: str, name: str, arguments: dict[str, Any]) -> None:
    """调用指定能力域的单个 tool 并打印返回值。"""
    LOGGER.info("调用 mock MCP tool: domain={} tool={} argument_keys={}", domain_id, name, list(arguments))
    async with Client(get_domain_server(domain_id)) as client:
        result = await client.call_tool(name, arguments)
    print(json.dumps(result.data, ensure_ascii=False, indent=2))


def parse_tool_arguments(parts: list[str]) -> dict[str, Any]:
    """解析 CLI 传入的 JSON、宽松 JSON 或 key=value 参数。"""
    if not parts:
        return {}

    raw = " ".join(parts).strip()
    if not raw:
        return {}

    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(raw)
        except (SyntaxError, ValueError, json.JSONDecodeError):
            continue
        if isinstance(parsed, dict):
            return parsed
        raise SystemExit("Tool arguments must be an object/dict.")

    relaxed = re.sub(r'([{,]\s*)([A-Za-z_][\w.-]*)(\s*:)', r'\1"\2"\3', raw)
    try:
        parsed = json.loads(relaxed)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        return parsed

    if all("=" in part for part in parts):
        return {key: parse_scalar(value) for key, value in (part.split("=", 1) for part in parts)}

    raise SystemExit(
        "Failed to parse tool arguments. Examples: "
        '\'{"days": 7, "top_n": 5}\' or days=7 top_n=5'
    )


def parse_scalar(value: str) -> Any:
    """把 key=value 中的字符串值解析成基础类型。"""
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        pass

    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered in {"null", "none"}:
        return None

    try:
        return int(value)
    except ValueError:
        pass

    try:
        return float(value)
    except ValueError:
        return value


def print_domains() -> None:
    """打印当前注册的 mock 能力域列表。"""
    LOGGER.info("列出本地 mock MCP server 注册信息")
    rows = [
        {
            "domain_id": spec.domain_id,
            "module": spec.module,
            "default_port": spec.default_port,
        }
        for spec in DOMAIN_SPECS.values()
    ]
    print(json.dumps(rows, ensure_ascii=False, indent=2))


def main() -> None:
    """解析命令行参数并执行对应的调试命令。"""
    parser = argparse.ArgumentParser(description="Inspect independent smart-report mock MCP domain servers.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list-domains")

    list_parser = subparsers.add_parser("list-tools")
    list_parser.add_argument("domain_id", choices=sorted(DOMAIN_SPECS))

    call_parser = subparsers.add_parser("call-tool")
    call_parser.add_argument("domain_id", choices=sorted(DOMAIN_SPECS))
    call_parser.add_argument("name")
    call_parser.add_argument("arguments", nargs="*")

    run_parser = subparsers.add_parser("run-server")
    run_parser.add_argument("domain_id", choices=sorted(DOMAIN_SPECS))

    args = parser.parse_args()
    if args.command == "list-domains":
        print_domains()
    elif args.command == "list-tools":
        asyncio.run(list_tools(args.domain_id))
    elif args.command == "call-tool":
        asyncio.run(call_tool(args.domain_id, args.name, parse_tool_arguments(args.arguments)))
    elif args.command == "run-server":
        spec = get_domain_spec(args.domain_id)
        LOGGER.info("通过 CLI 启动 mock MCP server: domain={} port={}", args.domain_id, spec.default_port)
        get_domain_server(args.domain_id).run(transport="http", host="127.0.0.1", port=spec.default_port)


if __name__ == "__main__":
    main()
