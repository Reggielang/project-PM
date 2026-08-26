"""Render validated report facts and insights as deterministic Markdown.

The model supplies narrative insights only. Numeric facts, tables and
DingTalk-compatible text charts are rendered here so the delivered report
remains auditable across clients.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping


def _safe_text(value: Any, limit: int = 300) -> str:
    """Keep model text from changing Markdown structure or overflowing cells."""
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    for character in ("\\", "`", "*", "_", "[", "]", "<", ">", "|"):
        text = text.replace(character, "")
    return text[:limit]


def _percentage(value: Any) -> str:
    return f"{float(value or 0) * 100:.1f}%"


def _amount(value: Any) -> str:
    return f"{float(value or 0):,.2f}"


def _table_text(value: Any, limit: int = 300) -> str:
    return _safe_text(value, limit) or "数据待补全"


def _display_datetime(value: Any) -> str:
    """Render ISO timestamps in the report as ``YYYY-MM-DD HH:MM:SS``."""
    text = str(value or "").strip()
    if not text:
        return "数据待补全"
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return _table_text(text)
    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def _severity_name(value: Any) -> str:
    normalized = str(value or "").upper()
    if normalized in {"HIGH", "RED", "红", "高"} or "红" in normalized:
        return "HIGH"
    if normalized in {"MEDIUM", "YELLOW", "黄", "中"} or "黄" in normalized:
        return "MEDIUM"
    if normalized in {"LOW", "GREEN", "绿", "低"} or "绿" in normalized:
        return "LOW"
    return normalized if normalized in {"HIGH", "MEDIUM", "LOW"} else "MEDIUM"


def _severity_label(value: Any) -> str:
    return {"HIGH": "🔴 HIGH", "MEDIUM": "🟡 MEDIUM", "LOW": "🟢 LOW"}[_severity_name(value)]


def _risk_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Select top financial risks plus every red-warning project."""
    cost_rows = list(snapshot.get("cost", {}).get("risk_projects", []))
    alerts = list(snapshot.get("alerts", []))
    alert_by_code: dict[str, str] = {}
    rank = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    for alert in alerts:
        code = str(alert.get("project_code") or "").strip()
        if not code:
            continue
        severity = _severity_name(alert.get("severity"))
        if code not in alert_by_code or rank[severity] > rank[alert_by_code[code]]:
            alert_by_code[code] = severity

    cost_rows.sort(
        key=lambda row: (float(row.get("overspend_amount") or 0), float(row.get("budget_usage_rate") or 0)),
        reverse=True,
    )
    selected_codes = {str(row.get("project_code") or "") for row in cost_rows[:10]}
    selected_codes.update(code for code, severity in alert_by_code.items() if severity == "HIGH")
    selected_codes.update(
        str(row.get("project_code") or "")
        for row in cost_rows
        if _severity_name(row.get("cost_risk")) == "HIGH"
    )
    by_code = {str(row.get("project_code") or ""): row for row in cost_rows}
    order = {str(row.get("project_code") or ""): index for index, row in enumerate(cost_rows)}
    rows: list[dict[str, Any]] = []
    for code in sorted(selected_codes, key=lambda value: order.get(value, len(cost_rows))):
        row = by_code.get(code, {})
        rate = row.get("budget_usage_rate")
        severity = alert_by_code.get(code)
        if severity is None:
            cost_severity = _severity_name(row.get("cost_risk"))
            if cost_severity in {"HIGH", "MEDIUM", "LOW"}:
                severity = cost_severity
            else:
                rate_number = float(rate or 0)
                severity = "HIGH" if rate_number >= 1.5 else "MEDIUM" if rate_number >= 1.2 else "LOW"
        rows.append({
            "project_code": code,
            "risk_type": next(
                (alert.get("alert_type") for alert in alerts if alert.get("project_code") == code),
                "成本风险",
            ),
            "budget_usage_rate": rate,
            "overspend_amount": row.get("overspend_amount"),
            "severity": severity,
        })
    return rows


