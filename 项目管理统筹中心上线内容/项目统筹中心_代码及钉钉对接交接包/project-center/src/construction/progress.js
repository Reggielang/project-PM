// 工程、泽宇的进度表和工程周报。
var st = $(he());
function Xn({
  history: e = [],
  original: t = []
}) {
  let a = e.length + t.length;
  return a ? (0, st.jsxs)("details", {
    className: "civilProgressHistory",
    onClick: l => l.stopPropagation(),
    children: [(0, st.jsxs)("summary", {
      children: [(0, st.jsx)(el, {
        size: 14,
        "aria-hidden": "true"
      }), "更新历史（", a, "）"]
    }), (0, st.jsxs)("ol", {
      children: [e.map(({
        at: l,
        before: n,
        after: r,
        label: u
      }, A) => (0, st.jsxs)("li", {
        children: [(0, st.jsx)("time", {
          dateTime: l,
          children: new Date(l).toLocaleString("zh-CN", {
            timeZone: "Asia/Shanghai",
            hour12: !1
          })
        }), u && (0, st.jsx)("div", {
          children: u
        }), (0, st.jsxs)("dl", {
          children: [(0, st.jsx)("dt", {
            children: "更新前"
          }), (0, st.jsx)("dd", {
            children: (0, st.jsx)(Tt, {
              text: n.text || "未填写",
              styles: n.styles
            })
          }), (0, st.jsx)("dt", {
            children: "更新后"
          }), (0, st.jsx)("dd", {
            children: (0, st.jsx)(Tt, {
              text: r.text || "未填写",
              styles: r.styles
            })
          })]
        })]
      }, l + ":" + A)), t.map(({
        label: l,
        content: n
      }, r) => (0, st.jsx)("li", {
        children: (0, st.jsxs)("dl", {
          children: [(0, st.jsxs)("dt", {
            children: ["原表 · ", l]
          }), (0, st.jsx)("dd", {
            children: n
          })]
        })
      }, "original:" + r))]
    })]
  }) : (0, st.jsx)("span", {
    className: "muted",
    children: "暂无记录"
  });
}
var gp = $(kt());
var vr = $(he());
function hr({
  label: e,
  starred: t,
  onToggle: a
}) {
  let [l, n] = (0, gp.useState)(!1),
    [r, u] = (0, gp.useState)(""),
    A = t ? "取消星标" : "标星";
  return (0, vr.jsxs)("div", {
    className: "starControl",
    children: [(0, vr.jsx)("button", {
      type: "button",
      className: "civilStar",
      "aria-pressed": !!t,
      title: A,
      "aria-label": A + " · " + e,
      disabled: l,
      onClick: async o => {
        if (o.stopPropagation(), !l) {
          n(!0), u("");
          try {
            await a();
          } catch (d) {
            u(d instanceof Error ? d.message : "星标保存失败");
          } finally {
            n(!1);
          }
        }
      },
      children: t ? (0, vr.jsx)(sA, {
        size: 16,
        fill: "currentColor",
        "aria-hidden": "true"
      }) : (0, vr.jsx)("span", {
        children: "标星"
      })
    }), r && (0, vr.jsx)("small", {
      role: "alert",
      children: r
    })]
  });
}
function OA(e) {
  return /进度|反馈|完成情况|解决结果|进展|跟进|现状|^(?:\d{4}[./-])?\d{1,2}[./-]\d{1,2}$/.test(e);
}
var U2 = e => String(e ?? "").normalize("NFKC").toLowerCase();
function Mn(e, t) {
  let a = U2(e).trim().split(/\s+/).filter(Boolean);
  if (!a.length) return !0;
  let l = t.map(n => U2(n).replace(/\s+/g, "")).join(" ");
  return a.every(n => l.includes(n));
}
var Al = $(he()),
  qn = {
    query: "",
    owner: "",
    onlyOpen: !1
  };
