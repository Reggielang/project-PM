// 会议表格合并、事项预填和编号。
function d2(e, t, a) {
  let l = e.indexOf(t.id),
    n = e.indexOf(a.id);
  return l < 0 || n < 0 ? null : {
    rows: e.slice(Math.min(l, n), Math.max(l, n) + 1),
    first: Math.min(t.column, a.column),
    last: Math.max(t.column, a.column)
  };
}
function f2(e, t) {
  return e.first === t.first && e.last === t.last && e.rows.length === t.rows.length && e.rows.every((a, l) => a === t.rows[l]);
}
function Oi(e, t) {
  return e.first <= t.column && t.column <= e.last && e.rows.includes(t.id);
}
function ki(e, t) {
  return e.first <= t.last && t.first <= e.last && e.rows.some(a => t.rows.includes(a));
}
function c2(e, t) {
  return e.filter(a => {
    let l = t.indexOf(a.rows[0]);
    return l >= 0 && a.rows.every((n, r) => n === t[l + r]);
  });
}
var sl = $(kt());
var tp = [["质量体系", "蔡刚", "质量体系|生产基地副总经理"], ["基地质量中心", "唐棋", "基地质量中心|质量中心|QC|质量控制"], ["制剂生产中心", "詹付凤", "制剂生产中心|制剂生产部"], ["原料药生产中心", "陈伟东", "原料药生产中心|原料药生产部|原料生产中心"], ["技术部", "段迪", "技术部|技术服务部"], ["仓储物流部", "段迪", "仓储物流部|仓储物流|仓储部"], ["工程部", "段迪", "工程部|工程与设施管理部"], ["国际营销", "朱丽", "国际营销"], ["国内商务", "朱鑫", "国内商务"], ["HR一部", "王菊", "HR[一1]部|人力资源部"], ["EHS部", "陶伟", "EHS部?|环境健康安全"], ["土建部", "黄俊璋", "土建(?:工程)?部"], ["成都生产部", "唐刚", "成都生产部"], ["经营管理部", "张雄、张发贵", "经营管理部|经管部"], ["研发体系", "胡和平", "研发体系|药物研究院|研发部"], ["国内注册", "张桂玲", "国内注册(?:部)?"], ["北美业务拓展", "李莎莎", "北美业务拓展|北美事业部"], ["财务部", "高岚、潘虹", "财务部"], ["商务准入部", "何利", "商务准入部"], ["制剂CDMO", "廖晓明", "制剂CDMO"], ["新兴事业部", "贾建忠", "新兴事业部"], ["生产体系", "任永春", "生产体系"], ["IT部", "叶韬", "IT部|信息技术部|信息化部"], ["执行副总裁", "徐夏良", "执行副总裁"], ["董事长兼总裁", "丁总", "董事长兼总裁"], ["总助", "高碟", "总助"], ["项目管理&采购", "管静", "项目管理(?:部|&采购)|(?:成本优化[及与]?)?采购部"]],
  IS = [["IT相关", /\b(?:WMS|MES|APS|ERP|LIMS|IT)\b|信息化|系统上线|软件接口/i], ["制度相关", /制度|分摊原则|管理办法|考核标准/], ["质量提升相关", /质量提升|质量整改|质量审计|质量异常|不合格/], ["标准投料量", /投料量|标准领用/], ["工程建设", /土建|车间改造|工程建设|设备安装|验收/], ["项目发补", /发补/], ["项目相关", /申报|注册|项目|中试|工艺|验证/], ["人员招聘", /招聘|补员/]];
function p2(e) {
  if (!e.trim()) return {
    title: "",
    department: "",
    owners: [],
    priority: ""
  };
  let t = tp.flatMap(([o, d, f]) => {
      let p = new RegExp(f, "i").exec(e);
      return p ? [{
        department: o,
        names: d.split("、"),
        position: p.index
      }] : [];
    }).sort((o, d) => o.position - d.position),
    a = [...new Set(tp.flatMap(([, o]) => o.split("、")).filter(o => e.includes(o)))],
    l = !t.length && a.length ? tp.filter(([, o]) => o.split("、").some(d => a.includes(d))) : [],
    n = t.length ? t.map(o => o.department).join("、") : l.length === 1 ? l[0][0] : "",
    r = a.length ? a : [...new Set(t.flatMap(o => o.names))],
    u = IS.find(([, o]) => o.test(e))?.[0] || "其他事项",
    A = /紧急|立即|停产|断供|最高优先|必须|重大风险|重点项目|加急/.test(e) ? "1" : /尽快|加快|延期|滞后|阻塞|整改|月底|前完成|前汇报/.test(e) ? "2" : "3";
  return {
    title: u,
    department: n,
    owners: r,
    priority: A
  };
}
function Ru(e, t, a) {
  let l = t.filter(r => r.kind === "tasks").map(r => r.record),
    n = [...e, ...l].filter(r => r.kind === a).map(r => Number(r.number) || 0);
  return String(Math.max(0, ...n) + 1);
}