def _warning_counts(snapshot: Mapping[str, Any]) -> dict[str, int]:
    by_code: dict[str, str] = {}
    rank = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    for alert in snapshot.get("alerts", []):
        code = str(alert.get("project_code") or "").strip()
        if not code:
            continue
        severity = _severity_name(alert.get("severity"))
        current = by_code.get(code, "LOW")
        if rank[severity] > rank[current]:
            by_code[code] = severity
    return {level: sum(value == level for value in by_code.values()) for level in ("HIGH", "MEDIUM", "LOW")}


def _top5_cost_chart(snapshot: Mapping[str, Any]) -> list[str]:
    """Render a plain-text bar chart that DingTalk Markdown can display."""
    rows = [
        row for row in snapshot.get("cost", {}).get("risk_projects", [])
        if float(row.get("overspend_amount") or 0) > 0
    ]
    rows.sort(key=lambda row: float(row.get("overspend_amount") or 0), reverse=True)
    if not rows:
        return ["数据待补全：没有可用于绘制超支占比的正数金额。"]
    top = rows[:5]
    total = float(snapshot.get("cost", {}).get("overspend_total") or 0)
    top_total = sum(float(row.get("overspend_amount") or 0) for row in top)
    other = max(total - top_total, 0)
    max_amount = max(float(row.get("overspend_amount") or 0) for row in top) or 1
    lines = [
        "### 成本风险 Top 5（超支金额，万元）",
        "（每格代表相对金额；括号内为占全部超支金额比例）",
    ]
    for row in top:
        amount = float(row.get("overspend_amount") or 0)
        ratio = amount / total * 100 if total > 0 else 0
        width = max(1, min(12, round(amount / max_amount * 12)))
        bar = "█" * width + "░" * (12 - width)
        lines.append(
            f"- {_table_text(row.get('project_code'), 80)}：{bar} "
            f"{amount:,.2f} 万元（{ratio:.1f}%）"
        )
    if other > 0:
        ratio = other / total * 100 if total > 0 else 0
        width = max(1, min(12, round(other / max_amount * 12)))
        bar = "█" * width + "░" * (12 - width)
        lines.append(f"- 其他项目：{bar} {other:,.2f} 万元（{ratio:.1f}%）")
    return lines


def _warning_chart(snapshot: Mapping[str, Any]) -> list[str]:
    """Render warning levels as a compact text matrix for DingTalk."""
    counts = _warning_counts(snapshot)
    if not snapshot.get("alerts"):
        return ["数据待补全：没有预警记录，无法绘制预警等级矩阵。"]
    return [
        f"- 🔴 HIGH 红色预警：**{counts['HIGH']}** 个",
        f"- 🟡 MEDIUM 黄色预警：**{counts['MEDIUM']}** 个",
        f"- 🟢 LOW 绿色预警：**{counts['LOW']}** 个",
    ]


