"""Generate a grouped HTML report for rendered step sections."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from apps.logger import get_logger

LOGGER = get_logger("render_graph.export_html_report")

ECHARTS_CDN = "https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"
MARKED_CDN = "https://cdn.jsdelivr.net/npm/marked/marked.min.js"
DOMPURIFY_CDN = "https://cdn.jsdelivr.net/npm/dompurify@3.1.6/dist/purify.min.js"


def export_html_report(
    payload: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Export an HTML response page grouped by plan step."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    final_answer = str(payload.get("final_answer") or "暂无最终分析。")
    report_sections = payload.get("reportSections", [])

    if not isinstance(report_sections, list) or not report_sections:
        report_sections = []

    sections_html, scripts = _sections_html(report_sections)
    html = _report_template(
        title=f"查询结果总览:{payload.get('user_input')}",
        final_answer=final_answer,
        sections_html=sections_html,
        scripts=scripts,
    )
    output_path.write_text(html, encoding="utf-8")
    LOGGER.info("HTML 报告已导出: path={}", output_path)
    return output_path


def _report_template(
    *,
    title: str,
    final_answer: str,
    sections_html: str,
    scripts: str,
) -> str:
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>{_text(title)}</title>
  <script src="{ECHARTS_CDN}"></script>
  <script src="{MARKED_CDN}"></script>
  <script src="{DOMPURIFY_CDN}"></script>
  <style>
    :root {{
      --bg: #f4efe6;
      --panel: rgba(255,255,255,0.92);
      --panel-strong: #ffffff;
      --ink: #1b1a17;
      --muted: #6a665c;
      --line: rgba(48, 43, 34, 0.12);
      --warm: #b54708;
      --cool: #175cd3;
      --shadow: 0 18px 42px rgba(31, 24, 13, 0.12);
      --radius-lg: 28px;
      --radius-md: 18px;
      --radius-sm: 12px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(181, 71, 8, 0.10), transparent 28%),
        radial-gradient(circle at top right, rgba(23, 92, 211, 0.12), transparent 24%),
        linear-gradient(180deg, #f7f1e7 0%, #f1eadf 100%);
      font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    }}
    .wrap {{
      max-width: 1320px;
      margin: 0 auto;
      padding: 36px 24px 60px;
    }}
    .hero {{
      background: linear-gradient(135deg, rgba(255,255,255,0.94), rgba(255,248,238,0.92));
      border: 1px solid rgba(48, 43, 34, 0.08);
      border-radius: 34px;
      box-shadow: var(--shadow);
      padding: 28px 30px;
      margin-bottom: 28px;
      position: relative;
      overflow: hidden;
    }}
    .hero::after {{
      content: "";
      position: absolute;
      inset: auto -80px -80px auto;
      width: 220px;
      height: 220px;
      border-radius: 999px;
      background: rgba(181, 71, 8, 0.08);
    }}
    .eyebrow {{
      margin: 0 0 10px;
      color: var(--warm);
      font-size: 12px;
      letter-spacing: 0.18em;
      text-transform: uppercase;
      font-weight: 700;
    }}
    h1 {{
      margin: 0;
      font-size: clamp(28px, 4vw, 46px);
      font-family: Georgia, "Times New Roman", serif;
      line-height: 1.05;
    }}
    .hero-note {{
      margin: 12px 0 0;
      color: var(--muted);
      font-size: 15px;
      line-height: 1.7;
      max-width: 960px;
      white-space: pre-wrap;
    }}
    .section-list {{
      display: grid;
      gap: 22px;
    }}
    .step-card {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: var(--radius-lg);
      box-shadow: var(--shadow);
      padding: 24px;
      backdrop-filter: blur(10px);
    }}
    .step-head {{
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 18px;
      margin-bottom: 18px;
      flex-wrap: wrap;
    }}
    .step-kicker {{
      margin: 0 0 6px;
      color: var(--cool);
      font-size: 12px;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      font-weight: 700;
    }}
    .step-title {{
      margin: 0;
      font-size: 24px;
      font-family: Georgia, "Times New Roman", serif;
      line-height: 1.2;
    }}
    .step-meta {{
      margin: 8px 0 0;
      color: var(--muted);
      font-size: 14px;
      line-height: 1.6;
    }}
    .step-badge {{
      border: 1px solid rgba(23, 92, 211, 0.18);
      background: rgba(23, 92, 211, 0.08);
      color: var(--cool);
      border-radius: 999px;
      padding: 8px 12px;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }}
    .block-list {{
      display: grid;
      gap: 18px;
    }}
    .block {{
      border: 1px solid rgba(48, 43, 34, 0.08);
      border-radius: var(--radius-md);
      background: var(--panel-strong);
      padding: 18px;
    }}
    .block-header {{
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 14px;
    }}
    .block-title {{
      margin: 0;
      font-size: 18px;
      line-height: 1.3;
    }}
    .block-subtitle {{
      margin: 5px 0 0;
      color: var(--muted);
      font-size: 13px;
    }}
    .block-kind {{
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.1em;
      font-weight: 700;
    }}
    .chart-shell {{
      width: 100%;
      min-height: 420px;
      border-radius: 16px;
      border: 1px solid rgba(48, 43, 34, 0.08);
      background: linear-gradient(180deg, rgba(250,247,241,0.9), rgba(255,255,255,0.96));
      overflow: hidden;
    }}
    .caption {{
      margin-top: 14px;
      color: #37332d;
      line-height: 1.75;
    }}
    .annotation-list {{
      margin: 12px 0 0;
      padding-left: 18px;
      color: var(--muted);
      line-height: 1.6;
    }}
    .text-panel {{
      border-radius: 16px;
      padding: 16px 18px;
      background: linear-gradient(180deg, rgba(245, 240, 231, 0.9), rgba(255,255,255,1));
      border: 1px solid rgba(48, 43, 34, 0.08);
      color: #37332d;
      line-height: 1.75;
    }}
    .md-content p {{
      margin: 0 0 0.8em;
    }}
    .md-content p:last-child {{
      margin-bottom: 0;
    }}
    .md-content ul,
    .md-content ol {{
      margin: 0.4em 0 0.8em 1.2em;
      padding: 0;
    }}
    .md-content li {{
      margin: 0.2em 0;
    }}
    .md-content code {{
      background: rgba(27, 26, 23, 0.08);
      border-radius: 6px;
      padding: 0.12em 0.36em;
      font-family: Consolas, "Courier New", monospace;
      font-size: 0.92em;
    }}
    .md-content pre {{
      margin: 0.6em 0;
      padding: 12px;
      border-radius: 10px;
      background: rgba(27, 26, 23, 0.08);
      overflow-x: auto;
    }}
    .md-content pre code {{
      background: transparent;
      padding: 0;
      border-radius: 0;
    }}
    .md-content blockquote {{
      margin: 0.6em 0;
      padding: 0.2em 0 0.2em 0.8em;
      border-left: 3px solid rgba(23, 92, 211, 0.45);
      color: #4f4b44;
    }}
    .md-content a {{
      color: var(--cool);
      text-decoration: none;
    }}
    .md-content a:hover {{
      text-decoration: underline;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
      margin-bottom: 14px;
    }}
    .kpi {{
      border-radius: 16px;
      padding: 16px;
      background: linear-gradient(135deg, rgba(255,246,233,1), rgba(255,255,255,1));
      border: 1px solid rgba(181, 71, 8, 0.15);
    }}
    .kpi-label {{
      display: block;
      color: var(--muted);
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      margin-bottom: 8px;
    }}
    .kpi-value {{
      font-size: 28px;
      font-weight: 700;
      line-height: 1.1;
      color: var(--ink);
    }}
    .table-wrap {{
      overflow-x: auto;
      border-radius: 16px;
      border: 1px solid rgba(48, 43, 34, 0.08);
      background: #fff;
    }}
    table.data-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 14px;
    }}
    .data-table th,
    .data-table td {{
      padding: 12px 14px;
      border-bottom: 1px solid rgba(48, 43, 34, 0.08);
      text-align: left;
      white-space: nowrap;
    }}
    .data-table th {{
      background: rgba(23, 92, 211, 0.06);
      color: var(--cool);
      font-size: 12px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }}
    .footnote {{
      margin-top: 10px;
      color: var(--muted);
      font-size: 12px;
    }}
    @media (max-width: 720px) {{
      .wrap {{ padding: 24px 14px 44px; }}
      .hero, .step-card {{ padding: 18px; border-radius: 24px; }}
      .chart-shell {{ min-height: 320px; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="hero">
      <p class="eyebrow">Query Response</p>
      <h1>{_text(title)}</h1>
      {_markdown_html(final_answer, "hero-note")}
    </section>
    <section class="section-list">
      {sections_html or '<div class="step-card"><div class="text-panel">本次查询暂无可展示内容。</div></div>'}
    </section>
  </div>
  <script>
    function renderMarkdownBlocks() {{
      const nodes = document.querySelectorAll('.md-content[data-markdown="1"]');
      for (const node of nodes) {{
        const raw = node.textContent || "";
        let rendered = raw;
        if (window.marked && typeof window.marked.parse === "function") {{
          rendered = window.marked.parse(raw, {{ gfm: true, breaks: true }});
        }} else {{
          rendered = raw.replace(/\\n/g, "<br>");
        }}
        if (window.DOMPurify && typeof window.DOMPurify.sanitize === "function") {{
          rendered = window.DOMPurify.sanitize(rendered);
        }}
        node.innerHTML = rendered;
        node.removeAttribute("data-markdown");
      }}
    }}
    window.addEventListener('load', renderMarkdownBlocks);
  </script>
  {scripts}
</body>
</html>"""


