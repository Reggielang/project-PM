// 事项文本解析、会议关联和去重。
function dS(e) {
  let t = [],
    a = [],
    l = "",
    n = !1;
  for (let r = 0; r < e.length; r++) {
    let u = e[r];
    u === '"' && (n || !l) ? n && e[r + 1] === '"' ? (l += '"', r++) : n = !n : !n && (u === "	" || u === `
`) ? (a.push(l.trim()), l = "", u === `
` && (t.push(a), a = [])) : l += u;
  }
  if (n) throw new Error("表格中有未闭合的引号，请重新复制");
  return a.push(l.trim()), t.push(a), t.filter(r => r.some(Boolean));
}
function Fx(e) {
  let t = e.replace(/^\uFEFF/, "").replace(/\r\n?/g, `
`);
  if (!t.trim()) return [];
  let a = t.includes("	") ? dS(t) : t.split(`
`).map(u => [u.trim()]).filter(u => u[0]),
    l = a[0].map(u => Object.keys(Jx).find(A => Jx[A].includes(u.replace(/\s+/g, "")))),
    n = l.includes("content");
  if (l.filter(u => u === "content").length > 1) {
    let u = a[0].findIndex(A => A.trim() === "事项");
    u >= 0 && (l[u] = "title");
  }
  let r = n ? l : ["content", "owners", "department", "due"];
  return (n ? a.slice(1) : a).map((u, A) => {
    if (!n && u.length > r.length) throw new Error("第 " + (A + 1) + " 行列数超过四列，请加上表头后再粘贴");
    let o = {};
    if (r.forEach((d, f) => {
      d && u[f] && (o[d] = u[f]);
    }), !o.content) throw new Error("第 " + (A + 1) + " 条缺少事项内容");
    return o;
  });
}
function nl(e) {
  return e.meetingId || "legacy:" + JSON.stringify([e.meetingName || "未命名会议", e.meetingDate || ""]);
}
function Zx(e, t, a, l) {
  return (t === null || (l?.project || "") === t) && (a === null || nl(e) === a);
}
function yi(e, t) {
  let a = new Map(e.filter(l => !l.kind || l.kind === Ge).map(l => [l.id, l]));
  for (let l of t) {
    if (l.kind !== Ge) continue;
    let n = nl(l);
    a.has(n) || a.set(n, {
      id: n,
      project: "",
      name: l.meetingName || "未命名会议",
      date: l.meetingDate || "",
      minutes: ""
    });
  }
  return [...a.values()].sort((l, n) => n.date.localeCompare(l.date) || l.name.localeCompare(n.name, "zh-CN"));
}
function Yx(e, t) {
  let a = new Map(t.map(r => [r.id, r])),
    l = e.map(r => {
      let u = a.get(nl(r));
      return {
        task: r,
        theme: u?.name || r.meetingName || "未命名会议",
        date: u?.date || r.meetingDate || ""
      };
    }).sort((r, u) => u.date.localeCompare(r.date)),
    n = new Map();
  for (let {
    theme: r,
    task: u
  } of l) {
    let A = n.get(r) || [];
    A.push(u), n.set(r, A);
  }
  return [...n].map(([r, u]) => ({
    theme: r,
    rows: u
  }));
}
function fS(e) {
  let t = [],
    a = [],
    l = e.replace(/[\s，,]*[（(]?(?:截至|截止|完成时间|预计完成|最迟|于)?\s*(?:\d{4}[年./-]\s*)?\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?[）)]?[。；;，,\s]*$/, "").replace(/[\s，,]*\d{1,2}\s*月(?:底|初|中旬|上旬|下旬)?\s*$/, "").replace(/[。；;\s]+$/, "").trim();
  for (let n of l.split(/[、，,；;\/]|和(?=[\p{Script=Han}]{2,4}$)/u)) {
    let r = n.trim().match(/^(?:(\S+)\s+)?([\p{Script=Han}]{2,4}|[\p{Script=Han}]+·[\p{Script=Han}]+|[A-Za-z]+(?:[ .'-][A-Za-z]+)*)$/u);
    if (!r) continue;
    let [, u, A] = r;
    /待定|待确认|暂无|^无$|^未定$|^不详$|部门$|团队$|小组$|中心$|公司$|研发$|采购$|生产$|^市场$|^工程$|项目组$|^预计|^计划|^[A-Z]{2,5}$/.test(A) || (u && !a.includes(u) && a.push(u), t.includes(A) || t.push(A));
  }
  return {
    owners: t,
    department: a.join("、")
  };
}
function Nc(e) {
  let t = [],
    a = e.replace(/\r\n?/g, `
`).split(`
`).map(u => u.trim()).filter(Boolean),
    l = "",
    n = "";
  for (let u of a) {
    let A = u.replace(/^\s*\*{1,2}|\*{1,2}\s*$/g, "");
    if (/^(?:会议(?:名称|主题|时间|日期|内容|纪要|地点)|参会(?:人|人员)|出席人员|列席人员|主持人|记录人)\s*[:：]/.test(A)) {
      l = "", n = "";
      continue;
    }
    let o = A.match(/^[（(]?(?:责任人|负责人|跟进人|牵头人)\s*[:：]\s*(.+?)[）)]?$/),
      d = A.match(/(?:责任人|负责人|跟进人|牵头人)\s*[:：]\s*(.+?)\s*[）)]?$/),
      f = A.match(/\s*(?:-{2,}|—{1,2})\s*(.+)$/),
      p = A.match(/由\s*([\p{Script=Han}·]{2,8}(?:\s*[、，,]\s*[\p{Script=Han}·]{2,8})*)\s*(?:牵头|负责|落实|跟进)/u),
      c = o?.[1] ?? d?.[1] ?? f?.[1] ?? p?.[1];
    if (/^[一二三四五六七八九十]+、[^。；;]*$/.test(A)) {
      n = c || "", l = "";
      continue;
    }
    let m = c || (/^\d+[、.）)]/.test(A) ? n : ""),
      x = o ? l ? l + `
` + u : "" : u,
      y = o ? !!l : d?.index !== void 0 ? d.index > 0 : f?.index !== void 0 ? f.index > 0 : !!(p || n);
    if (m && x && y) {
      let L = fS(m);
      L.owners.length && t.push({
        content: x,
        ...L
      });
    }
    l = m ? "" : u;
  }
  let r = new Set();
  return t.filter(u => {
    let A = ll(u.content);
    return r.has(A) ? !1 : (r.add(A), !0);
  });
}
function ll(e) {
  return e.normalize("NFKC").replace(/[\s*]+/g, "");
}
function Si(e, t) {
  let a = new Set(t.flatMap(l => [ll(l.content), l.meetingSourceKey]));
  return Nc(e).filter(l => !a.has(ll(l.content)));
}
