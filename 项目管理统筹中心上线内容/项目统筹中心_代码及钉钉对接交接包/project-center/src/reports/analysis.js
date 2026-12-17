// 进度和风险的本地统计与建议。
function Cn(e, t) {
  let a = e.filter(A => ea(A.status) || !!A.actual && A.actual <= t),
    l = new Set(a.map(A => A.id)),
    n = e.filter(A => !l.has(A.id)),
    r = n.filter(A => A.due && A.due < t || /延期|滞后/.test(A.status)).sort((A, o) => (A.due || "9999").localeCompare(o.due || "9999")),
    u = n.filter(A => A.bottleneck || /受阻|暂停|卡点|瓶颈/.test(A.status));
  return {
    total: e.length,
    done: a.length,
    late: r,
    blocked: u,
    missingDates: n.filter(A => !A.due).length
  };
}
function Fc(e) {
  return e && /受阻|卡点|瓶颈|暂停|停滞|未解决|不具备/.test(e) && !/^\s*(?:无|暂无|已解决|已解除)/.test(e) ? e : "";
}
var de = $(he());
function a2(e) {
  return e.filter(t => t.state !== "已关闭").map(t => ({
    id: t.id,
    name: t.content || t.title,
    status: t.state || "",
    due: dA(t.forecast, t.due, t.dueRaw),
    owner: t.owners?.join("、")
  }));
}
function l2(e, t) {
  return e.map(a => ({
    id: a.id,
    name: [a.code, a.title].filter(Boolean).join(" · "),
    due: a.due,
    actual: a.actual,
    status: rt(a, t),
    owner: a.department || a.owners?.join("、")
  }));
}
var e2 = (e, t) => t ? (e * 100 / t).toFixed(1) + "%" : "—";
function vS(e, t) {
  return e.map(a => {
    let l = Cn(a.rows, t),
      n = new Set(l.late.map(u => u.id)),
      r = a.rows.filter(u => u.due || n.has(u.id)).length;
    return {
      ...a,
      ...l,
      assessable: r
    };
  });
}
function hS(e, t) {
  let a = e.flatMap(p => p.late).sort((p, c) => (p.due || "9999").localeCompare(c.due || "9999")),
    l = e.flatMap(p => p.blocked),
    n = e.reduce((p, c) => p + c.missingDates, 0),
    r = e.reduce((p, c) => p + c.total, 0),
    u = p => p.slice(0, 3).map(c => c.name.replace(/\s+/g, " ").trim()).map(c => c.length > 38 ? c.slice(0, 38) + "…" : c).join("、"),
    A = a.filter(p => p.due && Date.parse(t) - Date.parse(p.due) >= 60 * 864e5),
    o = new Map();
  for (let p of a) for (let c of new Set((p.owner || "").split(/[、，]/).map(m => m.trim()).filter(Boolean))) o.set(c, (o.get(c) || 0) + 1);
  let d = [...o].sort((p, c) => c[1] - p[1]).filter(([, p]) => p >= 2).slice(0, 3),
    f = [];
  return A.length ? f.push({
    label: "升级督办",
    text: "有 " + A.length + " 项已滞后至少 60 天（" + u(A) + "）。请责任团队给出卡点、所需支持和可承诺的新完成日，提交例会协调。"
  }) : a.length && f.push({
    label: "滞后纠偏",
    text: "优先跟进 " + u(a) + "，复核剩余工作和依赖方，确定下一节点及复核时间。"
  }), l.length && f.push({
    label: "受阻处理",
    text: "当前有 " + l.length + " 项受阻（" + u(l) + "）。逐项明确需协调的决策、协同人和解阻期限。"
  }), d.length && f.push({
    label: "协调资源",
    text: "滞后集中在 " + d.map(([p, c]) => p + "（" + c + " 项）").join("、") + "，建议集中核对工作量与依赖，优先保障关键节点。"
  }), n && f.push({
    label: "补齐计划",
    text: n + " 项未完成工作缺少有效日期。请补充预计完成日，纳入后续预警。"
  }), r && !f.length && f.push({
    label: "跟进建议",
    text: "按当前数据未发现滞后、受阻或未填日期的未完成项。继续跟进下一批到期节点，完成后及时更新结果。"
  }), f;
}
function cr({
  scope: e,
  asOf: t,
  groups: a = [],
  notes: l = [],
  facts: n = []
}) {
  let [r, u] = (0, t2.useState)(""),
    A = vS(a, t),
    o = [...hS(A, t), ...l];
  return (0, de.jsxs)("section", {
    className: "panel moduleAnalysis",
    "aria-label": "AI 分析",
    children: [(0, de.jsxs)("div", {
      className: "panelhead",
      children: [(0, de.jsxs)("div", {
        children: [(0, de.jsxs)("h2", {
          children: [(0, de.jsx)(Ar, {
            size: 16,
            "aria-hidden": "true"
          }), " AI 分析 ", (0, de.jsx)("span", {
            className: "badge gray",
            children: "本地规则"
          })]
        }), (0, de.jsxs)("small", {
          children: [e, " · 截至 ", t]
        })]
      }), (0, de.jsxs)("button", {
        className: "btn small",
        type: "button",
        onClick: () => u(new Date().toLocaleTimeString("zh-CN", {
          timeZone: "Asia/Shanghai",
          hour12: !1
        })),
        children: [(0, de.jsx)(Dl, {
          size: 14
        }), "重新分析"]
      })]
    }), (0, de.jsxs)("div", {
      className: "moduleAnalysisBody",
      children: [n.length > 0 && (0, de.jsx)("div", {
        className: "analysisFacts",
        children: n.map(d => (0, de.jsxs)("span", {
          children: [d.label, " ", (0, de.jsx)("strong", {
            children: d.value
          })]
        }, d.label))
      }), A.length > 0 && (0, de.jsx)("div", {
        className: "analysisTable",
        children: (0, de.jsxs)("table", {
          className: "dataTable",
          children: [(0, de.jsx)("thead", {
            children: (0, de.jsxs)("tr", {
              children: [(0, de.jsx)("th", {
                children: "分析范围"
              }), (0, de.jsx)("th", {
                children: "总数"
              }), (0, de.jsx)("th", {
                children: "完成率"
              }), (0, de.jsx)("th", {
                children: "当前滞后率"
              }), (0, de.jsx)("th", {
                children: "受阻"
              }), (0, de.jsx)("th", {
                children: "未完成待补日期"
              })]
            })
          }), (0, de.jsx)("tbody", {
            children: A.map(d => (0, de.jsxs)("tr", {
              children: [(0, de.jsx)("th", {
                scope: "row",
                children: d.label
              }), (0, de.jsx)("td", {
                children: d.total
              }), (0, de.jsxs)("td", {
                children: [e2(d.done, d.total), " ", (0, de.jsxs)("small", {
                  children: ["（", d.done, "/", d.total, "）"]
                })]
              }), (0, de.jsxs)("td", {
                className: d.late.length ? "analysisLate" : void 0,
                children: [e2(d.late.length, d.assessable), " ", (0, de.jsxs)("small", {
                  children: ["（", d.late.length, "/", d.assessable, "）"]
                })]
              }), (0, de.jsx)("td", {
                children: d.blocked.length
              }), (0, de.jsx)("td", {
                children: d.missingDates
              })]
            }, d.label))
          })]
        })
      }), o.length > 0 && (0, de.jsx)("ul", {
        children: o.map(({
          label: d,
          text: f
        }) => (0, de.jsxs)("li", {
          children: [(0, de.jsxs)("strong", {
            children: [d, "　"]
          }), f]
        }, d))
      }), A.length > 0 && (0, de.jsx)("p", {
        className: "muted",
        children: "完成率 = 已完成 ÷ 总数。当前滞后率 = 未完成且已逾期或明确标记滞后 ÷ 可判定项（有有效日期或滞后标记）。"
      }), r && (0, de.jsxs)("p", {
        className: "muted",
        role: "status",
        children: ["已于 ", r, " 重新分析。"]
      })]
    })]
  });
}
