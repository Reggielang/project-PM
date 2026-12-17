// 交接版为 AI 部门增加的 Node 调用入口。由 build.cjs 与网页的原有函数拼接，勿单独 require 本片段。
// 输入为本地版 tasks 数组和业务日期，可离线计算两类事项的预警明细，不负责调度和推送。
function buildWeeklyRows(tasks, asOf = Wc()) {
  if (!Array.isArray(tasks)) throw new TypeError('需要传入 tasks 数组');
  if (!iA(asOf)) throw new TypeError('业务日期无效，请使用 YYYY-MM-DD');
  const ids = new Set();
  for (const task of tasks) {
    if (!task || typeof task.id !== 'string' || !task.id.trim() || ids.has(task.id))
      throw new TypeError('事项 ID 缺失或重复，请复核数据');
    ids.add(task.id);
    if (task.owners != null && (!Array.isArray(task.owners) || task.owners.some(v => typeof v !== 'string')))
      throw new TypeError('owners 必须是姓名字符串数组');
  }
  const sources = [...Kx(tasks, asOf, 'meetings'), ...Kx(tasks, asOf, 'daily')];
  return weeklyReminderRows(sources, asOf);
}
module.exports = {buildWeeklyRows, weeklyTaskRisk};