function Di({
  query: e,
  owner: t
}, a, l) {
  return Mn(e, [...a, ...l]) && Mn(t, l);
}
function Na(e) {
  return e !== "已关闭" && !ea(e);
}
function ji({
  total: e,
  open: t,
  onlyOpen: a,
  onToggle: l,
  unit: n = "条"
}) {
  return (0, Al.jsxs)("div", {
    className: "followupCount",
    children: [(0, Al.jsx)("button", {
      type: "button",
      className: "btn small" + (a ? " primary" : ""),
      "aria-pressed": a,
      onClick: l,
      children: "仅看未完成"
    }), (0, Al.jsxs)("span", {
      "aria-live": "polite",
      children: ["匹配 ", e, " ", n, " · 未完成 ", t, " ", n]
    })]
  });
}
function kA({
  filters: e,
  onChange: t,
  total: a,
  open: l
}) {
  return (0, Al.jsxs)("div", {
    className: "followupSearch",
    children: [(0, Al.jsx)("input", {
      type: "search",
      "aria-label": "模糊搜索事项",
      placeholder: "搜索事项、部门或进度…",
      value: e.query,
      onChange: n => t({
        ...e,
        query: n.target.value
      })
    }), (0, Al.jsx)("input", {
      type: "search",
      "aria-label": "按负责人模糊搜索",
      placeholder: "输入负责人姓名关键词",
      value: e.owner,
      onChange: n => t({
        ...e,
        owner: n.target.value
      })
    }), (0, Al.jsx)(ji, {
      total: a,
      open: l,
      onlyOpen: e.onlyOpen,
      onToggle: () => t({
        ...e,
        onlyOpen: !e.onlyOpen
      })
    }), (e.query || e.owner || e.onlyOpen) && (0, Al.jsx)("button", {
      type: "button",
      className: "btn small",
      onClick: () => t(qn),
      children: "清空筛选"
    })]
  });
}
var zA = $(he());
function Jl({
  value: e
}) {
  return (0, zA.jsxs)("div", {
    className: "progressrow",
    children: [(0, zA.jsx)("div", {
      className: "progressbar",
      children: (0, zA.jsx)("span", {
        style: {
          width: (e ?? 0) + "%"
        }
      })
    }), e == null ? "未填" : Math.round(e) + "%"]
  });
}
var G2 = {
    泽宇工程建设进度表: {
      header: 2,
      fields: [6, 1, 4, 5, 7],
      require: [6]
    },
    土建验收计划: {
      header: 2,
      fields: [3, 0, 7, 8, 5],
      require: [3]
    },
    楚天设备问题汇总表: {
      header: 1,
      fields: [5, 2, 8, 11, 7, 1],
      require: [5]
    },
    三期项目进度表: {
      header: 2,
      fields: [2, 1, 3, 4, 5],
      require: [2]
    },
    自动化项目: {
      header: 1,
      first: 3,
      fields: [1, 2, 3, 4, 5, 6, 7, 8],
      require: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
      showAll: !0,
      widths: {
        1: 300,
        2: 118,
        3: 138,
        4: 182,
        5: 118,
        6: 146,
        7: 120,
        8: 320
      },
      labels: {
        0: "序号",
        1: "精益项目",
        2: "完成招标",
        3: "完成合同签订",
        4: "完成项目安装及调试",
        5: "完成确认",
        6: "投用"
      }
    },
    "注射剂车间（XIV）项目": {
      header: 3,
      fields: [1, 2, 3, 4, 5, 6, 7, 8, 9],
      require: [4],
      showAll: !0,
      widths: {
        1: 90,
        2: 115,
        3: 105,
        4: 115,
        5: 120,
        6: 115,
        7: 430,
        8: 82,
        9: 170
      }
    },
    "注射剂车间（XV）项目": {
      header: 3,
      fields: [1, 2, 3, 4, 5, 6, 7, 8, 9],
      require: [4],
      showAll: !0,
      widths: {
        1: 90,
        2: 115,
        3: 105,
        4: 115,
        5: 120,
        6: 115,
        7: 430,
        8: 82,
        9: 170
      }
    },
    MES系统: {
      header: 2,
      fields: [1, 3, 4, 7, 8, 9],
      require: [1, 2, 4, 7, 9, 10],
      labels: {
        0: "序号或阶段",
        1: "工作内容",
        2: "工作分类",
        3: "参与部门或类别"
      }
    },
    "WMS系统-（立库&平库）-甘特图": {
      header: 4,
      fields: [1, 0, 2, 3, 4],
      require: [1]
    },
    "WMS系统-（立库&平库）-甘特图（按周）": {
      header: 4,
      first: 6,
      fields: [1, 0, 2, 3, 4, 5],
      require: [1]
    },
    APS系统整改计划: {
      header: 1,
      fields: [2, 0, 5, 1, 3, 6],
      require: [2, 3],
      labels: {
        6: "补充说明"
      }
    },
    固体车间: {
      header: 2,
      fields: [2, 1, 4, 3, 5],
      require: [2]
    }
  },
  rg = {
    泽宇工程建设进度表: [1, 2, 3, 6],
    土建验收计划: [0, 2, 3],
    楚天设备问题汇总表: [2, 3, 5],
    三期项目进度表: [1, 2],
    自动化项目: [1],
    "注射剂车间（XIV）项目": [1, 2, 3, 4],
    "注射剂车间（XV）项目": [1, 2, 3, 4],
    MES系统: [1, 2],
    "WMS系统-（立库&平库）-甘特图": [1],
    "WMS系统-（立库&平库）-甘特图（按周）": [1],
    APS系统整改计划: [0, 2, 3],
    固体车间: [1, 2]
  };
