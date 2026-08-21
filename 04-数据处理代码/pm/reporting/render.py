"""Render validated report facts and insights as DingTalk-safe Markdown."""
from __future__ import annotations

from typing import Any, Mapping


def _safe_text(value: Any, limit: int = 300) -> str:
    """移除可能改变 Markdown 结构的字符，保持模型文本只作为普通正文显示。"""
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    for character in ("\\", "`", "*", "_", "[", "]", "<", ">"):
        text = text.replace(character, "")
    return text[:limit]


def _percentage(value: Any) -> str:
    return f"{float(value or 0) * 100:.1f}%"


def _amount(value: Any) -> str:
    return f"{float(value or 0):,.2f}"


def fallback_insights(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """模型不可用时提供确定性摘要和最低限度的闭环行动，保证自动化不断档。"""
    if snapshot["alerts"] or snapshot["cost"]["risk_projects"]:
        summary = "当前项目组合存在需要优先处置的预警和成本风险，请结合下列清单推进闭环。"
    else:
        summary = "当前未识别到需要升级处置的预警，建议继续按既定节奏复核关键指标。"
    return {
        "management_summary": summary,
        "key_observations": [],
        "risk_analysis": [],
        "recommended_actions": [{
            "priority": "P1",
            "action": "复核重点预警的责任人、纠偏计划和完成时间，并在下一周期更新状态。",
            "owner_role": "项目负责人",
            "due_window": "下一报告周期前",
        }],
    }


def render_markdown(snapshot: Mapping[str, Any], insights: Mapping[str, Any]) -> str:
    """将程序负责的数值事实与已校验的模型研判拼装为最终 Markdown。"""
    period_label = "周报" if snapshot["period"] == "weekly" else "月报"
    overview = snapshot["overview"]
    lines = [
        f"# 项目整体汇报｜{period_label}",
        f"> 数据截至：{snapshot['data_as_of']}",
        "",
        "## 一、管理摘要",
        _safe_text(insights["management_summary"]),
        "",
        "## 二、项目经营全景",
        f"- 项目总数：{overview['project_total']}",
        f"- 成本风险项目：{overview['cost_risk_project_count']}",
        f"- 预警总数：{overview['alert_total']}",
        f"- 阶段完成率：{_percentage(overview['stage_completion_rate'])}",
        f"- 累计预算：{_amount(snapshot['cost']['approved_budget_total'])}",
        f"- 累计实际使用：{_amount(snapshot['cost']['actual_usage_total'])}",
        f"- 累计超支金额：{_amount(snapshot['cost']['overspend_total'])}",
    ]

    if snapshot["cost"]["risk_projects"] or snapshot["alerts"]:
        lines.extend(["", "## 三、重点风险（数据清单）"])
        # 此处的前五项是固定看板清单的展示上限，不会截断模型的观察、风险或行动列表。
        for row in snapshot["cost"]["risk_projects"][:5]:
            lines.append(
                "- 成本风险｜{code}｜预算使用率 {rate}｜超支 {overspend}".format(
                    code=_safe_text(row["project_code"]),
                    rate=_percentage(row["budget_usage_rate"]),
                    overspend=_amount(row["overspend_amount"]),
                )
            )
        for row in snapshot["alerts"][:5]:
            lines.append(
                "- {severity}色预警｜{code}｜{alert_type}｜{message}".format(
                    severity=_safe_text(row["severity"]),
                    code=_safe_text(row["project_code"]),
                    alert_type=_safe_text(row["alert_type"]),
                    message=_safe_text(row["message"]),
                )
            )

    observations = insights.get("key_observations", [])
    if observations:
        lines.extend(["", "## 四、AI 研判"])
        lines.extend(f"- {_safe_text(item)}" for item in observations)
    for item in insights.get("risk_analysis", []):
        codes = "、".join(_safe_text(code) for code in item.get("project_codes", []))
        lines.append(f"- {item.get('severity', 'MEDIUM')}｜{codes}｜{_safe_text(item.get('analysis'))}")

    actions = insights.get("recommended_actions", [])
    if actions:
        lines.extend(["", "## 五、建议行动"])
        for action in actions:
            lines.append(
                "- {priority}｜{action}（建议角色：{owner}；时限：{due}）".format(
                    priority=_safe_text(action.get("priority"), 8),
                    action=_safe_text(action.get("action")),
                    owner=_safe_text(action.get("owner_role"), 80),
                    due=_safe_text(action.get("due_window"), 80),
                )
            )

    if snapshot["data_quality"]:
        lines.extend(["", "## 六、数据质量说明"])
        lines.extend(f"- {_safe_text(item)}" for item in snapshot["data_quality"])
    return "\n".join(lines)


def build_dingtalk_payload(markdown: str, period: str) -> dict[str, Any]:
    """将正文包成钉钉 Markdown 消息体；发送动作仍由外部自动化负责。"""
    label = "项目整体周报" if period == "weekly" else "项目整体月报"
    return {"msgtype": "markdown", "markdown": {"title": label, "text": markdown}}
