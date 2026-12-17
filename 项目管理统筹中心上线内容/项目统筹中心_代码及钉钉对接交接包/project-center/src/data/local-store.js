// 本地数据访问入口 Cp、读写 zp / ya、JSON 恢复 l3 及底单写入 n3。
var t3 = "huiyu-pmo-offline-v1",
  Vu = e => JSON.parse(JSON.stringify(e)),
  Ni = null;
function a3() {
  return {
    ...Vu(hA),
    role: "admin",
    logs: [],
    shares: [],
    trash: [],
    ...Object.fromEntries(["projects", "goals", "tasks", "engineering", "deviations"].map(e => [e, hA[e].map(t => ({
      ...t,
      version: 0
    }))]))
  };
}
function zp() {
  try {
    let e = localStorage.getItem(t3);
    if (e) return Op(Xu(JSON.parse(e)));
  } catch {}
  return Ni || (Ni = a3()), Op(Xu(Ni));
}
function $2(e, t) {
  if (t === void 0) return [];
  if (!Array.isArray(t) || t.length > e.length || t.some(a => !a || typeof a != "object")) throw new Error("文字格式不正确");
  return zu(e, t);
}
function ya(e) {
  try {
    localStorage.setItem(t3, JSON.stringify(e)), Ni = e;
  } catch {
    throw new Error("浏览器未允许保存，或本地存储空间不足；本次更新未写入。请先导出备份并检查浏览器设置。");
  }
}
async function Cp(e, t, a = "") {
  let l = zp();
  if (e === "data") {
    if (a.startsWith("preview:")) {
      let n = JSON.parse(a.slice(8));
      return {
        ...Vu(l),
        role: "participant",
        owner: n.owner,
        scope: n.scope,
        projects: [],
        goals: [],
        engineering: [],
        deviations: [],
        logs: [],
        shares: [],
        trash: [],
        sources: [],
        progressBooks: {},
        progressEdits: {},
        progressVersions: {},
        phase3Followup: {},
        engineeringFollowup: {},
        buildingReports: void 0,
        civilProjects: [],
        projectMeetings: [],
        meetingCellMerges: [],
        launchBook: void 0,
        launchEdits: void 0,
        tasks: l.tasks.filter(r => r.owners.includes(n.owner) && (n.scope === "全部事项" || r.kind === n.scope))
      };
    }
    return {
      ...Vu(l),
      civilProjects: Vu(_c(l.civilProjects ?? mA)),
      role: "admin",
      shares: []
    };
  }
  if (e === "save-meeting-cell-merge") {
    if (a) throw new Error("请返回管理视图");
    let {
      action: n,
      range: r
    } = t;
    if (!r || !Array.isArray(r.rows)) throw new Error("未找到所选单元格");
    let u = l.meetingCellMerges || [];
    if (n === "unmerge") l.meetingCellMerges = u.filter(A => !f2(A, r));else if (n === "merge") {
      let A = new Set(l.tasks.filter(o => o.kind !== "日常事项").map(o => o.id));
      if (!r.rows.length || new Set(r.rows).size !== r.rows.length || r.rows.some(o => !A.has(o)) || !Number.isInteger(r.first) || !Number.isInteger(r.last) || r.first < 0 || r.last >= 10 || r.first > r.last || r.rows.length === 1 && r.first === r.last) throw new Error("请选中至少两个相邻单元格");
      if (u.some(o => ki(o, r))) throw new Error("选区包含已合并的单元格，请先取消原合并");
      l.meetingCellMerges = [...u, r];
    } else throw new Error("请选择合并或取消合并");
    return l.meta.revision++, ya(l), {
      ok: !0
    };
  }
  if (e === "edit-launch-cell") {
    if (a) throw new Error("请返回管理视图");
    const book = l.launchBook || launchInitialBook;
    if (t?.base64 !== book.base64) throw new Error("清单已更新，请重新打开该项目再编辑");
    const sheet = launchReadWorkbook(Ba(book.base64)).find(item => item.name === t.sheet);
    const head = sheet?.rows.find(item => item.number === t.header);
    const record = sheet?.rows.find(item => item.number === t.row);
    if (!record || !head || !record.cells.some(cell => cell?.text) || t.row <= t.header || !launchSheetView(sheet, t.header, -1).columns.some(col => col.index === t.col)) {
      throw new Error("没有找到该单元格，请刷新后重试");
    }
    const patch = {};
    if (Object.hasOwn(t, "text")) {
      if (typeof t.text !== "string" || t.text.length > 32767) throw new Error("请输入不超过 32767 字的内容");
      patch.text = t.text.replace(/\r\n?/g, "\n");
      const label = head.cells[t.col]?.text;
      if ((launchIsMarketColumn(label) || launchIsPreparationColumn(label)) && !["", "是", "否"].includes(patch.text)) {
        throw new Error(label + "请选择是、否或未填写");
      }
    }
    if (Object.hasOwn(t, "fill")) {
      if (!launchFillOptions.some(([id]) => id === t.fill)) throw new Error("请选择有效的填充颜色");
      patch.fill = t.fill;
    }
    if (!Object.keys(patch).length) throw new Error("没有需要保存的修改");
    const sheetEdits = l.launchEdits && Object.hasOwn(l.launchEdits, t.sheet) ? l.launchEdits[t.sheet] : {};
    const address = Pn(t.col + 1) + t.row;
    const previous = sheetEdits[address] || {};
    const next = {
      ...previous,
      ...patch
    };
    const updated = {
      ...sheetEdits,
      [address]: next
    };
    ya({
      ...l,
      launchEdits: {
        ...l.launchEdits,
        [t.sheet]: updated
      },
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    });
    return updated;
  }
  if (e === "replace-launch-workbook") {
    if (a) throw new Error("请返回管理视图");
    if (typeof t?.name !== "string" || !/\.xlsx$/i.test(t.name) || typeof t.base64 !== "string" || t.base64.length > 7e6) {
      throw new Error("请选择有效的 .xlsx 文件");
    }
    if (!launchReadWorkbook(Ba(t.base64)).length) throw new Error("没有可导入的非空工作表");
    const entry = {
      id: crypto.randomUUID(),
      record_id: "上市筹备 · 导入清单",
      actor: "本地编辑",
      created_at: new Date().toISOString(),
      before: l.launchBook?.name || launchInitialBook.name,
      after: t.name
    };
    ya({
      ...l,
      launchBook: {
        name: t.name,
        base64: t.base64
      },
      launchEdits: l.launchBook?.base64 === t.base64 || !l.launchBook && launchInitialBook.base64 === t.base64 ? l.launchEdits : {},
      logs: [entry, ...(l.logs || [])].slice(0, 200),
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    });
    return {
      ok: true
    };
  }
  if (e === "save-civil-project") {
    if (a) throw new Error("请返回管理视图");
    let n = new Date().toISOString(),
      r = s2(_c(l.civilProjects ?? mA), t, n),
      u = o => {
        if (!o || !("progressHistory" in o)) return o;
        let {
          progressHistory: d,
          ...f
        } = o;
        return f;
      },
      A = {
        id: crypto.randomUUID(),
        record_id: "土建部项目 · " + r.record,
        actor: "本地编辑",
        created_at: n,
        before: JSON.stringify(u(r.before)),
        after: JSON.stringify(u(r.after))
      };
    return ya({
      ...l,
      civilProjects: r.projects,
      logs: [A, ...(l.logs || [])].slice(0, 200),
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    }), {
      projectId: r.projectId
    };
  }
  if (e === "replace-progress-book") {
    if (a) throw new Error("请返回管理视图");
    let {
      number: n,
      source: r
    } = t;
    if (![7, 8].includes(n) || typeof r?.name != "string" || typeof r?.base64 != "string" || r.base64.length > 7e6) throw new Error("底单格式不正确");
    return xr(Ba(r.base64), n), ya({
      ...l,
      ...(n === 8 ? {
        phase3Followup: {}
      } : {
        engineeringFollowup: {}
      }),
      progressBooks: {
        ...l.progressBooks,
        [n]: r
      },
      progressEdits: {
        ...l.progressEdits,
        [n]: {}
      },
      progressVersions: {
        ...l.progressVersions,
        [n]: (l.progressVersions?.[n] || 0) + 1
      },
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    }), {
      ok: !0
    };
  }
  if (e === "save-building-report") {
    if (a) throw new Error("请返回管理视图");
    const {
      sheet,
      field,
      week,
      value
    } = t || {};
    const book = l.progressBooks?.[8] || bA[8];
    if (!xr(Ba(book.base64), 8, l.progressEdits?.[8]).some(item => item.name === sheet)) throw new Error("未找到对应项目");
    const reports = l.buildingReports || {};
    const current = Object.hasOwn(reports, sheet) ? reports[sheet] : {};
    let next;
    if (field === "finish") {
      if (typeof value !== "string" || value && iA(value) !== value) throw new Error("请选择有效的项目总完成时间");
      next = {
        ...current,
        finish: value
      };
    } else {
      if (!["progress", "decision"].includes(field) || !week || iA(week) !== week || buildingWeek(week) !== week || typeof value !== "string" || value.length > 15000) throw new Error("周会内容无效或过长");
      next = {
        ...current,
        weekly: {
          ...current.weekly,
          [week]: {
            ...current.weekly?.[week],
            [field]: value.trim()
          }
        }
      };
    }
    ya({
      ...l,
      buildingReports: {
        ...reports,
        [sheet]: next
      },
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    });
    return {
      ok: true
    };
  }
  if (e === "edit-book-followup") {
    if (a) throw new Error("请返回管理视图");
    let {
      number: n,
      sheet: r,
      row: u,
      field: A,
      value: o,
      version: d,
      styles: f
    } = t;
    if (n !== 8 && (n !== 7 || !["status", "completion"].includes(A))) throw new Error("项目跟进内容无效");
    let p = n === 8 ? "phase3Followup" : "engineeringFollowup";
    if (d !== (l.progressVersions?.[n] || 0)) throw new Error("记录已更新，请重新打开后编辑");
    let c = l.progressBooks?.[n] || bA[n];
    if (!xr(Ba(c.base64), n, l.progressEdits?.[n]).find(v => v.name === r)?.records.some(v => v.row === u)) throw new Error("未找到对应事项");
    let x = l[p] || {},
      y = x[r]?.[u] || {},
      L = {
        ...y
      };
    if (n === 8 && A === "bottleneck" && typeof o === "string" && o.length <= 15000) L.bottleneck = o.trim();else if (A === "starred" && typeof o == "boolean") L.starred = o;else if (A === "status" && pA.some(v => v === o)) L.status = o;else if (A === "completion" && (o === null || typeof o == "number" && Number.isFinite(o) && o >= 0 && o <= 100)) L.completion = o;else if (A === "feedback" && typeof o == "string" && o.length <= 15e3) {
      let v = $2(o, f);
      L.feedback = o, L.styles = {
        ...y.styles,
        feedback: v
      }, L.history = Cu(y.history, new Date().toISOString(), {
        text: y.feedback || "",
        styles: y.styles?.feedback || []
      }, {
        text: o,
        styles: v
      }, "进度反馈");
    } else throw new Error("项目跟进内容无效");
    return ya({
      ...l,
      [p]: {
        ...x,
        [r]: {
          ...x[r],
          [u]: L
        }
      },
      progressVersions: {
        ...l.progressVersions,
        [n]: d + 1
      },
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    }), {
      ok: !0
    };
  }
  if (e === "edit-progress-cells") {
    if (a) throw new Error("请返回管理视图");
    let {
      number: n,
      sheet: r,
      rows: u,
      column: A,
      value: o,
      version: d,
      styles: f
    } = t;
    if (n !== 7 && n !== 8) throw new Error("项目类型不正确");
    if (d !== (l.progressVersions?.[n] || 0)) throw new Error("底单已更新，请取消编辑后刷新重试");
    if (typeof o != "string" || o.length > 15e3) throw new Error("内容超过 15000 字");
    let p = l.progressBooks?.[n] || bA[n],
      c = l.progressEdits?.[n] || {},
      m = xr(Ba(p.base64), n, c).find(k => k.name === r),
      x = m?.columns.find(k => k.index === A)?.label;
    if (!m || !x || !Array.isArray(u) || !u.length || u.some(k => !m.records.some(E => E.row === k))) throw new Error("没有找到对应单元格");
    let y = {
        ...c[r]
      },
      L = Object.fromEntries(u.map(k => [k, m.records.find(E => E.row === k)?.values[A] || ""]));
    if (u.some(k => L[k] !== o)) for (let k of u) J2(m, y, k, A, o);
    let v = new Date().toISOString(),
      h = l.phase3Followup || {},
      S = {
        ...h[r]
      };
    if (n === 8) {
      let k = $2(o, f);
      for (let E of u) {
        let b = S[E] || {},
          I = b.styles?.[A] || [],
          O = OA(x) ? Cu(b.history, v, {
            text: L[E],
            styles: I
          }, {
            text: o,
            styles: k
          }, x) : b.history;
        S[E] = {
          ...b,
          styles: {
            ...b.styles,
            [A]: k
          },
          history: O
        };
      }
    }
    let w = {
      id: crypto.randomUUID(),
      record_id: r + " · " + x,
      actor: "本地编辑",
      created_at: v,
      before: JSON.stringify(L),
      after: JSON.stringify(Object.fromEntries(u.map(k => [k, o])))
    };
    return ya({
      ...l,
      ...(n === 8 ? {
        phase3Followup: {
          ...h,
          [r]: S
        }
      } : {}),
      progressEdits: {
        ...l.progressEdits,
        [n]: {
          ...c,
          [r]: y
        }
      },
      progressVersions: {
        ...l.progressVersions,
        [n]: d + 1
      },
      logs: [w, ...(l.logs || [])].slice(0, 200),
      meta: {
        ...l.meta,
        revision: (l.meta.revision || 0) + 1
      }
    }), {
      ok: !0
    };
  }
  if (e === "update") {
    let n = K2(l, t.kind, t.id, t.patch, t.version, a);
    return ya(n), {
      ok: !0
    };
  }
  if (e === "save-minutes-workbench") {
    if (a) throw new Error("请返回管理视图");
    return saveMinutesWorkbench(l, t);
  }
  if (e === "save-project-meeting") {
    if (a) throw new Error("请返回管理视图");
    let {
      id: n,
      project: r,
      name: u,
      date: A,
      minutes: o
    } = t.meeting;
    if (typeof r != "string" || r.trim().length > 120) throw new Error("项目名称最多 120 字");
    if (typeof u != "string" || !u.trim() || u.trim().length > 120) throw new Error("请填写会议名称，最多 120 字");
    if (typeof A != "string" || A && Nl(A) !== A) throw new Error("请填写有效的会议日期");
    if (typeof o != "string" || o.length > 3e4) throw new Error("会议纪要正文最多 30,000 字");
    let d = l.projectMeetings || [],
      f = n && yi(d, l.tasks).find(w => w.id === n);
    if (n && !f) throw new Error("未找到会议，请刷新后重试");
    let p = t.tasks || [];
    if (!Array.isArray(p)) throw new Error("事项清单格式不正确");
    if (!f && !r.trim()) throw new Error("请填写项目名称");
    if (!f && !A) throw new Error("请填写会议日期");
    let c = {
        ...f,
        id: n || crypto.randomUUID(),
        project: r.trim(),
        name: u.trim(),
        date: A,
        minutes: o.trim()
      },
      m = {
        ...l,
        projectMeetings: d.some(w => w.id === c.id) ? d.map(w => w.id === c.id ? c : w) : [...d, c]
      },
      x = [],
      y = m,
      L = [...l.tasks, ...(l.trash || []).filter(w => w.kind === "tasks").map(w => w.record)].filter(w => w.kind === Ge && nl(w) === c.id),
      v = p.filter(w => Array.isArray(w?.owners) && w.owners.some(k => typeof k == "string" && k.trim())),
      h = t.identifyItems === !0 ? Si(o, [...L, ...v]) : [],
      S = [...v, ...h.map(w => ({
        ...w,
        meetingSourceKey: ll(w.content)
      }))];
    if (!f && !S.length && !o.trim()) throw new Error("请填写会议纪要或至少一条带责任人的跟进事项");
    for (let [w, k] of S.entries()) try {
      let E = Bi(y, {
        ...k,
        kind: Ge,
        meetingId: c.id,
        meetingName: c.name,
        meetingDate: c.date
      });
      y = E.data, x.push(E.record);
    } catch (E) {
      throw new Error("第 " + (w + 1) + " 条：" + (E instanceof Error ? E.message : "事项格式不正确"));
    }
    if (f) {
      let w = k => k.kind === Ge && nl(k) === c.id ? {
        ...k,
        meetingId: c.id,
        meetingName: c.name,
        meetingDate: c.date
      } : k;
      y.tasks = y.tasks.map(w), y.trash = (y.trash || []).map(k => k.kind === "tasks" ? {
        ...k,
        record: w(k.record)
      } : k);
    }
    return y.meta = {
      ...y.meta,
      revision: (y.meta.revision || 0) + 1
    }, ya(y), {
      meeting: c,
      records: x
    };
  }
  if (e === "create-tasks") {
    if (a) throw new Error("请返回项目管理视图维护事项");
    if (!Array.isArray(t) || !t.length) throw new Error("请填写要保存的事项");
    let n = l,
      r = [];
    for (let [u, A] of t.entries()) try {
      let o = Bi(n, A);
      n = o.data, r.push(o.record);
    } catch (o) {
      let d = o instanceof Error ? o.message : "格式不正确";
      throw new Error("第 " + (u + 1) + " 条已填写事项：" + d);
    }
    return ya(n), {
      ok: !0,
      records: r
    };
  }
  if (["create-task", "delete-task", "restore-task"].includes(e)) {
    if (a) throw new Error("请返回项目管理视图维护事项");
    if (e === "create-task") {
      let n = Bi(l, t);
      return ya(n.data), {
        ok: !0,
        record: n.record
      };
    }
    return e === "delete-task" ? (ya(Q2(l, t.id, t.version)), {
      ok: !0
    }) : (ya(_2(l, t.id)), {
      ok: !0
    });
  }
  throw new Error("本地试用版不提供多人协作链接，请部署共享后台后使用。");
}
async function l3(e) {
  let t = JSON.parse(await e.text());
  for (let l of ["projects", "goals", "tasks", "engineering", "deviations"]) {
    if (!Array.isArray(t[l])) throw new Error("备份缺少" + l + "，未导入");
    if (t[l].some(n => !n || typeof n.id != "string")) throw new Error("备份记录格式不正确，未导入");
  }
  let a = {
    ...a3(),
    ...t,
    role: "admin",
    shares: []
  };
  return ya(a), a;
}
function Ep() {
  return Vu(zp());
}
function e3(e, t) {
  return e === "progressHistory" ? void 0 : t;
}
function n3(e) {
  if (zp().meta.revision !== e.oldRevision) throw new Error("预览后数据已发生变化，请重新导入并预览，避免覆盖新进展。");
  let a = e.next;
  for (let l of e.changes || []) a.logs.unshift({
    id: crypto.randomUUID(),
    record_id: l.kind + ":" + l.after.id,
    actor: "底单导入",
    created_at: new Date().toISOString(),
    before: JSON.stringify(l.before, e3),
    after: JSON.stringify(l.after, e3)
  });
  return a.logs.unshift({
    id: crypto.randomUUID(),
    record_id: "source:" + e.n,
    actor: "底单导入：" + e.name,
    created_at: new Date().toISOString(),
    before: JSON.stringify({
      底单: e.n
    }),
    after: JSON.stringify(e.stats)
  }), a.logs = a.logs.slice(0, 200), ya(a), Vu(a);
}