function B2(e) {
  let [t, a] = e.split(":"),
    l = n => Number(n.match(/\d+$/)?.[0]);
  return {
    ref: e,
    anchor: t,
    first: l(t),
    last: l(a || t),
    left: Ga(t) - 1,
    right: Ga(a || t) - 1
  };
}
function N2(e, t) {
  return e.merges.filter(a => {
    let {
      first: l,
      last: n,
      left: r,
      right: u
    } = B2(a);
    if (r !== u || l === n) return !1;
    let A = Pn(r + 1);
    for (let o = l + 1; o <= n; o++) if (Object.hasOwn(t, A + o)) return !0;
    return !1;
  });
}
function isWideProgressColumn(label) {
  return /进度反馈|最新反馈|进展|进度跟进|跟进情况|进度更新|目前进度|目前状态|详细活动|解决结果|^(?:20\d{2}[./-])?\d{1,2}[./-]\d{1,2}$/.test(label);
}
function compactProgressWidths(columns) {
  const current = (columns.find(col => isWideProgressColumn(col.label)) || columns.find(col => /^备注说明$/.test(col.label)))?.index;
  return columns.map((col, index) => {
    const label = col.label;
    const width = col.index === current ? 540 : /日期|时间/.test(label) ? 98 : /联系人|负责人|责任人|部门|区域|位置|优先|序号|状态|天数/.test(label) ? 78 : index === 0 ? Math.max(140, Math.min(220, col.width)) : isWideProgressColumn(label) ? 122 : Math.max(74, Math.round(col.width * .79));
    return {
      ...col,
      width
    };
  });
}
function xr(e, t, a = {}) {
  let l = mr(e),
    n = t === 7 ? ["泽宇工程建设进度表", "土建验收计划"] : Object.keys(G2).slice(2),
    r = l.sheets.filter(u => n.includes(u.name)).map(u => {
      let A = G2[u.name],
        o = Hu(u),
        d = a[u.name],
        f = ug(u, d),
        p = f.merges.map(B2),
        c = f === u ? o : Hu(f),
        m = new Map(c.map(O => [O.row, O.values])),
        x = c.find(O => O.row === A.header)?.values || [],
        y = c.find(O => O.row === A.header + 1)?.values || [],
        L = u.name.endsWith("（按周）"),
        v = O => A.labels?.[O] || (L && O >= 6 && y[O] ? [x[O], y[O]].filter(Boolean).join(" ") : String(x[O] || (O >= 10 && u.name.startsWith("注射剂车间") ? "补充信息 " + (O - 9) : "补充信息 " + (O + 1)))),
        h = new Set(u.rows.filter(O => O.values.some((g, R) => !/^序号$/.test(v(R)) && String(g ?? "").trim())).map(O => O.row)),
        S = o.filter(O => O.row >= (A.first || A.header + 1) && (t === 8 && h.has(O.row) || A.require.some(g => String(O.values[g] ?? "").trim()) || u.name.startsWith("注射剂车间") && O.values.slice(5, 12).some(g => String(g ?? "").trim()))).map(O => {
          let g = (m.get(O.row) || O.values).map((R, N) => {
            if (R == null || R === "") return "";
            if (t === 8 && d) {
              let se = p.find(_ => O.row >= _.first && O.row <= _.last && N >= _.left && N <= _.right);
              if (Object.hasOwn(d, Pn(N + 1) + O.row) || se && Object.hasOwn(d, se.anchor)) return String(R);
            }
            if (typeof R == "number" && R > 3e4 && R < 7e4 && /日期|时间|完成招标|完成合同|完成安装|完成确认|投用/.test(v(N))) {
              let se = Date.UTC(l.date1904 ? 1904 : 1899, l.date1904 ? 0 : 11, l.date1904 ? 1 : 30);
              return new Date(se + Math.floor(R) * 864e5).toISOString().slice(0, 10);
            }
            return String(R).trim().replace(/@(\S+?)\([^)]*\)/g, "$1");
          });
          return {
            row: O.row,
            values: g
          };
        }),
        w = [...S, ...o.filter(O => O.row >= (A.first || A.header + 1))].flatMap(O => O.values.flatMap((g, R) => g ? [R] : [])),
        k = O => (t !== 8 || !/^序号$/.test(v(O))) && !(u.name === "注射剂车间（XIV）项目" && /^补充信息/.test(v(O))),
        E = A.fields.filter(k),
        b = Array.from(new Set([...E, ...Array.from(new Set(w)).sort((O, g) => O - g)])).filter(k),
        I = b.map(O => ({
          index: O,
          label: u.name === "自动化项目" && O === 8 ? "最新进度反馈（" + v(O) + "）" : v(O),
          width: A.widths?.[O] || (/目前进度|进度跟进|^11\.19$|^2026[.\/-]11[.\/-]12$|目前状态/.test(v(O)) ? 390 : /具体内容|具体事项|问题描述|备注/.test(v(O)) ? 205 : 110)
        }));
      return {
        name: u.name,
        columns: compactProgressWidths(I),
        main: A.showAll ? b : E,
        expanded: !!A.showAll,
        records: S,
        grouping: rg[u.name],
        merges: p,
        sourceRows: new Set(u.rows.map(O => O.row))
      };
    });
  if (!r.some(u => u.records.length)) throw new Error("未找到对应的项目进度工作表，请确认底单类型及工作表名称。");
  return r;
}
function ug(e, t) {
  if (!t) return e;
  let a = new Map(e.rows.map(n => [n.row, [...n.values]]));
  for (let [n, r] of Object.entries(t)) {
    let u = Number(n.match(/\d+$/)?.[0]);
    if (!u) continue;
    let A = a.get(u) || [];
    A[Ga(n) - 1] = r, a.set(u, A);
  }
  let l = new Set(N2(e, t));
  return {
    ...e,
    merges: e.merges.filter(n => !l.has(n)),
    rows: [...a].map(([n, r]) => ({
      row: n,
      values: r
    }))
  };
}
function W2(e, t, a) {
  return e.merges.find(l => t >= l.first && t <= l.last && a >= l.left && a <= l.right);
}
function Lp(e, t) {
  return !e.grouping.includes(t);
}
function Ui(e, t, a) {
  let l = W2(e, t, a);
  return l && !(l.left === l.right && Lp(e, a)) ? l.anchor : Pn(a + 1) + t;
}
function J2(e, t, a, l, n) {
  let r = W2(e, a, l),
    u = Pn(l + 1);
  if (r && r.left === r.right && Lp(e, l)) {
    let A = e.records.find(o => o.row === r.first)?.values[l] || "";
    for (let o = r.first; o <= r.last; o++) {
      if (!e.sourceRows.has(o)) continue;
      let d = e.records.find(f => f.row === o)?.values[l] ?? A;
      t[u + o] ??= d;
    }
  }
  t[Ui(e, a, l)] = n;
}
function F2(e) {
  let t = e.name.startsWith("注射剂车间"),
    a = new Map();
  for (let {
    index: l
  } of e.columns) {
    let n = new Map(),
      r = "",
      u = 0,
      A = [];
    for (let o of e.records) {
      let d = o.values[l] || "",
        f = t && l >= 1 && l <= 4 ? o.values.slice(1, l) : [],
        p = JSON.stringify([d, ...f]);
      (Lp(e, l) || !d || /^(?:[／/—–-]+|无|暂无|不适用|N\/?A)$/i.test(d) || p !== r || o.row !== u + 1) && (A = []), A.push(o.row), n.set(o.row, A), r = p, u = o.row;
    }
    a.set(l, n);
  }
  return a;
}
function Z2(e, t) {
  if (!Object.keys(t).length) return e;
  let a = mr(e);
  for (let l of a.sheets) {
    let n = t[l.name];
    n && P2(a, l, n, N2(l, n));
  }
  return Xi(a);
}
var V = $(he()),
  sg = {},
  Ag = {};
