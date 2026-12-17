// 风险分级、多人拆分及周提醒键，供页面和提醒模块复用。
const weeklyTaskRiskLabels = ["低风险", "中风险", "高风险", "严重风险"];
function weeklyTaskRisk(remaining, priority) {
  if (!Number.isInteger(remaining) || remaining > 15) return null;
  const base = remaining >= 8 ? 0 : remaining >= 4 ? 1 : remaining >= -7 ? 2 : 3;
  const maximum = remaining < 0 ? 3 : 2;
  const level = String(priority) === "1" ? Math.min(base + 1, maximum) : base;
  return {
    level,
    label: weeklyTaskRiskLabels[level]
  };
}
function weeklyReminderRows(sources, asOf) {
  const iso = iA(asOf);
  if (!iso) return [];
  const monday = new Date(iso + "T00:00:00Z");
  monday.setUTCDate(monday.getUTCDate() - (monday.getUTCDay() + 6) % 7);
  const week = monday.toISOString().slice(0, 10);
  return sources.flatMap(({
    name,
    near,
    late
  }) => [...late, ...near].flatMap(({
    task,
    due,
    remaining
  }) => {
    const risk = weeklyTaskRisk(remaining, task.priority);
    if (!risk) return [];
    const owners = [...new Set((task.owners || []).map(owner => owner.trim()).filter(Boolean))];
    return (owners.length ? owners : [""]).map(owner => {
      const key = task.id + "|" + due + "|" + owner;
      return {
        来源: task.kind === "日常事项" && task.informationSource || name,
        事项ID: task.id,
        事项: task.content,
        责任人: owner,
        责任部门: task.department || "",
        重要级别: task.priority || "",
        预计完成: due,
        剩余天数: remaining,
        到期情况: remaining < 0 ? "已超期 " + -remaining + " 天" : remaining === 0 ? "今天到期" : "剩余 " + remaining + " 天",
        风险等级: risk.label,
        风险排序: risk.level,
        提醒对象: !owner ? "项目管理部（待补责任人）" : risk.level === 3 ? "责任人及项目管理部" : "责任人",
        周起始日: week,
        提醒键: key,
        周发送去重键: week + "|" + task.id + "|" + owner
      };
    });
  })).sort((a, b) => b.风险排序 - a.风险排序 || a.剩余天数 - b.剩余天数);
}
