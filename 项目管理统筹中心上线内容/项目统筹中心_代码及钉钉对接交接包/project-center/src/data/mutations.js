// 输入校验、版本冲突、变更记录、创建、删除和还原。
var Tu = e => JSON.parse(JSON.stringify(e));
function Y2(e, t) {
  let a = {
    tasks: ["content", "owners", "department", "priority", "title", "informationSource", "assessment", "due", "dueRaw", "forecast", "progress", "state", "update", "notes", "starred", "textStyles"],
    goals: ["name", "title", "owners", "department", "category", "subtype", "kpi", "planStart", "due", "dueRaw", "actual", "forecast", "update", "notes"],
    projects: ["name", "department", "owners", "notes"],
    engineering: ["owners", "department", "title", "due", "dueRaw", "forecast", "state", "update", "risk", "notes"]
  };
  if (!a[e]) throw new Error("不支持此类型的编辑");
  for (let [l, n] of Object.entries(t)) {
    if (!a[e].includes(l)) throw new Error("不能修改字段：" + l);
    if (l === "owners") {
      if (!Array.isArray(n) || n.some(r => typeof r != "string" || r.length > 60)) throw new Error("责任人格式不正确");
    } else if (l === "progress") {
      if (n !== null && (typeof n != "number" || !Number.isFinite(n) || n < 0 || n > 100)) throw new Error("进度必须在0到100之间");
    } else if (l === "starred") {
      if (typeof n != "boolean") throw new Error("星标格式不正确");
    } else if (l === "textStyles") {
      if (!n || typeof n != "object" || Array.isArray(n) || Object.entries(n).some(([r, u]) => !["content", "update", "department"].includes(r) || typeof t[r] != "string" || !Array.isArray(u) || u.length > t[r].length || u.some(A => !A || typeof A != "object"))) throw new Error("文字格式不正确");
    } else if (typeof n != "string" || n.length > 15e3) throw new Error("字段格式不正确或内容过长");
    if (["due", "planStart", "actual", "forecast"].includes(l) && n && Nl(n) !== n) throw new Error("请填写有效的完整日期");
  }
  if (t.content !== void 0 && !t.content.trim()) throw new Error("事项内容不能为空");
  if (t.name !== void 0 && !t.name.trim()) throw new Error("项目名称不能为空");
  if (t.title !== void 0 && e === "goals" && !t.title.trim()) throw new Error("年度目标不能为空");
  if (t.state !== void 0 && !["待反馈", "进行中", "受阻", "已完成", "已关闭"].includes(t.state)) throw new Error("任务状态不正确");
  if (t.priority !== void 0 && t.priority !== "" && !al.includes(t.priority)) throw new Error("重要级别只能选择 1、2 或 3");
  if (t.assessment !== void 0 && !["", "是", "否"].includes(t.assessment)) throw new Error("绩效标记不正确");
}
function CA(e, t, a, l, n, r) {
  let {
      progressHistory: u,
      ...A
    } = l,
    {
      progressHistory: o,
      ...d
    } = n;
  e.logs = e.logs || [], e.logs.unshift({
    id: crypto.randomUUID(),
    record_id: t + ":" + a,
    actor: r,
    created_at: new Date().toISOString(),
    before: JSON.stringify(A),
    after: JSON.stringify(d)
  }), e.logs = e.logs.slice(0, 200);
}
function ig(e, t) {
  let a = {
    ...t
  };
  a.owners && (a.owners = [...new Set(a.owners.map(r => r.trim()).filter(Boolean))]), a.department !== void 0 && (a.departmentInferred = !1, a.departmentBasis = "手工填写"), a.dueRaw !== void 0 && a.due === void 0 && (a.due = Nl(a.dueRaw) || ""), a.due !== void 0 && a.dueRaw === void 0 && (a.dueRaw = a.due);
  let l = a.due !== void 0 && a.due !== e.due,
    n = a.planStart !== void 0 && a.planStart !== e.planStart;
  return (l || n) && (a.originalDue = e.originalDue ?? e.due ?? "", a.originalPlanStart = e.originalPlanStart ?? e.planStart ?? "", a.planChanges = [...(e.planChanges || []), {
    at: new Date().toISOString(),
    beforeDue: e.due || "",
    afterDue: a.due ?? e.due ?? "",
    beforeStart: e.planStart || "",
    afterStart: a.planStart ?? e.planStart ?? ""
  }]), a;
}
function K2(e, t, a, l, n, r = "") {
  let u = Tu(e),
    A = u[t];
  if (!Array.isArray(A)) throw new Error("记录类型不正确");
  let o = A.findIndex(y => y.id === a);
  if (o < 0) throw new Error("记录不存在或已删除");
  let d = A[o];
  if ((d.version || 0) !== n) throw new Error("记录已更新，请关闭详情并重新打开后编辑");
  let f = r ? JSON.parse(r.slice(8)) : null;
  if (f) {
    if (t !== "tasks" || !d.owners.includes(f.owner) || f.scope !== "全部事项" && f.scope !== d.kind) throw new Error("当前个人视图不包含该事项");
    if (Object.keys(l).some(y => !["update", "progress", "state", "forecast", "notes", "textStyles"].includes(y))) throw new Error("个人演示视图仅可更新进度，基础信息请由项目管理部维护");
  }
  t === "tasks" && d.kind !== "日常事项" && l.state === "已关闭" && (l = {
    ...l,
    state: "已完成"
  }), Y2(t, l);
  let p = f?.owner || "项目管理部",
    c = new Date().toISOString(),
    m = ig(d, l),
    x = {
      ...d,
      ...m,
      updatedAt: c,
      version: (d.version || 0) + 1
    };
  if (t === "tasks" && wi(d, x, c, m.textStyles, p), A[o] = x, CA(u, t, a, d, x, p), t === "projects") for (let y of u.goals.filter(L => L.code === d.code && ["name", "department", "owners"].some(v => l[v] !== void 0))) {
    let L = Tu(y);
    for (let v of ["name", "department", "owners"]) l[v] !== void 0 && (y[v] = Tu(m[v]));
    y.version = (y.version || 0) + 1, y.updatedAt = x.updatedAt, ["name", "department", "owners"].some(v => l[v] !== void 0) && CA(u, "goals", y.id, L, y, "项目基础信息同步");
  }
  if (t === "goals") {
    let y = u.projects.find(L => L.code === d.code);
    y && (y.version = (y.version || 0) + 1);
  }
  return (t === "goals" || t === "projects") && xp(u), u.meta.revision = (u.meta.revision || 0) + 1, u;
}
function Bi(e, t) {
  let a = Tu(e);
  if (!fr.includes(t.kind)) throw new Error("请选择事项来源");
  let {
      kind: l,
      meetingName: n,
      meetingDate: r,
      meetingId: u,
      meetingSourceKey: A,
      ...o
    } = t,
    d = l === Ge,
    f = typeof n == "string" ? n.trim() : "";
  if (d && (!f || f.length > 120)) throw new Error("请填写会议名称，最多 120 字");
  if (d && r && Nl(r) !== r) throw new Error("请填写有效的会议日期");
  if (l !== "日常事项" && o.state === "已关闭" && (o.state = "已完成"), Y2("tasks", o), !o.content?.trim()) throw new Error("请填写事项内容");
  let p = d ? null : l === "研发月例会" ? 4 : l === "生产月例会" ? 5 : 6,
    c = [...a.tasks, ...(a.trash || []).filter(v => v.kind === "tasks").map(v => v.record)].filter(v => v.kind === l),
    m = Ru(a.tasks, a.trash || [], l),
    x = Math.max(p === 6 ? 1 : 2, ...c.map(v => v.source?.row || 0)) + 1,
    y = a.sources?.find(v => v.index === p),
    L = {
      id: "local-" + crypto.randomUUID(),
      kind: l,
      number: m,
      title: l === "日常事项" ? "日常事项" : "新增事项",
      year: String(new Date().getFullYear()),
      month: String(new Date().getMonth() + 1),
      content: o.content.trim(),
      owners: [],
      department: "",
      departmentInferred: !1,
      departmentBasis: "手工填写",
      priority: "",
      due: "",
      dueRaw: "",
      forecast: "",
      state: "待反馈",
      progress: null,
      update: "",
      notes: "",
      assessment: "",
      history: [],
      informationSource: "系统新增",
      ...o,
      ...(d || typeof u === "string" && f ? {
        meetingName: f,
        meetingDate: r || "",
        ...(typeof u == "string" ? {
          meetingId: u
        } : {}),
        ...(typeof A == "string" ? {
          meetingSourceKey: A
        } : {})
      } : {}),
      source: d ? {
        file: Ge,
        sheet: f,
        row: x
      } : {
        index: p,
        file: y?.name || "附件" + p,
        sheet: p === 6 ? "事项跟进" : "往期会议任务项",
        row: x
      },
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      version: 0
    };
  return a.tasks.push(L), CA(a, "tasks", L.id, {}, L, "新增事项"), a.meta.revision = (a.meta.revision || 0) + 1, {
    data: a,
    record: L
  };
}
function Q2(e, t, a) {
  let l = Tu(e),
    n = l.tasks.findIndex(u => u.id === t);
  if (n < 0) throw new Error("事项不存在或已删除");
  let r = l.tasks[n];
  if ((r.version || 0) !== a) throw new Error("事项已更新，请重新打开后再删除");
  return l.tasks.splice(n, 1), l.trash = l.trash || [], l.trash.unshift({
    id: crypto.randomUUID(),
    kind: "tasks",
    record: r,
    deletedAt: new Date().toISOString()
  }), CA(l, "tasks", t, r, {
    deleted: !0,
    content: r.content
  }, "移入已删除事项"), l.meta.revision = (l.meta.revision || 0) + 1, l;
}
function _2(e, t) {
  let a = Tu(e),
    l = (a.trash || []).findIndex(u => u.id === t);
  if (l < 0) throw new Error("已删除记录不存在");
  let n = a.trash[l].record;
  if (a.tasks.some(u => u.id === n.id)) throw new Error("该事项已经存在，不能重复恢复");
  let r = {
    ...n,
    state: n.kind !== "日常事项" && n.state === "已关闭" ? "已完成" : n.state,
    version: (n.version || 0) + 1,
    updatedAt: new Date().toISOString()
  };
  return a.tasks.push(r), a.trash.splice(l, 1), CA(a, "tasks", n.id, {
    deleted: !0
  }, r, "恢复事项"), a.meta.revision = (a.meta.revision || 0) + 1, a;
}
