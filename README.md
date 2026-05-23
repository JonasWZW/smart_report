# smart_report

Smart Report MVP.

当前实现重点是网络安全报告生成前置能力：

- 5 个独立的 mock FastMCP 能力域 server。
- 每个能力域提供 6 个数据获取 tool。
- MCP 配置放在 [apps/mcp_client/mcp.json](./apps/mcp_client/mcp.json)。
- LangChain 集成按能力域加载 tools，避免把全部 tools 绑定到同一个 Agent。

example:
![](example.png)

## Render Backend 位置

图表渲染相关 FastAPI 后端主实现已迁移到 `apps/report_backend`。

- 新主路径：`apps/report_backend/*`
- 兼容层：`backend/app/*`（仅转发到 `apps/report_backend`，用于兼容旧导入路径）

## Config

运行时配置从项目根目录 `.env` 读取。可参考 [.env.example](./.env.example)：

```env
SMART_REPORT_MODEL=openai:gpt-4.1-mini
SMART_REPORT_BASE_URL=https://api.openai.com/v1
SMART_REPORT_API_KEY=
```

可选覆盖：

```env
SMART_REPORT_INTENT_MODEL=
SMART_REPORT_DOMAIN_AGENT_MODEL=
```

Graph 的意图识别和能力域 Agent 都依赖模型配置；本地单元测试通过注入节点避免真实调用模型。

日志配置：

```env
SMART_REPORT_LOG_LEVEL=INFO
SMART_REPORT_LOG_DIR=logs
SMART_REPORT_LOG_ROTATION=20 MB
SMART_REPORT_LOG_RETENTION=14 days
SMART_REPORT_LOG_JSON=false
SMART_REPORT_LOG_ENQUEUE=true
SMART_REPORT_LOG_DIAGNOSE=false
```

日志基于 `loguru`，默认同时输出到控制台和 `logs/smart_report.log`。生产环境如果需要结构化日志，可将 `SMART_REPORT_LOG_JSON=true`。

## Mock MCP Servers

| 能力域 | 模块 | 默认端口 | 关注点 |
|------|------|------|------|
| `attack_analysis` | `apps.mcp_servers.attack_analysis` | `9101` | 攻击事件、攻击趋势、攻击源、受攻击资产 |
| `asset_risk` | `apps.mcp_servers.asset_risk` | `9102` | 资产画像、资产风险、外部暴露、关键资产 |
| `vulnerability_management` | `apps.mcp_servers.vulnerability_management` | `9103` | 漏洞统计、漏洞等级、修复状态、可利用漏洞 |
| `alert_response` | `apps.mcp_servers.alert_response` | `9104` | 告警统计、未处理告警、规则排行、响应指标 |
| `compliance_posture` | `apps.mcp_servers.compliance_posture` | `9105` | 安全评分、基线检查、策略违规、安全 KPI |

## Setup

```bash
# 安装依赖（使用 uv）
uv sync --frozen
```

## Run

启动单个能力域 server：

```bash
python -m apps.mcp_servers.attack_analysis
python -m apps.mcp_servers.asset_risk
python -m apps.mcp_servers.vulnerability_management
python -m apps.mcp_servers.alert_response
python -m apps.mcp_servers.compliance_posture
```

使用 CLI 启动单个能力域 server：

```bash
python -m apps.mcp_servers.cli run-server attack_analysis
```

启动全部 mock MCP server：

```bash
python -m apps.mcp_servers.run_all
```

## Inspect

查看能力域：

```bash
python -m apps.mcp_servers.cli list-domains
```

查看某个能力域的 tools：

```bash
python -m apps.mcp_servers.cli list-tools attack_analysis
```

调用某个 tool：

```bash
python -m apps.mcp_servers.cli call-tool attack_analysis get_top_attacked_assets "{\"days\": 7, \"top_n\": 5}"
```

## LangChain MCP Adapter

[apps/mcp_client/mcp.json](./apps/mcp_client/mcp.json) 使用 Claude Code 风格的 `mcpServers` 配置：

```json
{
  "mcpServers": {
    "attack_analysis": {
      "type": "http",
      "url": "http://127.0.0.1:9101/mcp",
      "description": "攻击事件、攻击趋势、攻击源、受攻击资产、攻击类型和地域分布数据获取能力。"
    }
  }
}
```

`description` 是 Smart Report 在 Claude Code 风格 MCP 配置上的扩展字段。业务方注册 MCP server 时必须提供该字段，意图识别会直接使用这些描述判断需要调用哪些能力域。

将 `mcp.json` 转换为 LangChain MCP Adapter 连接配置：

```bash
python -m apps.mcp_client.cli show-connections
```

查看已配置的能力域：

```bash
python -m apps.mcp_client.cli list-domains
```

通过 `langchain-mcp-adapters` 加载单个能力域的 tools：

```bash
python -m apps.mcp_client.cli list-domain-tools attack_analysis
```

通过 `langchain-mcp-adapters` 调用单个领域内的 tool：

```bash
python -m apps.mcp_client.cli call-domain-tool attack_analysis get_top_attacked_assets days=7 top_n=5
```

后续 Domain Agent 应按域加载工具：

```python
from apps.mcp_client import DomainToolRegistry

registry = DomainToolRegistry()
attack_tools = await registry.load_tools("attack_analysis")
asset_tools = await registry.load_tools("asset_risk")
```

推荐编排方式：

```text
attack_analysis tools -> AttackDomainAgent -> domain.attack_analysis node
asset_risk tools -> AssetRiskAgent -> domain.asset_risk node
```

`list-tools` 仍保留为调试命令，但正式 Agent 编排应使用 `list-domain-tools` / `DomainToolRegistry`，不要把 30 个工具绑定给同一个 Agent。

## Graph Orchestration

`apps/graph` 实现了 MVP 领域编排图：

```text
用户需求
  -> 识别意图并更新 state
  -> Send 到一个或多个领域节点
  -> 每个领域节点加载本域 tools 并创建 Domain Agent
  -> 领域节点获取数据并写回 state
  -> 如需分析，只分析被标记的数据
```

运行示例：

```bash
python -m apps.mcp_servers.run_all
python -m apps.graph.cli "获取最近7天被攻击top5设备，并分析这些设备的资产风险和漏洞情况"
```

## Plan Graph Orchestration

`apps/plan_graph` 实现了支持依赖关系的 `plan -> executor -> validator -> re_plan` 编排流程。

运行前需要先启动 mock MCP servers，并在 `.env` 配置模型：

```bash
python -m apps.mcp_servers.run_all
python -m apps.plan_graph.main "获取最近7天被攻击top5设备，并分析这些设备的资产风险和漏洞情况"
```

默认只输出精简结果，避免 `plan_result` 中的工具数据撑爆控制台。如需查看完整 state：

```bash
python -m apps.plan_graph.main "获取最近7天被攻击top5设备" --full-state
```

## Test

```bash
python -m pytest tests
```