def _sections_html(report_sections: list[dict[str, Any]]) -> tuple[str, str]:
    cards: list[str] = []
    init_scripts: list[str] = []
    chart_counter = 0

    for section_index, section in enumerate(report_sections, start=1):
        if not isinstance(section, dict):
            continue
        blocks = section.get("blocks", [])
        block_html: list[str] = []
        if isinstance(blocks, list):
            for block_index, block in enumerate(blocks, start=1):
                if not isinstance(block, dict):
                    continue
                display_type = str(block.get("displayType") or "text")
                title = _text(block.get("title") or f"数据块 {block_index}")
                subtitle = _text(block.get("subtitle") or "")
                description = _text(block.get("description") or "")
                annotations = block.get("annotations", [])
                annotations_html = ""
                if isinstance(annotations, list) and annotations:
                    annotations_html = '<ul class="annotation-list">' + "".join(
                        f"<li>{_text(item)}</li>" for item in annotations if item
                    ) + "</ul>"

                body = ""
                if display_type == "chart" and isinstance(block.get("chartOption"), dict) and block.get("chartOption"):
                    chart_counter += 1
                    container_id = f"chart_{section_index}_{block_index}"
                    body = f'<div id="{container_id}" class="chart-shell"></div>'
                    option_json = json.dumps(block["chartOption"], ensure_ascii=False, default=str)
                    init_scripts.append(
                        f"""var chart_{chart_counter} = echarts.init(document.getElementById('{container_id}'));
chart_{chart_counter}.setOption({option_json}, true);"""
                    )
                elif display_type == "table":
                    body = _table_block_html(block.get("dataResult"))
                elif display_type == "kpi":
                    body = _kpi_block_html(block.get("dataResult"))
                else:
                    body = _markdown_html(
                        block.get("textContent") or block.get("description") or "",
                        "text-panel",
                    )

                block_html.append(
                    f"""<article class="block">
  <div class="block-header">
    <div>
      <h3 class="block-title">{title}</h3>
      {f'<div class="block-subtitle">{subtitle}</div>' if subtitle else ''}
    </div>
    <div class="block-kind">{_text(display_type)}</div>
  </div>
  {body}
  {_markdown_html(description, "caption")}
  {annotations_html}
  <div class="footnote">来源工具：{_text("、".join(block.get("sourceTools", [])) if isinstance(block.get("sourceTools"), list) else "")}</div>
</article>"""
                )

        cards.append(
            f"""<article class="step-card">
  <div class="step-head">
    <div>
      <div class="step-kicker">Step {section_index} / {_text(section.get('domainId') or 'unknown')}</div>
      <h2 class="step-title">{_text(section.get("objective") or f"步骤 {section_index}")}</h2>
      {_markdown_html(section.get("summary") or "", "step-meta")}
    </div>
    <div class="step-badge">{_text(section.get("status") or "success")}</div>
  </div>
  <div class="block-list">
    {''.join(block_html) or '<div class="text-panel">暂无数据块。</div>'}
  </div>
</article>"""
        )

    scripts = ""
    if init_scripts:
        resize_calls = "".join(f"chart_{index}.resize();" for index in range(1, chart_counter + 1))
        scripts = (
            "<script>"
            "window.addEventListener('load', function() {"
            + "".join(init_scripts)
            + "});"
            "window.addEventListener('resize', function() {"
            + resize_calls
            + "});"
            "</script>"
        )
    return "\n".join(cards), scripts