function buildingWeek(date) {
  const day = new Date(date + "T00:00:00Z");
  day.setUTCDate(day.getUTCDate() - (day.getUTCDay() + 6) % 7);
  return day.toISOString().slice(0, 10);
}
function BuildingFinish({
  project,
  onSave
}) {
  const value = project.meta?.finish || "";
  const hint = project.rows.map(row => row.due).filter(Boolean).sort().at(-1);
  const h = V.jsx,
    j = V.jsxs;
  return j("div", {
    className: "buildingFinish",
    children: [h("span", {
      children: "项目总完成时间"
    }), h(Ul, {
      children: h(ut, {
        record: {
          id: project.id,
          goalDate: value
        },
        field: "goalDate",
        fieldLabel: "项目总完成时间",
        allowed: !!onSave,
        save: (_id, _version, patch) => onSave(project.id, "finish", patch.goalDate),
        children: value || "待确认"
      })
    }), !value && hint && h("small", {
      children: "底单最晚节点参考 " + hint
    })]
  });
}
function BuildingCardNotes({
  project,
  asOf
}) {
  const notes = project.meta?.weekly?.[buildingWeek(asOf)];
  if (!notes?.progress && !notes?.decision) return null;
  return V.jsxs("div", {
    className: "buildingCardNotes",
    children: [notes.progress && V.jsxs("p", {
      children: [V.jsx("strong", {
        children: "本周进展 "
      }), notes.progress]
    }), notes.decision && V.jsxs("p", {
      children: [V.jsx("strong", {
        children: "提请协调 "
      }), notes.decision]
    })]
  });
}
function BuildingWeekly({
  projects,
  asOf,
  onOpen,
  onRow,
  onSave
}) {
  const h = V.jsx,
    j = V.jsxs;
  const week = buildingWeek(asOf);
  const [filter, setFilter] = xa.useState("blocked");
  const report = projects.map(project => ({
    project,
    risk: Cn(project.rows, asOf)
  }));
  const blocked = report.flatMap(({
    project,
    risk
  }) => risk.blocked.map(row => ({
    project,
    row,
    kind: "瓶颈"
  })));
  const delayed = report.flatMap(({
    project,
    risk
  }) => risk.late.filter(row => !risk.blocked.some(item => item.id === row.id)).map(row => ({
    project,
    row,
    kind: "滞后"
  })));
  const starred = report.flatMap(({
    project,
    risk
  }) => project.rows.filter(row => row.starred && !ea(row.status) && !(row.actual && row.actual <= asOf)).map(row => ({
    project,
    row,
    kind: risk.blocked.some(item => item.id === row.id) ? "瓶颈" : "重点"
  })));
  const items = {
    blocked,
    delayed,
    starred
  }[filter].sort((a, b) => (a.row.due || "9999").localeCompare(b.row.due || "9999"));
  const project = onRow ? projects[0] : null;
  const notes = project?.meta?.weekly?.[week] || {};
  return j("section", {
    className: "panel buildingWeekly",
    children: [j("div", {
      className: "panelhead",
      children: [h("h2", {
        children: project ? "项目周会重点" : "工程建设周会速览"
      }), h("small", {
        children: "统计截止 " + asOf
      })]
    }), project && j("div", {
      className: "buildingNotes",
      children: [h(BuildingFinish, {
        project,
        onSave
      }), ...[["progress", "本周进展"], ["decision", "提请协调 / 决策"]].map(([field, label]) => j("div", {
        children: [h("strong", {
          children: label
        }), h(Ul, {
          children: h(ut, {
            record: {
              id: project.id + week + field,
              projectCell: notes[field] || ""
            },
            field: "projectCell",
            allowed: !!onSave,
            fieldLabel: label,
            save: (_id, _version, patch) => onSave(project.id, field, patch.projectCell, week),
            children: notes[field] || "点击填写"
          })
        })]
      }, field))]
    }), h("div", {
      className: "tabs",
      children: [["blocked", "待解瓶颈", blocked], ["starred", "标星重点", starred], ["delayed", "其他滞后", delayed]].map(([key, label, rows]) => h("button", {
        type: "button",
        className: "tab" + (filter === key ? " active" : ""),
        "aria-pressed": filter === key,
        onClick: () => setFilter(key),
        children: label + " " + rows.length
      }, key))
    }), items.length ? j("div", {
      className: "tablewrap buildingRiskTable",
      children: [j("table", {
        className: "dataTable",
        children: [h("thead", {
          children: h("tr", {
            children: ["项目 / 节点", "责任人", "节点完成时间", "瓶颈原因 / 最新进展", "操作"].map(label => h("th", {
              scope: "col",
              children: label
            }, label))
          })
        }), h("tbody", {
          children: items.map(({
            project,
            row,
            kind
          }) => j("tr", {
            children: [j("td", {
              children: [h("strong", {
                children: row.name
              }), h("small", {
                className: "buildingRiskProject",
                children: project.name + " · " + kind
              })]
            }), h("td", {
              children: row.owner || "待补充"
            }), h("td", {
              children: row.due || "待确认"
            }), h("td", {
              className: "buildingRiskText",
              children: row.bottleneck || row.feedback || "待补充"
            }), h("td", {
              children: h("button", {
                type: "button",
                className: "btn small",
                onClick: () => onRow ? onRow(row.id) : onOpen(project.id, "weekly", row.id),
                children: "查看节点"
              })
            })]
          }, JSON.stringify([project.id, row.id])))
        })]
      })]
    }) : h("p", {
      className: "buildingEmpty",
      children: filter === "blocked" ? "暂无登记或识别到的瓶颈。打开节点详情可登记瓶颈原因。" : "暂无此类事项。"
    })]
  });
}
function wp({
  asOf: e,
  number: t,
  source: a,
  onReplace: l,
  edits: n = sg,
  version: r = 0,
  onEdit: u,
  followup: A = Ag,
  onFollowup: o,
  buildingReports,
  onBuildingSave
}) {
  let d = a || bA[t],
    f = (0, xa.useMemo)(() => xr(Ba(d.base64), t, n), [d.base64, t, n]),
    [p, c] = (0, xa.useState)(t === 8 ? "三期项目进度表" : "泽宇工程建设进度表"),
    [m, x] = (0, xa.useState)(null),
    [y, L] = (0, xa.useState)(qn),
    [v, h] = (0, xa.useState)(!1),
    [S, w] = (0, xa.useState)(null),
    [k, E] = (0, xa.useState)(""),
    [b, I] = (0, xa.useState)(!1),
    O = (0, xa.useMemo)(() => f.map(z => ({
      id: z.name,
      name: z.name,
      rows: D2(z, A, t === 8),
      meta: buildingReports && Object.hasOwn(buildingReports, z.name) ? buildingReports[z.name] : undefined
    })), [f, A, t, buildingReports]);
  function g(z, j, row = null) {
    c(z), x(j), L(qn), w(row), h(!1);
  }
  let R = f.find(z => z.name === p) || f[0],
    N = t === 8,
    se = A[R.name] || {},
    _ = (0, xa.useMemo)(() => F2(R), [R]),
    fe = R.records.find(z => z.row === S),
    Re = (0, xa.useMemo)(() => new Map(R.columns.map(z => {
      let j = new Map();
      for (let K of R.records) {
        let xe = Ui(R, K.row, z.index),
          Pe = j.get(xe) || [];
        Pe.push(K.row), j.set(xe, Pe);
      }
      return [z.index, j];
    })), [R]),
    D = v ? R.columns : R.columns.filter(z => R.main.includes(z.index)),
    J = R.columns.filter(z => /状态(?:[（(].*[）)])?$|^完成情况$/.test(z.label)),
    re = R.columns.filter(z => /责任人|负责人|跟进人|执行人|联系人|责任方|经办人|owner/i.test(z.label)),
    Y = z => se[z]?.status,
    F = z => {
      let j = Y(z.row);
      return j ? Na(j) : J.every(K => Na(z.values[K.index]));
    },
    Z = Cn(O.find(z => z.id === R.name)?.rows || [], e),
    Be = m === "late" ? new Set(Z.late.map(z => z.id)) : m === "blocked" ? new Set(Z.blocked.map(z => z.id)) : null,
    ce = R.records.filter(z => (!Be || Be.has(z.row)) && Di(y, [...R.columns.map(j => z.values[j.index]), se[z.row]?.feedback, Y(z.row)], re.map(j => z.values[j.index]))),
    ne = ce.filter(F).length,
    Xe = y.onlyOpen ? ce.filter(F) : ce,
    B = new Set(Xe.filter(z => {
      let j = Y(z.row);
      return j ? ea(j) : J.some(K => ea(z.values[K.index]));
    }).map(z => z.row)),
    Le = N && (!D.some(z => OA(z.label)) || Object.values(se).some(z => z.feedback !== void 0));
  async function ra(z) {
    I(!0), E("");
    try {
      if (z.size > 5 * 1024 * 1024) throw new Error("底单不能超过 5 MB");
      let j = new Uint8Array(await z.arrayBuffer());
      if (xr(j, t), (Object.keys(n).length || Object.keys(A).length) && !window.confirm("更新底单会替换本地进度。请先导出 JSON 备份以保留本地修改。确定更新？")) return;
      await l({
        name: z.name,
        base64: Hi(j)
      }), L(qn), w(null);
    } catch (j) {
      E(j instanceof Error ? j.message : "导入失败");
    } finally {
      I(!1);
    }
  }
  function Vt() {
    try {
      E("");
      let z = Z2(Ba(d.base64), n),
        j = URL.createObjectURL(new Blob([z], {
          type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        })),
        K = document.createElement("a");
      K.href = j, K.download = d.name, K.click(), setTimeout(() => URL.revokeObjectURL(j), 1e3);
    } catch (z) {
      E(z instanceof Error ? z.message : "下载失败");
    }
  }
  function Nt(z, j, K) {
    let xe = z.values[j.index] || "",
      Pe = Re.get(j.index),
      we = [...new Set(K.flatMap(Xt => Pe.get(Ui(R, Xt, j.index)) || [Xt]))],
      Ne = isWideProgressColumn(j.label),
      ke = N && !/时间|日期|天数|^序号/.test(j.label) ? se[z.row]?.styles?.[j.index] || [] : void 0,
      Ha = Ne || xe.includes(`
`) || xe.length > 42 || j.width >= 185 || /责任人|负责人|部门|联系人/.test(j.label) ? "projectCell" : "projectShortCell";
    return (0, V.jsx)(ut, {
      record: {
        id: z.row + ":" + j.index,
        [Ha]: xe,
        version: r
      },
      field: Ha,
      fieldLabel: j.label,
      affectedRows: we.length,
      allowed: !0,
      formatting: ke,
      save: (Xt, il, Wt, EA) => u({
        sheet: R.name,
        rows: we,
        column: j.index,
        value: Wt[Ha],
        version: il,
        styles: EA
      }),
      children: (0, V.jsx)("span", {
        className: "progressBookPreview",
        children: (0, V.jsx)(Tt, {
          text: xe || "—",
          styles: ke || []
        })
      })
    });
  }
  function Dt(z, j) {
    let K = se[z],
      xe = K?.[j] ?? "",
      Pe = j === "feedback" || j === "bottleneck",
      we = j === "completion",
      Ne = we ? "progress" : Pe ? "projectCell" : "projectStatus",
      ke = j === "feedback" ? K?.styles?.feedback || [] : void 0;
    return (0, V.jsx)(ut, {
      record: {
        id: String(z),
        [Ne]: xe,
        version: r
      },
      field: Ne,
      allowed: !0,
      fieldLabel: we ? "完成比例" : j === "bottleneck" ? "瓶颈原因" : Pe ? "进度反馈" : "跟进状态",
      formatting: ke,
      save: (Ha, Xt, il, Wt) => o({
        sheet: R.name,
        row: z,
        field: j,
        value: il[Ne],
        version: Xt,
        styles: Wt
      }),
      children: we ? (0, V.jsx)(Jl, {
        value: K?.completion ?? (B.has(z) ? 100 : K?.status === "未启动" ? 0 : null)
      }) : (0, V.jsx)("span", {
        className: "progressBookPreview",
        children: (0, V.jsx)(Tt, {
          text: String(xe || "—"),
          styles: ke || []
        })
      })
    });
  }
  let P = (0, V.jsx)(cr, {
    scope: m === null ? "全部工作表" : R.name + " · 工作表全量",
    asOf: e,
    groups: (m === null ? O : O.filter(z => z.id === R.name)).map(z => ({
      label: z.name,
      rows: z.rows
    }))
  }, m === null ? "overview" : R.name);
  return m === null ? (0, V.jsxs)(V.Fragment, {
    children: [N && (0, V.jsx)(BuildingWeekly, {
      projects: O,
      asOf: e,
      onOpen: g
    }), (0, V.jsx)(IA, {
      projects: O,
      asOf: e,
      onOpen: g,
      buildingSave: N ? onBuildingSave : undefined
    }), P]
  }) : (0, V.jsxs)(V.Fragment, {
    children: [N && (0, V.jsx)(BuildingWeekly, {
      projects: O.filter(project => project.id === R.name),
      asOf: e,
      onRow: w,
      onSave: onBuildingSave
    }, R.name), (0, V.jsxs)("section", {
      className: "panel",
      children: [(0, V.jsxs)("div", {
        className: "panelhead",
        children: [(0, V.jsxs)("div", {
          children: [(0, V.jsxs)("h2", {
            children: [R.name, " · ", m === "late" ? "滞后节点" : m === "blocked" ? "瓶颈节点" : m === "weekly" ? "周会重点" : "详细计划"]
          }), (0, V.jsx)("small", {
            children: d.name
          })]
        }), (0, V.jsxs)("button", {
          type: "button",
          className: "btn projectOverviewBack",
          onClick: () => x(null),
          children: [(0, V.jsx)(sr, {
            size: 19,
            "aria-hidden": "true"
          }), "返回项目总览"]
        })]
      }), (0, V.jsx)("div", {
        className: "tabs",
        children: f.map(z => (0, V.jsxs)("button", {
          type: "button",
          className: "tab " + (R.name === z.name ? "active" : ""),
          onClick: () => g(z.name, N ? "weekly" : "all"),
          children: [z.name, (0, V.jsx)("span", {
            className: "pillcount",
            children: z.records.length
          })]
        }, z.name))
      }), (0, V.jsxs)("div", {
        className: "toolbar",
        children: [m !== "all" && (0, V.jsx)("button", {
          type: "button",
          className: "btn small",
          onClick: () => g(R.name, "all"),
          children: "查看详细计划"
        }), N && m !== "weekly" && (0, V.jsx)("button", {
          type: "button",
          className: "btn small",
          onClick: () => g(R.name, "weekly"),
          children: "收起详细计划"
        }), (0, V.jsxs)("label", {
          className: "btn small",
          children: [b ? "导入中…" : "更新底单", (0, V.jsx)("input", {
            className: "progressBookFile",
            "aria-label": "更新底单",
            type: "file",
            accept: ".xlsx",
            disabled: b,
            onChange: z => {
              let j = z.target.files?.[0];
              j && ra(j), z.target.value = "";
            }
          })]
        }), t === 8 && !R.expanded && R.columns.length > R.main.length && (0, V.jsx)("button", {
          type: "button",
          className: "btn small",
          "aria-pressed": v,
          onClick: () => h(z => !z),
          children: v ? "仅显示主要字段" : "显示全部字段"
        }), (0, V.jsxs)("button", {
          className: "btn small",
          onClick: Vt,
          children: [(0, V.jsx)(Ra, {
            size: 14
          }), "下载底单"]
        })]
      }), m !== "weekly" && (0, V.jsx)(kA, {
        filters: y,
        onChange: L,
        total: ce.length,
        open: ne
      }), k && (0, V.jsx)("p", {
        className: "notice warn",
        role: "alert",
        children: k
      }), (0, V.jsxs)(Ul, {
        children: [m !== "weekly" && (0, V.jsxs)("div", {
          className: "tablewrap",
          tabIndex: 0,
          role: "region",
          "aria-label": R.name,
          children: [(0, V.jsxs)("table", {
            className: "dataTable progressBookTable progressBookExpanded",
            style: {
              minWidth: D.reduce((z, j) => z + j.width, 44) + 92 + (N ? 164 : 0) + (Le ? 520 : 0) + 56
            },
            children: [(0, V.jsxs)("colgroup", {
              children: [(0, V.jsx)("col", {
                style: {
                  width: 44
                }
              }), D.map(z => (0, V.jsx)("col", {
                style: {
                  width: z.width
                }
              }, z.index)), (0, V.jsx)("col", {
                style: {
                  width: 92
                }
              }), N && (0, V.jsxs)(V.Fragment, {
                children: [Le && (0, V.jsx)("col", {
                  style: {
                    width: 520
                  }
                }), (0, V.jsx)("col", {
                  style: {
                    width: 164
                  }
                })]
              }), (0, V.jsx)("col", {
                style: {
                  width: 56
                }
              })]
            }), (0, V.jsx)("thead", {
              children: (0, V.jsxs)("tr", {
                children: [(0, V.jsx)("th", {
                  children: N ? "重点" : "原表行号"
                }), D.map(z => (0, V.jsx)("th", {
                  className: z.width >= 500 ? "projectFeedbackWide" : void 0,
                  children: z.label
                }, z.index)), (0, V.jsx)("th", {
                  children: "跟进状态"
                }), N && (0, V.jsxs)(V.Fragment, {
                  children: [Le && (0, V.jsx)("th", {
                    children: "进度反馈"
                  }), (0, V.jsx)("th", {
                    children: "更新历史"
                  })]
                }), (0, V.jsx)("th", {
                  children: "查看"
                })]
              })
            }), (0, V.jsx)("tbody", {
              children: Xe.map((z, j) => (0, V.jsxs)("tr", {
                className: B.has(z.row) ? "completedRow" : void 0,
                children: [(0, V.jsx)("td", {
                  children: N ? (0, V.jsx)(hr, {
                    label: R.name + " · 第" + z.row + "行",
                    starred: se[z.row]?.starred,
                    onToggle: () => o({
                      sheet: R.name,
                      row: z.row,
                      field: "starred",
                      value: !se[z.row]?.starred,
                      version: r
                    })
                  }) : z.row
                }), D.map(K => {
                  let xe = _.get(K.index),
                    Pe = xe.get(z.row),
                    we = B.has(z.row),
                    Ne = Ha => xe.get(Ha) === Pe && B.has(Ha) === we;
                  if (j > 0 && Ne(Xe[j - 1].row)) return null;
                  let ke = 1;
                  for (; j + ke < Xe.length && Ne(Xe[j + ke].row);) ke++;
                  return (0, V.jsx)("td", {
                    rowSpan: ke,
                    className: [ke > 1 ? "progressMergedCell" : "", K.width >= 500 ? "projectFeedbackWide" : ""].filter(Boolean).join(" ") || void 0,
                    children: Nt(z, K, Pe)
                  }, K.index);
                }), (0, V.jsxs)("td", {
                  children: [Dt(z.row, "status"), (0, V.jsx)("div", {
                    className: "followupProgress",
                    children: Dt(z.row, "completion")
                  })]
                }), N && (0, V.jsxs)(V.Fragment, {
                  children: [Le && (0, V.jsx)("td", {
                    className: "projectFeedbackWide",
                    children: Dt(z.row, "feedback")
                  }), (0, V.jsx)("td", {
                    children: (0, V.jsx)(Xn, {
                      history: se[z.row]?.history
                    })
                  })]
                }), (0, V.jsx)("td", {
                  children: (0, V.jsx)("button", {
                    className: "btn small",
                    onClick: () => w(z.row),
                    children: "详情"
                  })
                })]
              }, z.row))
            })]
          }), !Xe.length && (0, V.jsx)("p", {
            className: "notice",
            children: "当前工作表暂无符合条件的记录。"
          })]
        }), m !== "weekly" && (0, V.jsxs)("div", {
          className: "tablefoot",
          children: ["显示 ", Xe.length, " 条 · 点击单元格编辑 · 合并单元格保存时同步更新同组记录"]
        }), fe && (0, V.jsx)("div", {
          className: "overlay centeredOverlay",
          onClick: () => w(null),
          children: (0, V.jsxs)("section", {
            className: "drawer largeDialog",
            role: "dialog",
            "aria-modal": "true",
            "aria-label": "项目进度详情",
            onClick: z => z.stopPropagation(),
            children: [(0, V.jsxs)("div", {
              className: "drawerhead",
              children: [(0, V.jsxs)("h2", {
                children: [R.name, t === 7 ? " · 第" + fe.row + "行" : " · 详情"]
              }), (0, V.jsx)("button", {
                className: "btn small",
                onClick: () => w(null),
                children: "关闭"
              })]
            }), (0, V.jsx)("dl", {
              className: "drawerbody progressBookDetail",
              children: [N && (0, V.jsxs)("div", {
                children: [(0, V.jsx)("dt", {
                  children: "瓶颈原因"
                }), (0, V.jsx)("dd", {
                  children: Dt(fe.row, "bottleneck")
                })]
              }), ...R.columns.map(z => (0, V.jsxs)("div", {
                children: [(0, V.jsx)("dt", {
                  children: z.label
                }), (0, V.jsx)("dd", {
                  children: Nt(fe, z, [fe.row])
                })]
              }, z.index))]
            })]
          })
        })]
      }, JSON.stringify([R.name, y, v, fe?.row]))]
    }), P]
  });
}
