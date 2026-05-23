# Mock MCP Servers

`apps/mcp_servers` 提供 5 个独立的 mock FastMCP server，用于 MVP 阶段验证网络安全数据获取能力。

这些 server 的职责很单一：按能力域提供结构化 mock 数据。它们不负责图表推荐、图表渲染、报告编排或分析决策。

## 统一约定

每个能力域是一个独立 MCP server，运行在不同端口，客户端可按域绑定 tools。

返回值统一为 DataFrame 本体，只表达数据本身：

```text
columns
rows
row_count
empty
```

`columns` 只出现一次，`rows` 是按 `columns` 顺序排列的二维数组。这样比 `list[dict]` 更省 token，也更接近 SQL / DataFrame 查询结果。

`summary`、`domain`、`tool`、`arguments`、`status`、`extracted_values`、`metadata` 等执行上下文不由 MCP server 返回，而是由 graph execute 层在调用后补充。

示例：

```json
{
  "columns": [
    {"name": "asset_id", "type": "string"},
    {"name": "asset_name", "type": "string"},
    {"name": "attack_count", "type": "number"}
  ],
  "rows": [
    ["asset-web-001", "portal-web-01", 360],
    ["asset-api-002", "open-api-gateway", 329]
  ],
  "row_count": 2,
  "empty": false
}
```

## 能力域概览

| 能力域 | 模块 | 端口 | 职责 |
|---|---|---:|---|
| `attack_analysis` | `apps.mcp_servers.attack_analysis` | `9101` | 攻击事件、攻击趋势、攻击源、受攻击资产、攻击类型和地域分布 |
| `asset_risk` | `apps.mcp_servers.asset_risk` | `9102` | 资产画像、资产风险、外部暴露、关键资产和业务资产分布 |
| `vulnerability_management` | `apps.mcp_servers.vulnerability_management` | `9103` | 漏洞概览、漏洞等级、漏洞风险资产、修复状态、可利用漏洞和漏洞趋势 |
| `alert_response` | `apps.mcp_servers.alert_response` | `9104` | 告警概览、告警趋势、告警状态、告警规则、未处理告警和事件响应指标 |
| `compliance_posture` | `apps.mcp_servers.compliance_posture` | `9105` | 安全评分、基线检查、策略违规、部门风险、合规差距和安全 KPI |

## attack_analysis

攻击分析能力域，提供攻击相关数据。

| Tool | 能力 |
|---|---|
| `get_attack_trend` | 获取攻击事件趋势数据，支持 `days`、`severity` |
| `get_top_attack_sources` | 获取攻击源 IP 排行，支持 `days`、`top_n` |
| `get_top_attacked_assets` | 获取受攻击资产排行，支持 `days`、`top_n` |
| `get_attack_type_distribution` | 获取攻击类型分布，支持 `days` |
| `get_geo_attack_distribution` | 获取攻击来源地域分布，支持 `days`、`top_n` |
| `search_attack_events` | 获取攻击事件明细，支持 `days`、`severity`、`limit` |

## asset_risk

资产风险能力域，提供资产和风险相关数据。

| Tool | 能力 |
|---|---|
| `get_asset_risk_ranking` | 获取资产风险排行，支持 `top_n`、`department` |
| `get_asset_profile` | 获取单个资产画像，支持 `asset_id` |
| `get_external_exposure_summary` | 获取资产暴露面汇总 |
| `get_critical_asset_inventory` | 获取关键资产清单，支持 `department` |
| `get_asset_risk_trend` | 获取资产风险趋势，支持 `days` |
| `get_asset_business_distribution` | 获取业务系统维度的资产分布 |

## vulnerability_management

漏洞管理能力域，提供漏洞和修复相关数据。

| Tool | 能力 |
|---|---|
| `get_vulnerability_summary` | 获取漏洞概览指标 |
| `get_vulnerability_severity_distribution` | 获取漏洞等级分布 |
| `get_top_vulnerable_assets` | 获取漏洞风险资产排行，支持 `top_n` |
| `get_patch_status_summary` | 获取漏洞修复状态汇总 |
| `list_exploitable_vulnerabilities` | 获取可利用漏洞明细，支持 `limit` |
| `get_vulnerability_trend` | 获取新增和修复漏洞趋势，支持 `days` |

## alert_response

告警响应能力域，提供告警和响应效率相关数据。

| Tool | 能力 |
|---|---|
| `get_alert_summary` | 获取告警概览指标，支持 `days` |
| `get_alert_trend` | 获取告警趋势，支持 `days` |
| `get_alert_status_distribution` | 获取告警状态分布，支持 `days` |
| `get_top_alert_rules` | 获取告警规则触发排行，支持 `days`、`top_n` |
| `get_unhandled_alerts` | 获取未处理告警明细，支持 `limit`、`severity` |
| `get_incident_response_metrics` | 获取事件响应效率指标，支持 `days` |

## compliance_posture

合规态势能力域，提供安全评分、基线和 KPI 数据。

| Tool | 能力 |
|---|---|
| `get_security_score` | 获取整体安全评分和分项评分 |
| `get_baseline_check_summary` | 获取基线检查结果汇总 |
| `get_policy_violation_trend` | 获取策略违规趋势，支持 `days` |
| `get_department_risk_ranking` | 获取部门风险排行，支持 `top_n` |
| `get_compliance_gap_details` | 获取合规差距明细，支持 `limit` |
| `get_security_kpi_summary` | 获取安全运营 KPI 汇总，支持 `days` |

## 运行方式

启动全部 mock MCP server：

```bash
python -m apps.mcp_servers.run_all
```

启动单个能力域：

```bash
python -m apps.mcp_servers.cli run-server attack_analysis
```

查看能力域和 tools：

```bash
python -m apps.mcp_servers.cli list-domains
python -m apps.mcp_servers.cli list-tools attack_analysis
```

调用单个 tool：

```bash
python -m apps.mcp_servers.cli call-tool attack_analysis get_top_attacked_assets days=7 top_n=5
```
