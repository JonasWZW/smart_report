"""以子进程方式启动全部 mock MCP server。"""

from __future__ import annotations

import subprocess
import sys
import time

from apps.logger import get_logger
from apps.mcp_servers.registry import DOMAIN_SPECS

LOGGER = get_logger("mcp_servers.run_all")


def main() -> None:
    """启动全部能力域 server，并在退出时清理子进程。"""
    processes: list[subprocess.Popen] = []
    try:
        for domain_id, spec in DOMAIN_SPECS.items():
            LOGGER.info("启动 mock MCP server 子进程: domain={} port={}", domain_id, spec.default_port)
            process = subprocess.Popen(
                [sys.executable, "-m", spec.module],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            processes.append(process)
            print(f"started {domain_id} on http://127.0.0.1:{spec.default_port}/mcp pid={process.pid}")

        LOGGER.info("全部 mock MCP server 已启动: count={}", len(processes))
        print("all mock MCP servers started. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        LOGGER.info("收到退出信号，准备停止 mock MCP server")
        print("stopping mock MCP servers...")
    finally:
        for process in processes:
            if process.poll() is None:
                LOGGER.info("停止 mock MCP server 子进程: pid={}", process.pid)
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                LOGGER.warning("mock MCP server 子进程未及时退出，强制 kill: pid={}", process.pid)
                process.kill()


if __name__ == "__main__":
    main()
