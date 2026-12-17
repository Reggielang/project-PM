// 任务状态、日期差、来源类型与字段别名。
var al = ["1", "2", "3"];
function rt(e, t) {
  return e.actual && e.actual <= t ? e.due ? e.actual <= e.due ? "按期完成" : "延期完成" : "已完成" : e.due ? e.due < t ? "已延期" : "进行中" : "待补日期";
}
function iS(e, t) {
  return Math.max(0, Math.round((Date.parse(e + "T00:00:00Z") - Date.parse(t + "T00:00:00Z")) / 864e5));
}
function jl(e, t) {
  return e.due ? iS(e.actual && e.actual <= t ? e.actual : t, e.due) : null;
}
function Va(e, t) {
  return ["已完成", "已关闭"].includes(e.state) ? e.state : e.due && e.due < t ? "已延期" : e.state || "待反馈";
}
function ea(e) {
  return !!e?.includes("完成") && !/(?:未|待)完成/.test(e);
}
function Bc(e, t) {
  return !t || (e.owners || []).includes(t);
}
function Ou(e, t) {
  let a = t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp("(?<![A-Za-z0-9-])" + a + "(?![A-Za-z0-9-])", "i").test(e);
}
var Ge = "项目专项会议",
  zn = ["研发月例会", "生产月例会", Ge],
  fr = [...zn, "日常事项"],
  Jx = {
    content: ["事项", "事项内容", "事项具体内容", "任务", "行动项"],
    owners: ["责任人", "负责人"],
    department: ["责任部门", "负责部门", "部门"],
    due: ["预计完成", "预计完成时间", "计划完成时间", "截止日期"],
    title: ["事项分类", "分类", "主题"],
    update: ["最新反馈", "进度反馈", "进度说明"]
  };
