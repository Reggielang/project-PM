// 土建的层级、行列编辑、完成标记和历史。
var pA = ["未启动", "进行中", "按时完成", "延期完成"];
function Kc(e) {
  return e === "title" || e === "department" || e === "progress";
}
var xS = ["title", "department", "owner", "planned", "revised", "status", "progress", "number", "parent", "completion"];
function Qc(e, t, a) {
  let l = new Set(),
    n = t;
  for (; n && !l.has(n);) {
    if (n === a) return !0;
    l.add(n), n = e.find(r => r.id === n)?.parent || "";
  }
  return !1;
}
function St(e, t, a, l, n = "", r = "", u = "", A = "") {
  return {
    id: e,
    parent: t,
    number: a,
    title: l,
    department: n,
    owner: "",
    planned: r,
    revised: u,
    status: "",
    completion: "",
    progress: A,
    version: 0
  };
}
var ta = "土建部",
  yS = [St("9", "", "9", "研发基地并联验收", "", "2026/7/17", "08/17"), St("9.1", "9", "9.1", "档案验收（获得档案验收意见表）", ta, "2025/9/30", "2026/11/30", `按三个标段分开整理验收资料（1号楼、2号楼、3–7号楼）。
1#楼、3–7#楼资料：情况说明档案馆已完成递交，付款后提供档案验收意见表，预计11月下旬获取。
2#楼资料：已递交，但因更新了新老师，档案馆老师将全部重新审核资料，等老师通知。`), St("9.3", "9", "9.3", "特殊建设资料", ta, "2025/9/5", "2026/9/30", "已完成线上审核，但消防被抽查，需要黑龙江设计单位去平台回复内容，EHS已协调，对方已去平台确认，等住建局回复意见。"), St("9.4", "9", "9.4", "质量验收", ta, "2026/7/15", "2027/1/31"), St("9.4.1", "9.4", "9.4.1", "合图", ta, "2026/10/23", "", "竣工图合图，2号楼已完成合图，1号楼合图已完成修改中，同步合同流程签订中，合图后正常情况下需走图审及特消流程。"), St("9.4.2", "9.4", "9.4.2", "图审（出具图审报告）", ta, "2026/11/9", "12/10", "合图完成后图审机构根据图审内容报价而后进行图审，预计12月上旬完成线上图审（已完成初审，设计单位修改图纸中）。"), St("9.4.3", "9.4", "9.4.3", "特消（出具特消编号）", ta, "2026/11/23", "12/31", "图审完成后走特消流程（线上），预计0.5个月，12月完成。"), St("9.4.4", "9.4", "9.4.4", "资料拟制", "土建部、第三方", "2026/11/30", "12/31", "资料整理（根据图审后的图纸做资料）：关于资料整理，施工单位愿意付款找资料员做资料，目前资料员已找到，土建部已告知行政部需要租户提供相关资料（类型、种类），分包供应商收集前期施工单位资料中；同步租户的资料并根据图审后的图纸做资料，预计12月中下旬完成；（缺5家租户装修单位提供资料及汇宇装修单位资料，请行政部及土建部推进；利旧资料请工程部评估如何处理，请11月底前完成资料收集）"), St("9.4.5", "9.4", "9.4.5", "迎检资料制作", "工程部、土建部、行政部", "2026/12/20", "", "竣工图完成后拟制，预计12月完成。"), St("9.4.6", "9.4", "9.4.6", "质量验收", ta, "2026/12/31", "2027/01/31"), St("9.5", "9", "9.5", "建设工程消防验收备案表", ta, "2026/5/29", "2027/01/31"), St("9.6", "9", "9.6", "消防验收备案材料预审记录表", ta, "2026/6/29", "2027/01/31"), St("9.7", "9", "9.7", "整套消防查验文件", ta, "2026/7/10", "2027/01/31"), St("9.8", "9", "9.8", "组织质监站、规划、国安、消防、档案等一起并验（获取竣工验收备案表）", ta, "2026/8/31", "2027/2/28"), St("10", "", "10", "产权证办理"), St("10-file", "10", "", "获取竣工验收备案表", ta, "2025/9/30", "2027/02/28"), St("10-survey", "10", "", "房屋产权测绘报告", ta, "2025/9/30", "2027/03/31"), St("10-certificate", "10", "", "产权证办理", ta, "2026.01-02", "2027.04-05")];
function r2(e) {
  let t = new Map(),
    a = new Map();
  return e.map(l => {
    let n = (t.get(l.parent) || 0) + 1,
      r = a.get(l.parent),
      u = r ? r + "." + n : String(n);
    return t.set(l.parent, n), a.set(l.id, u), {
      ...l,
      number: u
    };
  });
}
var mA = [{
  id: "acceptance",
  name: "验收项目",
  sourceDate: "11.20",
  rows: r2(yS),
  numbered: !0
}];
function civilHistorySnapshot(value) {
  return {
    text: String(value?.text ?? (typeof value === "string" ? value : "")),
    styles: Array.isArray(value?.styles) ? value.styles : []
  };
}
function civilTreeRows(rows) {
  const byId = new Map(rows.map(row => [row.id, row]));
  const checked = new Set();
  for (const row of rows) {
    const path = new Set();
    let item = row;
    while (item?.parent && !checked.has(item.id)) {
      path.add(item.id);
      const parent = byId.get(item.parent);
      if (!parent || path.has(parent.id)) {
        item.parent = "";
        break;
      }
      item = parent;
    }
    for (const id of path) checked.add(id);
  }
  return rows;
}
function civilNextNumber(rows, parent) {
  const prefix = rows.find(row => row.id === parent)?.number || "";
  const used = new Set(rows.filter(row => row.parent === parent).map(row => row.number));
  let number = 1;
  while (used.has(Ii(prefix, String(number)))) number++;
  return Ii(prefix, String(number));
}
function civilComplete(row) {
  const progress = Bt(row.completion).replace(/%$/, "");
  return ea(Bt(row.status)) || !!progress && Number(progress) === 100;
}
function _c(projects) {
  const list = Array.isArray(projects) ? projects : mA;
  const textFields = ["parent", "number", "title", "department", "owner", "planned", "revised", "status", "completion", "progress"];
  return list.map(project => {
    const rows = civilTreeRows((Array.isArray(project.rows) ? project.rows : []).map(row => {
      const fields = Object.fromEntries(textFields.map(field => [field, String(row[field] ?? "")]));
      const version = Number(row.version);
      const history = Array.isArray(row.progressHistory) ? row.progressHistory.filter(item => item && typeof item === "object").map(item => ({
        ...item,
        before: civilHistorySnapshot(item.before),
        after: civilHistorySnapshot(item.after)
      })) : undefined;
      return {
        ...row,
        ...fields,
        id: String(row.id ?? ""),
        version: Number.isInteger(version) && version >= 0 ? version : 0,
        progressHistory: history
      };
    }));
    if (project.id === "acceptance" && !project.numbered) {
      return {
        ...project,
        numbered: true,
        rows: rows.some(row => row.id === "9" && row.number === "9") ? r2(rows) : rows
      };
    }
    return {
      ...project,
      rows
    };
  });
}
function cA(e, t, a, l = !1) {
  if (typeof e != "string" || e.trim().length > t || l && !e.trim()) throw new Error(a + "请填写有效内容，最多 " + t + " 字");
  return e.trim();
}
function u2(e, t) {
  let a = t + ".";
  return t && e.startsWith(a) ? e.slice(a.length) : e.split(".").at(-1) || "";
}
function Ii(e, t) {
  return e && t ? e + "." + t : t;
}
function SS(e, t, a) {
  if (!t.number) return "";
  let l = e.find(o => o.id === t.parent)?.number || "",
    n = e.find(o => o.id === a)?.number || "",
    r = new Set(e.filter(o => o.id !== t.id && o.parent === a).map(o => o.number)),
    u = Ii(n, u2(t.number, l));
  if (u && !r.has(u)) return u;
  let A = 1;
  for (; r.has(Ii(n, String(A)));) A++;
  return Ii(n, String(A));
}
function gS(e, t, a) {
  if (!a.number || t.number === a.number) return e.map(u => u.id === a.id ? a : u);
  let l = new Map();
  for (let u of e) {
    let A = l.get(u.parent) || [];
    A.push(u), l.set(u.parent, A);
  }
  let n = new Map([[a.id, a]]),
    r = [{
      id: a.id,
      oldPrefix: t.number,
      newPrefix: a.number
    }];
  for (; r.length;) {
    let {
      id: u,
      oldPrefix: A,
      newPrefix: o
    } = r.pop();
    for (let d of l.get(u) || []) {
      if (n.has(d.id)) continue;
      let f = d.number ? Ii(o, u2(d.number, A)) : "";
      n.set(d.id, f === d.number ? d : {
        ...d,
        number: f,
        version: d.version + 1
      }), r.push({
        id: d.id,
        oldPrefix: d.number || A,
        newPrefix: f || o
      });
    }
  }
  return e.map(u => n.get(u.id) || u);
}
function s2(e, t, a = new Date().toISOString()) {
  if (t.type === "project") {
    let A = cA(t.name, 80, "项目名称", !0);
    if (e.some(d => d.name === A)) throw new Error("已有同名项目");
    let o = {
      id: crypto.randomUUID(),
      name: A,
      rows: []
    };
    return {
      projects: [...e, o],
      projectId: o.id,
      record: A,
      before: null,
      after: o
    };
  }
  let l = e.find(A => A.id === t.projectId);
  if (!l) throw new Error("没有找到对应项目");
  if (t.type === "rename") {
    let A = cA(t.name, 80, "项目名称", !0);
    if (e.some(o => o.id !== l.id && o.name === A)) throw new Error("已有同名项目");
    return {
      projects: e.map(o => o.id === l.id ? {
        ...o,
        name: A
      } : o),
      projectId: l.id,
      record: A,
      before: {
        name: l.name
      },
      after: {
        name: A
      }
    };
  }
  if (t.type === "column") {
    const name = cA(t.name, 40, "列名", true);
    const columns = l.columns || [];
    const builtIn = ["序号", "项目分类 / 事项", "负责部门", "负责人", "原预计完成", "调整后预计完成", "状态", "进度反馈", "更新历史"];
    if ([...builtIn, ...columns.map(column => column.name)].some(existing => Hn(existing).toLowerCase() === Hn(name).toLowerCase())) {
      throw new Error("已有同名列");
    }
    const column = {
      id: crypto.randomUUID(),
      name
    };
    return {
      projects: e.map(project => project === l ? {
        ...project,
        columns: [...columns, column]
      } : project),
      projectId: l.id,
      record: l.name + " · 新增列 " + name,
      before: null,
      after: column
    };
  }
  let n = null,
    r;
  if (t.type === "row") {
    let A = cA(t.number, 30, "序号"),
      o = cA(t.title, 300, "事项名称", !0);
    if (t.parent && !l.rows.some(d => d.id === t.parent)) throw new Error("找不到上级事项");
    r = St(crypto.randomUUID(), t.parent, A || civilNextNumber(l.rows, t.parent), o);
  } else {
    if (n = l.rows.find(A => A.id === t.rowId) || null, !n || n.version !== t.version) throw new Error("事项已更新，请重新打开编辑");
    if (t.type === "cell") {
      const column = l.columns?.find(item => item.id === t.columnId);
      if (!column) throw new Error("没有找到对应列");
      const value = cA(t.value, 15000, column.name);
      r = {
        ...n,
        cells: {
          ...n.cells,
          [column.id]: value
        },
        version: n.version + 1
      };
    } else if (t.type === "star" && typeof t.starred == "boolean") r = {
      ...n,
      starred: t.starred,
      version: n.version + 1
    };else if (t.type === "edit" && xS.includes(t.field)) {
      let A = t.field === "progress" ? 15e3 : t.field === "number" ? 30 : 300,
        o = cA(t.value, A, "事项内容", t.field === "title");
      if (t.field === "status" && !pA.some(d => d === o)) throw new Error("请选择有效状态");
      if (t.field === "completion" && o && (!Number.isFinite(Number(o)) || Number(o) < 0 || Number(o) > 100)) throw new Error("完成比例应在 0 到 100 之间");
      if (t.field === "parent" && o && (!l.rows.some(d => d.id === o) || Qc(l.rows, o, n.id))) throw new Error("上级事项不能选自己或自己的子项");
      if (r = {
        ...n,
        [t.field]: o,
        version: n.version + 1
      }, t.field === "parent" && o !== n.parent && (r.number = SS(l.rows, n, o)), Kc(t.field)) {
        let d = t.styles;
        if (d !== void 0) {
          if (t.value.length > A || !Array.isArray(d) || d.length > t.value.length || d.some(f => !f || typeof f != "object")) throw new Error("文字格式无效或内容过长");
          r[t.field] = t.value, r.styles = {
            ...n.styles,
            [t.field]: zu(t.value, d)
          };
        } else o !== n[t.field] && n.styles?.[t.field] && (r.styles = {
          ...n.styles,
          [t.field]: []
        });
      }
      if (t.field === "progress") {
        const describe = row => ({
          text: row.progress || "",
          styles: row.styles?.progress || []
        });
        const before = describe(n),
          after = describe(r);
        if (before.text !== after.text || JSON.stringify(before.styles) !== JSON.stringify(after.styles)) {
          r.progressHistory = [{
            at: a,
            before,
            after,
            label: "本地编辑"
          }, ...(n.progressHistory || [])];
        }
      }
    } else throw new Error("无效的项目操作");
  }
  let u = n ? gS(l.rows, n, r) : [...l.rows, r];
  return {
    projects: e.map(A => A === l ? {
      ...l,
      rows: u
    } : A),
    projectId: l.id,
    record: l.name + " · " + r.title,
    before: n,
    after: r
  };
}