def _kpi_block_html(data_result: Any) -> str:
    rows = _rows_from_data_result(data_result)
    if not rows:
        return '<div class="text-panel">暂无指标数据。</div>'
    row = rows[0]
    cards = []
    for key, value in row.items():
        cards.append(
            f"""<div class="kpi">
  <span class="kpi-label">{_text(key)}</span>
  <div class="kpi-value">{_text(value)}</div>
</div>"""
        )
    return f'<div class="kpi-grid">{"".join(cards)}</div>'


def _table_block_html(data_result: Any) -> str:
    rows = _rows_from_data_result(data_result)
    columns = _columns_from_rows(rows)
    if not columns:
        return '<div class="text-panel">暂无表格数据。</div>'
    head = "".join(f"<th>{_text(column)}</th>" for column in columns)
    body = []
    for row in rows[:12]:
        cells = "".join(f"<td>{_text(row.get(column, ''))}</td>" for column in columns)
        body.append(f"<tr>{cells}</tr>")
    return (
        '<div class="table-wrap"><table class="data-table">'
        f"<thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody>"
        "</table></div>"
    )


def _rows_from_data_result(data_result: Any) -> list[dict[str, Any]]:
    if not isinstance(data_result, dict):
        return []
    rows = data_result.get("rows")
    if isinstance(rows, list):
        return [row for row in rows if isinstance(row, dict)]
    return []


def _columns_from_rows(rows: list[dict[str, Any]]) -> list[str]:
    columns: list[str] = []
    for row in rows:
        for key in row.keys():
            if key not in columns:
                columns.append(str(key))
    return columns


def _text(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _markdown_html(value: Any, css_class: str) -> str:
    return f'<div class="{css_class} md-content" data-markdown="1">{_text(value)}</div>'
