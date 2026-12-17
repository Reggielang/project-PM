// 数据中心和底单预览。
var W = $(he());
function Rp({
  data: e,
  onRefresh: t,
  notify: a
}) {
  let l = (0, yr.useRef)(null),
    [n, r] = (0, yr.useState)(1),
    [u, A] = (0, yr.useState)(null),
    [o, d] = (0, yr.useState)(!1),
    [f, p] = (0, yr.useState)(!1);
  function c(S, w) {
    let k = URL.createObjectURL(new Blob([w], {
        type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
      })),
      E = document.createElement("a");
    E.href = k, E.download = S, E.click(), setTimeout(() => URL.revokeObjectURL(k), 1e3);
  }
  async function m(S, w, k = !1) {
    p(!0);
    try {
      let E = new Uint8Array(await S.arrayBuffer()),
        b = M2(Ep(), w, E, S.name, k);
      A({
        plan: b,
        file: S
      }), d(k);
    } catch (E) {
      a(E.message);
    } finally {
      p(!1);
    }
  }
  async function x() {
    if (u) {
      p(!0);
      try {
        n3(u.plan), A(null), await t(), a("底单已导入，项目汇总、优先顺序和关联事项已更新");
      } catch (S) {
        a(S.message);
      } finally {
        p(!1);
      }
    }
  }
  function y(S) {
    try {
      let w = q2(Ep(), S);
      c(w.name, w.bytes), a("底单已导出，包含当前进度与系统记录ID");
    } catch (w) {
      a(w.message);
    }
  }
  let L = {
      code: "项目代码",
      name: "项目名称",
      title: "年度目标/事项",
      category: "大类",
      subtype: "子类",
      department: "责任部门",
      owners: "责任人",
      actual: "实际完成日期",
      due: "计划日期",
      dueRaw: "原计划时间",
      planStart: "计划最早完成",
      update: "进度反馈",
      progress: "完成进度",
      state: "状态",
      notes: "备注",
      forecast: "最新预计完成",
      assessment: "是否纳入绩效考核",
      priority: "优先顺序",
      history: "历史反馈",
      reason: "延期原因",
      measures: "研发措施",
      siteMeasures: "基地措施",
      sourceStatus: "原表状态",
      sourceOnTime: "原表按期标记",
      departmentBasis: "部门补充依据",
      departmentInferred: "部门待复核",
      kpi: "KPI分组"
    },
    v = S => Array.isArray(S) ? S.join("、") : S && typeof S == "object" ? JSON.stringify(S) : String(S ?? "空"),
    h = S => S === 1 ? `${e.projects.length}个项目 / ${e.goals.length}条目标` : S === 2 ? `${e.projects.filter(w => w.priority.rank != null).length}个项目已匹配` : S === 3 ? `${e.deviations.length}条` : S === 7 ? `${e.engineering.length}条` : `${e.tasks.filter(w => w.kind === (S === 4 ? "研发月例会" : S === 5 ? "生产月例会" : "日常事项")).length}条`;
  return (0, W.jsxs)("section", {
    className: "panel",
    children: [(0, W.jsxs)("div", {
      className: "panelhead",
      children: [(0, W.jsx)("h2", {
        children: "数据底单导入与导出"
      }), (0, W.jsx)("small", {
        children: "支持标准 .xlsx · 导入前预览 · 确认后更新"
      })]
    }), (0, W.jsx)("input", {
      ref: l,
      hidden: !0,
      type: "file",
      accept: ".xlsx",
      onChange: S => {
        S.target.files?.[0] && m(S.target.files[0], n), S.target.value = "";
      }
    }), (0, W.jsx)("div", {
      className: "tablewrap",
      children: (0, W.jsxs)("table", {
        className: "dataTable",
        children: [(0, W.jsx)("thead", {
          children: (0, W.jsxs)("tr", {
            children: [(0, W.jsx)("th", {
              children: "底单"
            }), (0, W.jsx)("th", {
              children: "当前数量"
            }), (0, W.jsx)("th", {
              children: "最近导入"
            }), (0, W.jsx)("th", {
              children: "操作"
            })]
          })
        }), (0, W.jsx)("tbody", {
          children: hp.map((S, w) => {
            let k = e.sources?.find(E => E.index === w + 1);
            return (0, W.jsxs)("tr", {
              children: [(0, W.jsxs)("td", {
                children: [(0, W.jsx)(tA, {
                  size: 14,
                  style: {
                    display: "inline",
                    verticalAlign: "middle",
                    marginRight: 8,
                    color: "#5a8c80"
                  }
                }), "附件", w + 1, " · ", S]
              }), (0, W.jsx)("td", {
                children: h(w + 1)
              }), (0, W.jsxs)("td", {
                className: "muted",
                style: {
                  fontSize: 11
                },
                children: [k?.importedAt?.slice(0, 10) || "初始资料", (0, W.jsx)("div", {
                  style: {
                    fontSize: 9
                  },
                  children: k?.name
                })]
              }), (0, W.jsx)("td", {
                children: (0, W.jsxs)("div", {
                  className: "actions",
                  children: [(0, W.jsxs)("button", {
                    className: "btn small",
                    disabled: f,
                    onClick: () => {
                      r(w + 1), l.current?.click();
                    },
                    children: [(0, W.jsx)(AA, {
                      size: 12
                    }), "导入底单"]
                  }), (0, W.jsxs)("button", {
                    className: "btn small",
                    onClick: () => y(w + 1),
                    children: [(0, W.jsx)(Ra, {
                      size: 12
                    }), "导出底单"]
                  })]
                })
              })]
            }, w);
          })
        })]
      })
    }), (0, W.jsx)("div", {
      className: "tablefoot",
      children: (0, W.jsx)("span", {
        children: "更新与新增记录；未出现在导入底单中的原有事项继续保留。导出底单含系统记录ID，建议沿用，便于准确回填。"
      })
    }), (0, W.jsxs)("div", {
      className: "notice",
      style: {
        margin: "0 18px 18px"
      },
      children: [(0, W.jsx)(ha, {
        size: 16
      }), (0, W.jsxs)("div", {
        children: ["每次只更新所选底单。优先按系统记录ID匹配；无ID时按项目代码＋年度目标或事项序号匹配。重复且无法唯一识别的记录会提示处理。导出保留工作表与原列结构，补充在线字段；数据行合并单元格展开。", (0, W.jsx)("br", {}), "导入前可先导出JSON备份；公式请先在Excel中计算并保存。更改仍只保存在当前浏览器，换电脑使用需导入备份。"]
      })]
    }), u && (0, W.jsx)("div", {
      className: "overlay",
      style: {
        justifyContent: "center"
      },
      children: (0, W.jsxs)("div", {
        className: "sharewrap",
        role: "dialog",
        "aria-modal": "true",
        "aria-label": "底单导入预览",
        style: {
          maxWidth: 700
        },
        children: [(0, W.jsxs)("div", {
          className: "actions",
          style: {
            justifyContent: "space-between"
          },
          children: [(0, W.jsx)("h2", {
            children: "底单导入预览"
          }), (0, W.jsx)("button", {
            className: "iconbtn",
            onClick: () => A(null),
            "aria-label": "取消导入",
            children: (0, W.jsx)(tl, {
              size: 18
            })
          })]
        }), (0, W.jsx)("p", {
          className: "subtitle",
          style: {
            marginTop: 12
          },
          children: u.plan.name
        }), (0, W.jsxs)("div", {
          className: "detailgrid",
          children: [(0, W.jsxs)("div", {
            className: "detailfield",
            children: ["新增 ", (0, W.jsx)("strong", {
              children: u.plan.stats.added
            }), " 条"]
          }), (0, W.jsxs)("div", {
            className: "detailfield",
            children: ["更新 ", (0, W.jsx)("strong", {
              children: u.plan.stats.updated
            }), " 条"]
          }), (0, W.jsxs)("div", {
            className: "detailfield",
            children: ["无变化 ", (0, W.jsx)("strong", {
              children: u.plan.stats.unchanged
            }), " 条"]
          }), (0, W.jsxs)("div", {
            className: "detailfield",
            children: ["优先顺序变化 ", (0, W.jsx)("strong", {
              children: u.plan.stats.priorityAffected
            }), " 条目标"]
          })]
        }), (0, W.jsxs)("label", {
          style: {
            fontSize: 12,
            display: "flex",
            gap: 8,
            alignItems: "center"
          },
          children: [(0, W.jsx)("input", {
            type: "checkbox",
            checked: o,
            onChange: S => m(u.file, u.plan.n, S.target.checked)
          }), "用导入底单中的空白单元格覆盖当前值（默认不覆盖）"]
        }), u.plan.samples.length > 0 && (0, W.jsx)("div", {
          style: {
            maxHeight: 240,
            overflow: "auto",
            marginTop: 15
          },
          children: u.plan.samples.map((S, w) => (0, W.jsxs)("div", {
            className: "historyitem",
            children: [(0, W.jsxs)("small", {
              children: [S.fields === "新增记录" ? "新增" : "更新", " · ", S.label]
            }), S.before && (0, W.jsxs)("p", {
              style: {
                margin: "5px 0",
                fontSize: 10
              },
              children: ["变化字段：", S.fields.split("、").map(k => L[k] || k).join("、")]
            }), S.before && S.fields.split("、").slice(0, 3).map(k => (0, W.jsxs)("div", {
              style: {
                fontSize: 10,
                lineHeight: 1.8,
                color: "#536c65",
                marginTop: 5
              },
              children: [L[k] || k, "：", (0, W.jsx)("span", {
                title: v(S.before[k]),
                children: v(S.before[k]).slice(0, 75)
              }), " → ", (0, W.jsx)("span", {
                style: {
                  color: "#3b6b60"
                },
                title: v(S.after[k]),
                children: v(S.after[k]).slice(0, 75)
              })]
            }, k))]
          }, w))
        }), (0, W.jsxs)("div", {
          className: "shareWarning",
          children: ["已删除事项会跳过（本次 ", u.plan.stats.skippedDeleted || 0, " 条），如需重新纳入请先在“已删除事项”恢复。确认后更新该底单对应数据，页面统计会同步重新计算。未导入的其他底单保持原值；此操作可通过导入之前导出的JSON备份恢复。"]
        }), (0, W.jsxs)("div", {
          className: "formactions actions",
          children: [(0, W.jsx)("button", {
            className: "btn",
            onClick: () => A(null),
            children: "取消"
          }), (0, W.jsxs)("button", {
            className: "btn primary",
            disabled: f,
            onClick: x,
            children: [(0, W.jsx)(or, {
              size: 14
            }), f ? "正在处理…" : "确认导入并更新"]
          })]
        })]
      })
    })]
  });
}
var r3 = e => String(e ?? "").replace(/（/g, "(").replace(/）/g, ")").replace(/\s+/g, "");
function u3(e) {
  let t = [...e].sort((x, y) => (x.source?.row ?? 99999) - (y.source?.row ?? 99999)),
    a = Array.from(new Set(t.map(x => r3(x.title)))),
    l = ["获得批件", "获批", "完成发补(制剂)", "完成发补(原料药)"],
    n = [...l, ...a.filter(x => !l.includes(x))],
    r = x => {
      let y = n.indexOf(r3(x.title));
      return y < 0 ? n.length : y;
    },
    u = x => x.source?.row ?? 99999,
    A = x => typeof x.priority?.rank == "number" ? x.priority.rank : 99999,
    o = (x, y) => r(x) - r(y) || A(x) - A(y) || u(x) - u(y) || String(x.id).localeCompare(String(y.id)),
    d = (x, y) => r(x) - r(y) || String(x.due || "9999").localeCompare(String(y.due || "9999")) || o(x, y),
    f = new Map();
  for (let x of t) {
    let y = f.get(x.code) || [];
    y.push(x), f.set(x.code, y);
  }
  let p = x => [...(f.get(x.code) || [])].sort(o)[0];
  return {
    compareGoals: o,
    compareGoalsByDate: d,
    compareProjects: (x, y) => {
      let L = p(x),
        v = p(y);
      return !L || !v ? L ? -1 : v ? 1 : String(x.code).localeCompare(String(y.code)) : o(L, v);
    },
    projectLabel: x => p(x)?.title || "未分组",
    group: r
  };
}