def fallback_insights(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Provide stable narrative and an auditable action when KIMI is unavailable."""
    if snapshot.get("alerts") or snapshot.get("cost", {}).get("risk_projects"):
        summary = "当前项目组合存在需要优先处置的预警和成本风险，请结合下列清单推进闭环。"
    else:
        summary = "当前未识别到需要升级处置的预警，建议继续按既定节奏复核关键指标。"
    return {
        "management_summary": summary,
        "key_observations": [],
        "risk_analysis": [],
        "recommended_actions": [{
            "priority": "P1",
            "action": "复核重点预警的责任人、纠偏计划和完成时间，并在下一报告周期更新状态。",
            "owner_role": "项目负责人",
            "due_window": "下一报告周期前",
            "expected_output": "形成行动闭环并更新状态。",
        }],
    }


def render_markdown(snapshot: Mapping[str, Any], insights: Mapping[str, Any]) -> str:
    """Render a six-section report from snapshot facts and validated insights."""
    period_label = "周报" if snapshot.get("period") == "weekly" else "月报"
    overview = snapshot.get("overview", {})
    cost = snapshot.get("cost", {})
    amount_unit = _table_text(snapshot.get("amount_unit") or "万元", 20)
    risk_rows = _risk_rows(snapshot)
    lines = [
        f"# 📋 项目整体汇报｜{period_label}",
        f"> 数据截至：{_display_datetime(snapshot.get('data_as_of'))}",
        "",
        "## 📋 一、管理摘要",
        _safe_text(insights.get("management_summary")) or "数据待补全：未生成管理摘要。",
        "",
        "| 核心指标 | 数值 |",
        "| --- | ---: |",
        f"| 项目总数 | **{int(overview.get('project_total') or 0)}** |",
        f"| 阶段完成率 | **{_percentage(overview.get('stage_completion_rate'))}** |",
        f"| 风险项目数 | **{int(overview.get('cost_risk_project_count') or 0)}** |",
        f"| 累计超支额（{amount_unit}） | **{_amount(cost.get('overspend_total'))}** |",
        f"项目总数：{int(overview.get('project_total') or 0)}；阶段完成率：{_percentage(overview.get('stage_completion_rate'))}。",
        "",
        "## 📊 二、项目经营全景",
        "| 财务指标 | 金额（万元） |",
        "| --- | ---: |",
        f"| 累计预算 | {_amount(cost.get('approved_budget_total'))} |",
        f"| 累计实际使用 | {_amount(cost.get('actual_usage_total'))} |",
        f"| 累计超支 | {_amount(cost.get('overspend_total'))} |",
        "",
    ]
    lines.extend(_top5_cost_chart(snapshot))
    lines.extend(["", "### 预警等级矩阵", ""])
    lines.extend(_warning_chart(snapshot))
    lines.extend(["", "## ⚠️ 三、重点风险清单"])
    if risk_rows:
        lines.extend([
            "| 项目编号 | 风险类型 | 预算使用率 | 超支金额（万元） | 预警等级 |",
            "| --- | --- | ---: | ---: | --- |",
        ])
        for row in risk_rows:
            rate = _percentage(row["budget_usage_rate"]) if row["budget_usage_rate"] is not None else "数据待补全"
            amount = _amount(row["overspend_amount"]) if row["overspend_amount"] is not None else "数据待补全"
            lines.append(
                f"| {_table_text(row['project_code'], 64)} | {_table_text(row['risk_type'], 40)} | "
                f"{rate} | {amount} | {_severity_label(row['severity'])} |"
            )
    else:
        lines.append("数据待补全：当前快照没有可展示的风险项目。")

    lines.extend(["", "## 🧠 四、AI 深度研判"])
    observations = insights.get("key_observations", [])
    risk_analysis = insights.get("risk_analysis", [])
    if observations:
        lines.extend(f"- {_safe_text(item)}" for item in observations)
    if risk_analysis:
        for item in risk_analysis:
            codes = "、".join(_table_text(code, 64) for code in item.get("project_codes", [])) or "数据待补全"
            lines.append(f"- {_severity_label(item.get('severity'))}｜{codes}｜{_safe_text(item.get('analysis'))}")
    if not observations and not risk_analysis:
        lines.append("数据待补全：本周期未生成可审计的模型归因分析。")

    lines.extend(["", "## 🎯 五、建议行动"])
    actions = insights.get("recommended_actions", [])
    if actions:
        lines.extend([
            "| 优先级 | 行动事项 | 责任角色 | 完成时限 | 预期产出 |",
            "| --- | --- | --- | --- | --- |",
        ])
        for action in actions:
            lines.append(
                f"| {_table_text(action.get('priority'), 8)} | {_table_text(action.get('action'))} | "
                f"{_table_text(action.get('owner_role'), 80)} | {_table_text(action.get('due_window'), 80)} | "
                f"{_table_text(action.get('expected_output'), 120)} |"
            )
    else:
        lines.append("数据待补全：当前没有可审计的行动建议。")

    lines.extend(["", "## 📝 六、数据质量说明"])
    if snapshot.get("data_quality"):
        lines.extend(f"- {_safe_text(item)}" for item in snapshot["data_quality"])
    else:
        lines.append("当前快照未登记数据质量问题。")
    return "\n".join(lines)


def build_dingtalk_payload(markdown: str, period: str) -> dict[str, Any]:
    """Wrap rendered Markdown as a DingTalk message payload."""
    label = "项目整体周报" if period == "weekly" else "项目整体月报"
    return {"msgtype": "markdown", "markdown": {"title": label, "text": markdown}}
