// 工作簿解析、导入预览、字段匹配、迁移和导出。
var Ri = e => String(e ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"),
  Pi = e => e.replace(/&#x([a-f\d]+);/gi, (t, a) => String.fromCodePoint(parseInt(a, 16))).replace(/&#(\d+);/g, (t, a) => String.fromCodePoint(+a)).replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, "&");
function wA(e) {
  let t = {};
  for (let a of e.matchAll(/([\w:]+)\s*=\s*["']([^"']*)["']/g)) t[a[1]] = Pi(a[2]);
  return t;
}
function Ua(e, t) {
  return Array.from(e.matchAll(new RegExp("<(?:[\\w]+:)?" + t + "\\b([^>]*?)(?:\\/\\s*>|>([\\s\\S]*?)<\\/(?:[\\w]+:)?" + t + "\\s*>)", "g"))).map(a => ({
    a: wA(a[1]),
    body: a[2] || ""
  }));
}
function C2(e) {
  return Ua(e, "t").map(t => Pi(t.body)).join("");
}
function Ga(e) {
  let t = 0;
  for (let a of e.replace(/\d/g, "")) t = t * 26 + a.charCodeAt(0) - 64;
  return t;
}
function Pn(e) {
  let t = "";
  for (; e > 0; e = Math.floor((e - 1) / 26)) t = String.fromCharCode(65 + (e - 1) % 26) + t;
  return t;
}
function Ba(e) {
  return Uint8Array.from(atob(e), t => t.charCodeAt(0));
}
function Hi(e) {
  let t = "";
  for (let a = 0; a < e.length; a += 16384) t += String.fromCharCode(...e.subarray(a, a + 16384));
  return btoa(t);
}
function mr(e) {
  if (e[0] !== 80 || e[1] !== 75) throw new Error("不是标准xlsx文件，可能被公司加密。请导出可读取的.xlsx底单。");
  let t;
  try {
    t = z2(e, {
      filter: A => A.originalSize < 3e7
    });
  } catch {
    throw new Error("Excel文件损坏或采用不支持的压缩格式");
  }
  let a = t["xl/workbook.xml"];
  if (!a) throw new Error("缺少Excel工作簿结构，请使用.xlsx文件");
  let l = Pu(a),
    n = Ua(Pu(t["xl/_rels/workbook.xml.rels"] || new Uint8Array()), "Relationship"),
    r = Ua(Pu(t["xl/sharedStrings.xml"] || new Uint8Array()), "si").map(A => C2(A.body)),
    u = [];
  for (let A of Ua(l, "sheet")) {
    let o = n.find(x => x.a.Id === A.a["r:id"]);
    if (!o) continue;
    let d = o.a.Target,
      f = d.startsWith("/") ? d.slice(1) : "xl/" + d.replace(/^\.\//, "");
    if (!t[f]) continue;
    let p = Pu(t[f]),
      c = [];
    for (let x of Ua(p, "row")) {
      let y = [];
      for (let L of Ua(x.body, "c")) {
        let v = Ga(L.a.r || "A") - 1,
          h = Ua(L.body, "v")[0]?.body ?? "";
        y[v] = L.a.t === "s" ? r[+h] ?? "" : L.a.t === "inlineStr" ? C2(L.body) : L.a.t === "b" ? h === "1" ? "是" : "否" : L.a.t === "str" ? Pi(h) : L.a.t === "e" ? "" : h !== "" && Number.isFinite(+h) ? +h : Pi(h);
      }
      c.push({
        row: +x.a.r || c.length + 1,
        values: y
      });
    }
    let m = Ua(p, "mergeCell").map(x => x.a.ref);
    u.push({
      name: A.a.name,
      path: f,
      rows: c,
      merges: m,
      xml: p
    });
  }
  if (!u.length) throw new Error("Excel中没有可读取的数据表");
  return {
    entries: t,
    sheets: u,
    date1904: Ua(l, "workbookPr")[0]?.a.date1904 === "1"
  };
}
function Hu(e) {
  let t = new Map(e.rows.map(a => [a.row, [...a.values]]));
  for (let a of e.merges) {
    let [l, n] = a.split(":");
    if (!n) continue;
    let r = Ga(l) - 1,
      u = Ga(n) - 1,
      A = +(l.match(/\d+/)?.[0] || 0),
      o = +(n.match(/\d+/)?.[0] || 0),
      d = t.get(A)?.[r] ?? "";
    if (!((o - A + 1) * (u - r + 1) > 1e4)) for (let f = A; f <= o; f++) {
      let p = t.get(f) || [];
      for (let c = r; c <= u; c++) (p[c] == null || p[c] === "") && (p[c] = d);
      t.set(f, p);
    }
  }
  return [...t].map(([a, l]) => ({
    row: a,
    values: l
  })).sort((a, l) => a.row - l.row);
}
function E2(e, t, a, l) {
  let n = {};
  for (let p of Ua(t.xml, "row")) for (let c of Ua(p.body, "c")) c.a.s && (n[c.a.r] = c.a.s);
  let r = a.find(p => p.row > l)?.row || l + 1,
    u = a.map(p => '<row r="' + p.row + '">' + p.values.map((c, m) => {
      if (c == null) return "";
      let x = Pn(m + 1) + p.row,
        y = n[x] || n[Pn(m + 1) + r],
        L = ' r="' + x + '"' + (y ? ' s="' + y + '"' : "");
      return typeof c == "number" && Number.isFinite(c) ? "<c" + L + "><v>" + c + "</v></c>" : "<c" + L + ' t="inlineStr"><is><t xml:space="preserve">' + Ri(c) + "</t></is></c>";
    }).join("") + "</row>").join(""),
    A = t.xml.replace(/<(?:\w+:)?sheetData\b[^>]*>[\s\S]*?<\/(?:\w+:)?sheetData>/, "<sheetData>" + u + "</sheetData>"),
    o = Math.max(...a.map(p => p.values.length), 1),
    d = Math.max(...a.map(p => p.row), 1);
  A = A.replace(/<(?:\w+:)?dimension\b[^>]*\/?\s*>/, '<dimension ref="A1:' + Pn(o) + d + '"/>');
  let f = t.merges.filter(p => +(p.split(":").at(-1)?.match(/\d+/)?.[0] || 0) <= l);
  A = R2(A, f), e.entries[t.path] = gA(A);
}
function Xi(e) {
  return k2(e.entries, {
    level: 6
  });
}
function R2(e, t) {
  return e.replace(/<((?:\w+:)?)mergeCells\b[^>]*>[\s\S]*?<\/(?:\w+:)?mergeCells>/, (a, l) => t.length ? "<" + l + 'mergeCells count="' + t.length + '">' + t.map(n => "<" + l + 'mergeCell ref="' + Ri(n) + '"/>').join("") + "</" + l + "mergeCells>" : "");
}
function P2(e, t, a, l = []) {
  let n = new Map();
  for (let [A, o] of Object.entries(a)) {
    let d = A.match(/^[A-Z]+([1-9][0-9]*)$/)?.[1];
    if (!d) throw new Error("无效的单元格位置");
    n.has(d) || n.set(d, new Map()), n.get(d).set(A, o);
  }
  let r = t.xml.replace(/(<(?:\w+:)?row\b[^>]*?)(?:\/\s*>|>([\s\S]*?)<\/(?:\w+:)?row\s*>)/g, (A, o, d) => {
    let f = wA(o).r,
      p = n.get(f);
    if (!p) return A;
    n.delete(f);
    let c = (d || "").replace(/<(?:\w+:)?c\b([^>]*?)(?:\/\s*>|>[\s\S]*?<\/(?:\w+:)?c\s*>)/g, (L, v) => {
        let h = wA(v).r;
        if (!p.has(h)) return L;
        let S = p.get(h);
        return p.delete(h), "<c" + v.replace(/\s+t\s*=\s*(?:"[^"]*"|'[^']*')/g, "") + ' t="inlineStr"><is><t xml:space="preserve">' + Ri(S) + "</t></is></c>";
      }),
      m = [...p].sort(([L], [v]) => Ga(L) - Ga(v)).map(([L, v]) => '<c r="' + L + '" t="inlineStr"><is><t xml:space="preserve">' + Ri(v) + "</t></is></c>").join("");
    if (!m) return o + ">" + c + "</row>";
    let x = [...(c + m).matchAll(/<(?:\w+:)?c\b([^>]*?)(?:\/\s*>|>[\s\S]*?<\/(?:\w+:)?c\s*>)/g)].sort((L, v) => Ga(wA(L[1]).r) - Ga(wA(v[1]).r)).map(L => L[0]).join(""),
      y = c.replace(/<(?:\w+:)?c\b[^>]*?(?:\/\s*>|>[\s\S]*?<\/(?:\w+:)?c\s*>)/g, "");
    return o + ">" + x + y + "</row>";
  });
  if (n.size) throw new Error("有编辑行未在 Excel 底单中找到");
  let u = new Set(l);
  e.entries[t.path] = gA(u.size ? R2(r, t.merges.filter(A => !u.has(A))) : r);
}
var Ti = e => JSON.parse(JSON.stringify(e)),
  hp = ["年度目标明细底单", "研发优先顺序表", "年度计划偏离分析与措施", "一所研发月例会任务项", "生产月例会任务项", "日常事项跟进", "泽宇工程建设进度表"],
  Hn = e => String(e ?? "").replace(/\s+/g, "").replace(/（/g, "(").replace(/）/g, ")"),
  Bt = e => e == null ? "" : String(e).trim(),
  Mi = e => [...new Set(Bt(e).replace(/\([^)]*\)|（[^）]*）/g, "").replace(/@/g, "").split(/[、,，;；\n/]+/).map(t => t.trim()).filter(t => t && !["N/A", "NA", "/", "—"].includes(t)))];
function Nl(e, t = !1) {
  if ((typeof e == "number" || /^[4-5]\d{4}$/.test(Bt(e))) && +e > 3e4 && +e < 7e4) return new Date(Date.UTC(t ? 1904 : 1899, t ? 0 : 11, t ? 1 : 30) + Math.floor(+e) * 864e5).toISOString().slice(0, 10);
  let a = Bt(e).match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]00:00:00(?:\.000Z)?)?$/);
  if (!a) return "";
  let l = new Date(Date.UTC(+a[1], +a[2] - 1, +a[3]));
  return l.getUTCFullYear() === +a[1] && l.getUTCMonth() + 1 === +a[2] && l.getUTCDate() === +a[3] ? l.toISOString().slice(0, 10) : "";
}
var FS = {
  1: ["质量部、原料药生产部", "结合蔡刚、陈伟东在会议底单中的职责补充"],
  2: ["技术服务部、原料药生产部", "事项明确要求PRD和TE梳理，结合段迪、陈伟东职责补充"],
  3: ["QC、采购与成本优化部", "事项明确要求QC和采购部复核"],
  4: ["国际注册部", "结合严建军在会议底单中的国际注册职责补充"],
  5: ["采购与成本优化部", "按检测设备采购事项及责任人相关采购职责建议补充"],
  6: ["注册部门（具体归属待确认）", "事项为参比进口批件办理，未提供胡佳的具体部门"],
  7: ["采购与成本优化部", "按欧洲参比采购事项建议补充"],
  8: ["药物研究院、采购与成本优化部", "按研发包材代码及送样事项建议补充，具体分工需复核"],
  9: ["制剂生产部（包装车间）", "按激光打印设备采购及包装车间事项建议补充"],
  10: ["药物研究院", "结合吴明蓉在会议底单中的职责补充"],
  11: ["国际注册部", "结合严建军在会议底单中的职责补充"],
  12: ["生产基地", "事项由任永春牵头分析车间盈亏"],
  13: ["财务部、经营管理部", "事项已明确财务和经管部共同分析"],
  14: ["生产基地", "事项明确由任永春牵头梳理PV设备问题"],
  15: ["生产基地、质量部、技术服务部", "按列明责任人及会议底单职责建议补充"],
  16: ["技术服务部", "结合段迪在会议底单中的职责补充"],
  17: ["采购与成本优化部、仓储物流部", "按危险品发运及手册梳理事项建议补充，牵头归属需复核"]
};
function Xu(e) {
  e.trash = e.trash || [], e.sources = e.sources?.length ? e.sources : Ti(m2), e.meta = e.meta || {}, e.meta.revision = e.meta.revision || 0;
  for (let t of [...(e.tasks || []), ...e.trash.filter(a => a.kind === "tasks").map(a => a.record)]) if (o2(t), al.includes(t.priority) || (t.priority = ""), t.kind !== "日常事项" && t.state === "已关闭" && (t.state = "已完成"), !t.department && t.departmentBasis !== "手工填写" && t.kind === "生产月例会" && String(t.number) === "29" && t.content.includes("APS") && (t.department = "IT部、生产基地", t.departmentBasis = "事项涉及APS与市场计划接口，结合同类APS会议记录建议补充", t.departmentInferred = !0), !t.department && t.departmentBasis !== "手工填写" && t.kind === "日常事项" && hA.tasks.some(a => a.kind === "日常事项" && String(a.number) === String(t.number) && a.content === t.content)) {
    let a = FS[t.number];
    a && (t.department = a[0], t.departmentBasis = a[1], t.departmentInferred = !0);
  }
  for (let t of e.engineering || []) if (!t.department && t.departmentBasis !== "手工填写") {
    let a = t.owners || [];
    t.department = a.includes("包月才") ? "内江工程部" : a.some(l => ["黄俊璋", "邹辉", "温吴霞", "宋镇江"].includes(l)) ? "土建工程部" : a.includes("陶伟") ? "原料药生产部（具体归属待确认）" : "工程相关部门（待补充）", t.departmentInferred = !0, t.departmentBasis = "根据工程事项内容及已提供会议底单的责任人职责建议补充，可手工修改";
  }
  return e;
}
function H2(e, t) {
  let a = Hu(e),
    l = t === 1 ? ["年度目标", "项目代码"] : t === 3 ? ["项目代码", "延迟原因"] : t === 4 || t === 5 ? ["事项具体内容", "责任人"] : t === 6 ? ["跟进内容", "责任人"] : t === 7 && /验收/.test(e.name) ? ["事项", "责任人"] : ["具体内容", "责任人"],
    n = a.find(A => l.every(o => A.values.some(d => Hn(d).includes(o))));
  if (!n) return null;
  let r = n.values.map(Bt);
  return {
    rows: a,
    h: n,
    cols: r,
    idx: (A, o = -1) => {
      let d = r.findIndex(f => A.some(p => Hn(f) === Hn(p)));
      return d >= 0 ? d : o;
    }
  };
}
function mp(e) {
  let t = mr(Ba(e.base64)),
    a = [];
  for (let l of t.sheets) if (!/历史|市场/.test(l.name)) for (let n of Hu(l)) {
    let [r, u, A] = n.values;
    if (!/^\d+$/.test(Bt(r)) || !Bt(u)) continue;
    let o = Bt(u),
      d = /[（(]/.test(o) ? o.match(/[A-Z]{2,}[A-Z0-9]*(?:-[A-Z0-9]+)*/g) || [] : [o];
    for (let f of d) a.push({
      code: f,
      rank: +r,
      group: l.name.trim(),
      name: Bt(A)
    });
  }
  return a;
}
function X2(e, t) {
  let a = t.filter(l => l.code === e);
  return a.length === 1 ? {
    rank: a[0].rank,
    group: a[0].group,
    match: "项目代码精确匹配"
  } : {
    rank: null,
    group: "",
    candidates: a,
    match: a.length ? "存在多个排序，请确认" : "未匹配，请补充"
  };
}
function xp(e) {
  let t = new Map((e.projects || []).map(a => [a.code, a]));
  e.projects = Array.from(new Set(e.goals.map(a => a.code))).map(a => {
    let l = e.goals.filter(r => r.code === a),
      n = l[0];
    return {
      ...(t.get(a) || {}),
      id: a,
      code: a,
      name: n.name,
      names: [...new Set(l.map(r => r.name))],
      category: n.category,
      subtype: n.subtype,
      department: [...new Set(l.map(r => r.department).filter(Boolean))].join("、"),
      owners: [...new Set(l.flatMap(r => r.owners))],
      priority: n.priority,
      version: t.get(a)?.version || 0
    };
  });
}
function ZS(e, t, a, l) {
  let n = mr(t),
    r = [];
  for (let u of n.sheets) {
    let A = H2(u, e);
    if (!A) continue;
    let {
      idx: o,
      h: d,
      cols: f
    } = A;
    for (let p of A.rows.filter(c => c.row > d.row)) {
      let c = p.values,
        m = (b, I = -1) => c[o(b, I)],
        x = (b, I = -1) => Bt(m(b, I)),
        y = (b, I = -1) => Nl(m(b, I), n.date1904),
        L = (b, I = -1) => y(b, I) || x(b, I),
        v = {
          file: a,
          sheet: u.name,
          row: p.row,
          index: e
        },
        h = x(["系统记录ID"]),
        S = {
          _sourceValues: c,
          source: v,
          _importId: h
        },
        w = b => ({
          ...b,
          originalDue: y(["首次计划完成日期"]) || void 0,
          originalPlanStart: y(["首次计划开始日期"]) || void 0,
          planChanges: (() => {
            try {
              let I = JSON.parse(x(["计划变更记录"]) || "null");
              return Array.isArray(I) ? I : void 0;
            } catch {
              return;
            }
          })(),
          forecast: y(["最新预计完成日期", "在线预计完成日期"]),
          notes: x(["备注", "在线备注"], e === 6 ? 6 : e === 3 ? 4 : e === 7 ? 9 : -1),
          ...S
        }),
        k,
        E;
      if (e === 1) {
        if (!x(["项目代码"], 1) || !x(["年度目标"], 5)) continue;
        E = "goals";
        let b = x(["项目代码"], 1);
        k = {
          code: b,
          name: x(["项目名称"], 2),
          category: x(["项目大类"], 3),
          subtype: x(["项目子类"], 4),
          title: x(["年度目标"], 5),
          planStart: y(["计划完成(最早)"], 6),
          due: y(["计划完成(最晚)"], 7) || y(["计划完成(最早)"], 6),
          dueRaw: L(["计划完成(最晚)"], 7) || L(["计划完成(最早)"], 6),
          actual: y(["实际完成"], 8),
          sourceStatus: x(["状态"], 10),
          sourceOnTime: x(["是否按期完成"], 9),
          kpi: x(["KPI分组"], 11),
          department: x(["牵头科室"], 12),
          owners: Mi(m(["责任人"], 13)),
          priority: X2(b, l),
          update: x(["在线进度反馈"])
        };
      } else if (e === 4 || e === 5) {
        if (!x(["事项具体内容"], 5)) continue;
        E = "tasks";
        let b = m(["完成进度"], 10),
          I = x(["当前任务状态", "当前状态"], 9),
          O = x(["是否纳入绩效考核", "是否纳入绩效考核（纳入绩效考核的事项一般为重要紧急的工作或久推无进展的工作，其余视情况而定。）"], e === 5 ? 16 : 12);
        e === 5 && !O && ["是", "否"].includes(Bt(c[12])) && (O = Bt(c[12]));
        let g = e === 5 ? f.map((R, N) => ({
          label: R.match(/\d{4}[.\/]\d{2}[.\/]\d{2}/)?.[0]?.replaceAll("/", ".") || R,
          content: Bt(c[N])
        })).filter((R, N) => N >= 12 && /进度详情/.test(f[N]) && R.content && !["是", "否"].includes(R.content)) : [];
        k = {
          kind: e === 4 ? "研发月例会" : "生产月例会",
          number: x(["序号"], 0),
          year: x(["年份"], 1),
          month: x(["月份"], 2),
          priority: x(["重要级别数字越小级别越高"], 3),
          title: x(["事项"], 4),
          content: x(["事项具体内容"], 5),
          department: x(["责任部门"], 6),
          owners: Mi(m(["责任人"], 7)),
          due: y(["预计完成时间"], 8),
          dueRaw: L(["预计完成时间"], 8),
          state: I ? /关/.test(I) ? "已完成" : I === "开放" ? "进行中" : I : void 0,
          sourceState: I,
          progress: typeof b == "number" ? Math.max(0, Math.min(100, b <= 1 ? b * 100 : b)) : null,
          update: x([f[11]], 11),
          assessment: O,
          history: g
        };
      } else if (e === 6) {
        if (!x(["跟进内容", "事项"], 1)) continue;
        E = "tasks", k = {
          kind: "日常事项",
          priority: x(["重要级别"]),
          number: x(["序号"], 0),
          title: x(["事项分类"]) || "日常事项",
          content: x(["跟进内容", "事项"], 1),
          owners: Mi(m(["责任人"], 2)),
          informationSource: x(["信息来源", "来源"], 3),
          assessment: x(["是否加入绩效考核", "是否纳入绩效考核"], 4),
          update: x(["完成情况", "进度详情"], 5),
          department: x(["责任部门"]),
          departmentInferred: x(["责任部门"]) ? x(["责任部门待复核"]) === "是" : void 0,
          departmentBasis: x(["责任部门"]) ? x(["责任部门补充依据"]) || "底单提供" : void 0,
          due: y(["预计完成时间", "原计划完成日期"]),
          dueRaw: L(["预计完成时间", "原计划完成日期"]),
          state: x(["当前状态"]) || void 0,
          progress: x(["完成进度"]) === "" ? null : Math.max(0, Math.min(100, +(m(["完成进度"]) || 0) <= 1 ? +(m(["完成进度"]) || 0) * 100 : +m(["完成进度"])))
        };
      } else if (e === 3) {
        if (!x(["项目代码"], 2)) continue;
        E = "deviations", k = {
          code: x(["项目代码"], 2),
          category: x(["类型"], 1),
          original: x(["完成时间"], 3),
          adjusted: x(["纠偏"], 8),
          delay: x(["延迟时间"], 9),
          reason: x(["延迟原因"], 10),
          cause: x(["原因大类"], 13),
          measures: Bt(c[14]),
          siteMeasures: Bt(c[15])
        };
      } else if (e === 7) {
        let b = /验收/.test(u.name),
          I = x(b ? ["事项"] : ["具体内容"], b ? 3 : 6);
        if (!I) continue;
        E = "engineering", k = {
          department: x(["责任部门"]),
          departmentInferred: x(["责任部门待复核"]) === "是",
          departmentBasis: x(["责任部门补充依据"]),
          kind: b ? "土建验收计划" : "泽宇工程建设进度表",
          region: x(b ? ["位置"] : ["区域"], b ? 0 : 1),
          code: b ? "" : x(["对应项目"], 2),
          title: I,
          detail: x(b ? ["完成方式"] : ["项目详情"], b ? 4 : 3),
          owners: Mi(m(["责任人"], b ? 7 : 4)),
          due: y(b ? ["预计完成时间"] : ["最新计划完成时间"], b ? 8 : 5),
          dueRaw: L(b ? ["预计完成时间"] : ["最新计划完成时间"], b ? 8 : 5),
          update: Bt(c[b ? 5 : 7]),
          risk: x(["瓶颈/前置项", "瓶颈问题"], b ? 6 : 8),
          priority: x(b ? ["序号"] : ["车间优先顺序"], b ? 1 : 0),
          state: x(["当前状态"]) || void 0
        };
      } else continue;
      r.push({
        kind: E,
        r: w(k)
      });
    }
  }
  if (!r.length) throw new Error("没有识别到该底单的数据行。请确认选择了正确的附件，且原表表头仍保留。");
  return r;
}
function qi(e, t) {
  return t === "goals" ? e.code + "|" + Hn(e.title) : t === "tasks" ? e.kind + "|" + (e.number ? "#" + e.number : Hn(e.content)) : t === "deviations" ? e.code : e.kind + "|" + e.region + "|" + Hn(e.title);
}
var vp = (e, t) => e.source?.index === t || new RegExp("附件" + t + "[.．]").test(e.source?.file || "");
function M2(e, t, a, l, n = !1) {
  if (a.length > 5 * 1024 * 1024) throw new Error("本地版单份底单上限为5MB，请拆分过大的附件。");
  let r = l.match(/^附件([1-7])[.．]/);
  if (r && +r[1] !== t) throw new Error("选择的是附件" + r[1] + "，请在对应底单行导入。");
  let u = Xu(Ti(e)),
    A = Ti(u),
    o = u.meta.revision,
    d = {
      index: t,
      name: l,
      base64: Hi(a),
      importedAt: new Date().toISOString(),
      kind: "用户导入"
    };
  A.sources = A.sources.map(m => m.index === t ? d : m);
  let f = {
      added: 0,
      updated: 0,
      unchanged: 0,
      priorityAffected: 0,
      skippedDeleted: 0
    },
    p = [],
    c = [];
  if (t === 2) {
    let m = mp(d);
    if (!m.length) throw new Error("优先顺序表未识别到“排序＋项目代码”，请保留原表工作表及列结构。");
    for (let L of A.goals) {
      let v = JSON.stringify(L.priority);
      L.priority = X2(L.code, m), v !== JSON.stringify(L.priority) && f.priorityAffected++;
    }
    let x = mp(u.sources.find(L => L.index === 2)),
      y = new Set();
    for (let L of m) {
      let v = x.findIndex((h, S) => !y.has(S) && h.code === L.code && h.group === L.group);
      v < 0 ? f.added++ : (y.add(v), JSON.stringify(x[v]) === JSON.stringify(L) ? f.unchanged++ : f.updated++);
    }
  } else {
    let m = mp(A.sources.find(L => L.index === 2)),
      x = ZS(t, a, l, m),
      y = new Set();
    for (let {
      kind: L,
      r: v
    } of x) {
      if (L === "tasks" && (A.trash || []).some(E => E.kind === "tasks" && (v._importId ? E.record.id === v._importId : vp(E.record, t) && qi(E.record, L) === qi(v, L)))) {
        f.skippedDeleted++;
        continue;
      }
      let h = A[L],
        S = h.filter(E => vp(E, t) && !y.has(E.id)),
        w = v._importId ? S.find(E => E.id === v._importId) : void 0;
      if (!w && !v._importId) {
        let E = S.filter(b => qi(b, L) === qi(v, L));
        if (E.length > 1) throw new Error("底单存在重复识别项：" + (v.code || v.number || v.title) + "。请使用导出的含“系统记录ID”的底单再导入。");
        w = E[0];
      }
      if (v._importId && !w && h.some(E => E.id === v._importId)) throw new Error("系统记录ID与底单来源不一致，请检查：" + v._importId);
      let k = {};
      for (let [E, b] of Object.entries(v)) E === "_importId" || b === void 0 || !n && (b === "" || b === null || Array.isArray(b) && !b.length) && w || (k[E] = b);
      if (w) {
        k.department && k.department !== w.department && (k.departmentInferred = !1, k.departmentBasis = "底单提供"), y.add(w.id);
        let E = {
            ...w
          },
          b = {
            ...w,
            ...k
          },
          I = Object.keys(k).filter(g => !["source", "_sourceValues"].includes(g) && JSON.stringify(E[g]) !== JSON.stringify(b[g])),
          O = {
            ...b,
            version: (w.version || 0) + (I.length ? 1 : 0)
          };
        L === "tasks" && I.length && wi(w, O, d.importedAt, void 0, "底单导入"), h[h.indexOf(w)] = O, I.length ? (f.updated++, p.push({
          label: v.code || v.content?.slice(0, 50) || v.title,
          fields: I.join("、"),
          before: E,
          after: O
        }), c.push({
          kind: L,
          before: E,
          after: O
        })) : f.unchanged++;
      } else {
        let E = v._importId || "imp-" + t + "-" + crypto.randomUUID(),
          b = {
            history: [],
            notes: "",
            progress: null,
            state: v.update ? "进行中" : "待反馈",
            ...k,
            id: E,
            version: 0
          };
        h.push(b), y.add(E), f.added++, p.push({
          label: v.code || v.content?.slice(0, 50) || v.title,
          fields: "新增记录"
        });
      }
    }
  }
  return Xu(A), xp(A), A.meta.revision = o + 1, {
    n: t,
    name: l,
    overwriteEmpty: n,
    oldRevision: o,
    next: A,
    stats: f,
    samples: p.slice(0, 12),
    changes: c
  };
}
function YS(e, t) {
  return (a, l, n = [], r = -1) => {
    let u = e.findIndex(A => [a, ...n].some(o => Hn(o) === Hn(A)));
    u < 0 && r >= 0 && r < e.length && (u = r), u < 0 && (u = e.length, e.push(a)), t[u] = l ?? "";
  };
}
function q2(e, t) {
  let a = Xu(Ti(e)),
    l = a.sources.find(r => r.index === t),
    n = mr(Ba(l.base64));
  if (t === 2) return {
    bytes: Ba(l.base64),
    name: "附件2.研发优先顺序表.xlsx"
  };
  for (let r of n.sheets) {
    let u = H2(r, t);
    if (!u) continue;
    let A = [...u.cols],
      o = u.h.row,
      d = t === 1 ? a.goals : t === 3 ? a.deviations : t === 4 || t === 5 || t === 6 ? a.tasks : a.engineering;
    d = d.filter(c => vp(c, t) && (t !== 7 || c.kind === (/验收/.test(r.name) ? "土建验收计划" : "泽宇工程建设进度表"))).sort((c, m) => (c.source?.row ?? 99999) - (m.source?.row ?? 99999));
    let f = d.map((c, m) => {
        let x = [...(c._sourceValues || u.rows.find(L => L.row === c.source?.row)?.values || [])],
          y = YS(A, x);
        if (t === 1 && (y("优先顺序", c.priority?.rank ?? "", [], 0), y("优先顺序分组", c.priority?.group), y("优先顺序说明", c.priority?.match), [["项目代码", c.code, 1], ["项目名称", c.name, 2], ["项目大类", c.category, 3], ["项目子类", c.subtype, 4], ["年度目标", c.title, 5], ["计划完成(最早)", c.planStart, 6], ["计划完成(最晚)", c.dueRaw, 7], ["实际完成", c.actual, 8], ["状态", c.sourceStatus, 10], ["KPI分组", c.kpi, 11], ["牵头科室", c.department, 12], ["责任人", c.owners.join("、"), 13]].forEach(([L, v, h]) => y(String(L), v, [], Number(h))), y("在线进度反馈", c.update)), (t === 4 || t === 5) && (y("序号", c.number, [], 0), y("年份", c.year, [], 1), y("月份", c.month, [], 2), y(A[3] || "重要级别", c.priority, [], 3), y("事项", c.title, [], 4), y("事项具体内容", c.content, [], 5), y("责任部门", c.department, [], 6), y("责任人", c.owners.join("、"), [], 7), y("预计完成时间", c.dueRaw, [], 8), y("当前任务状态", c.state, [], 9), y("完成进度", c.progress == null ? "" : c.progress / 100, [], 10), y(A[11] || "进度详情", c.update, [], 11), y("是否纳入绩效考核", c.assessment, [], t === 4 ? 12 : 16)), t === 6 && (y("事项分类", c.title), y("重要级别", c.priority), y("序号", c.number, [], 0), y("跟进内容", c.content, [], 1), y("责任人", c.owners.join("、"), [], 2), y("信息来源", c.informationSource, [], 3), y("是否纳入绩效考核", c.assessment, ["是否加入绩效考核"], 4), y("完成情况", c.update, [], 5), y("备注", c.notes, [], 6), y("责任部门", c.department), y("责任部门补充依据", c.departmentBasis), y("责任部门待复核", c.departmentInferred ? "是" : "否"), y("预计完成时间", c.dueRaw), y("当前状态", c.state), y("完成进度", c.progress == null ? "" : c.progress / 100)), t === 3 && (y("项目代码", c.code, [], 2), y("类型", c.category, [], 1), y("完成时间", c.original, [], 3), y("备注", c.notes, [], 4), y("纠偏", c.adjusted, [], 8), y("延迟时间", c.delay, [], 9), y("延迟原因", c.reason, [], 10), y("原因大类", c.cause, [], 13), y(A[14] || "研发措施", c.measures, [], 14), y("内江基地措施", c.siteMeasures, [], 15)), t === 7) {
          y("责任部门待复核", c.departmentInferred ? "是" : "否"), y("责任部门", c.department), y("责任部门补充依据", c.departmentBasis);
          let L = /验收/.test(r.name);
          y(L ? "位置" : "区域", c.region, [], L ? 0 : 1), L || y("对应项目", c.code, [], 2), y(L ? "事项" : "具体内容", c.title, [], L ? 3 : 6), y(L ? "完成方式" : "项目详情", c.detail, [], L ? 4 : 3), y("责任人", c.owners.join("、"), [], L ? 7 : 4), y(L ? "预计完成时间" : "最新计划完成时间", c.dueRaw, [], L ? 8 : 5), y(A[L ? 5 : 7] || "进度详情", c.update, [], L ? 5 : 7), y(L ? "瓶颈/前置项" : "瓶颈问题", c.risk, [], L ? 6 : 8), y("备注", c.notes, [], 9), y("当前状态", c.state);
        }
        return y("备注", c.notes, ["在线备注"]), y("首次计划完成日期", c.originalDue), y("首次计划开始日期", c.originalPlanStart), y("计划变更记录", c.planChanges?.length ? JSON.stringify(c.planChanges) : ""), y("系统记录ID", c.id), y("最新预计完成日期", c.forecast), {
          row: o + 1 + m,
          values: x
        };
      }),
      p = [...r.rows.filter(c => c.row < o), {
        row: o,
        values: A
      }, ...f];
    E2(n, r, p, o);
  }
  return {
    bytes: Xi(n),
    name: "附件" + t + "." + hp[t - 1] + ".xlsx"
  };
}
