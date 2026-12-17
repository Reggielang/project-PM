// 事项与记录详情。
var Gi = $(kt());
var Q = $(he());
function og({
  value: e,
  onChange: t,
  suggestions: a = []
}) {
  let [l, n] = (0, Gi.useState)("");
  function r() {
    let u = l.split(/[、,，;；\n]+/).map(A => A.trim()).filter(Boolean);
    t([...new Set([...e, ...u])]), n("");
  }
  return (0, Q.jsxs)("div", {
    className: "peopleEditor",
    children: [(0, Q.jsx)("div", {
      className: "owners",
      children: e.map(u => (0, Q.jsxs)("span", {
        className: "personChip",
        children: [u, (0, Q.jsx)("button", {
          type: "button",
          "aria-label": "移除责任人" + u,
          onClick: () => t(e.filter(A => A !== u)),
          children: (0, Q.jsx)(tl, {
            size: 12
          })
        })]
      }, u))
    }), (0, Q.jsxs)("div", {
      className: "peopleInput",
      children: [(0, Q.jsx)("input", {
        "aria-label": "添加责任人姓名",
        list: "peopleSuggestions",
        placeholder: "输入姓名，支持用顿号分隔多人",
        value: l,
        onChange: u => n(u.target.value),
        onKeyDown: u => {
          u.key === "Enter" && (u.preventDefault(), r());
        }
      }), (0, Q.jsxs)("button", {
        type: "button",
        className: "btn small",
        onClick: r,
        children: [(0, Q.jsx)(Pa, {
          size: 12
        }), "添加"]
      })]
    }), (0, Q.jsx)("datalist", {
      id: "peopleSuggestions",
      children: a.filter(u => !e.includes(u)).map(u => (0, Q.jsx)("option", {
        value: u
      }, u))
    }), (0, Q.jsx)("small", {
      children: "输入姓名后点击添加；点击姓名旁 × 可移除。"
    })]
  });
}
function qu({
  record: e,
  kind: t,
  busy: a,
  onSave: l,
  canManage: n = !0,
  suggestions: r = [],
  isNew: u = !1,
  hideFeedback: A = !1
}) {
  let o = t === "projects" ? ["name", "department", "owners", "notes"] : t === "goals" ? ["name", "title", "department", "owners", "planStart", "due", "actual", "forecast", "update", "notes"] : t === "engineering" ? ["title", "department", "owners", "dueRaw", "due", "forecast", "state", "update", "risk", "notes"] : ["content", "department", "owners", "priority", "title", "informationSource", "assessment", "due", "forecast", "state", "progress", "update", "notes"],
    [d, f] = (0, Gi.useState)(() => Object.fromEntries(o.map(L => [L, L === "owners" ? [...(e.owners || [])] : L === "state" ? e.state || "待反馈" : L === "progress" ? e.progress ?? "" : e[L] ?? ""]))),
    [p, c] = (0, Gi.useState)("");
  function m(L, v) {
    f(h => ({
      ...h,
      [L]: v
    }));
  }
  function x(L, v, h = "text", S = !1) {
    return (0, Q.jsxs)("div", {
      className: "formfield " + (S ? "full" : ""),
      children: [(0, Q.jsx)("label", {
        htmlFor: "edit-" + L,
        children: v
      }), h === "textarea" ? (0, Q.jsx)("textarea", {
        id: "edit-" + L,
        rows: L === "content" ? 5 : 3,
        value: d[L],
        onChange: w => m(L, w.target.value),
        required: L === "content"
      }) : (0, Q.jsx)("input", {
        id: "edit-" + L,
        type: h,
        value: d[L],
        onChange: w => m(L, w.target.value),
        min: h === "number" ? 0 : void 0,
        max: L === "progress" ? 100 : void 0,
        required: ["name", "title"].includes(L) && t !== "tasks" && t !== "engineering"
      })]
    }, L);
  }
  function y(L) {
    L.preventDefault(), c("");
    let v = {};
    for (let h of o) {
      if (A && h === "update" || !n && !["update", "forecast", "state", "progress", "notes"].includes(h)) continue;
      let S = h === "progress" ? d[h] === "" ? null : Number(d[h]) : d[h];
      (u || JSON.stringify(S) !== JSON.stringify(e[h] ?? (h === "owners" ? [] : h === "progress" ? null : ""))) && (v[h] = S);
    }
    if (n && d.owners?.some(h => !h.trim())) return c("请填写有效的责任人姓名");
    if (!Object.keys(v).length) return c("请先修改需要更新的内容");
    l(v);
  }
  return (0, Q.jsxs)("form", {
    className: "editform",
    onSubmit: y,
    children: [(0, Q.jsx)("h3", {
      children: u ? "填写新事项" : t === "projects" ? "编辑项目基础信息" : "编辑信息与进度"
    }), (0, Q.jsxs)("div", {
      className: "formgrid",
      children: [n && (0, Q.jsxs)(Q.Fragment, {
        children: [t === "tasks" ? (0, Q.jsxs)(Q.Fragment, {
          children: [x("content", "事项内容", "textarea", !0), x("title", "事项分类 / 主题"), (0, Q.jsxs)("div", {
            className: "formfield",
            children: [(0, Q.jsx)("label", {
              htmlFor: "edit-priority",
              children: "重要级别（1 最高）"
            }), (0, Q.jsxs)("select", {
              id: "edit-priority",
              value: d.priority,
              onChange: L => m("priority", L.target.value),
              children: [(0, Q.jsx)("option", {
                value: "",
                disabled: !0,
                children: "未标记"
              }), al.map(L => (0, Q.jsx)("option", {
                children: L
              }, L))]
            })]
          }), (e.taskKind || e.kind) === "日常事项" && x("informationSource", "来源（邮件、会议、指令等）", "text", !0), (0, Q.jsxs)("div", {
            className: "formfield",
            children: [(0, Q.jsx)("label", {
              htmlFor: "edit-assessment",
              children: "是否纳入绩效考核"
            }), (0, Q.jsxs)("select", {
              id: "edit-assessment",
              value: d.assessment,
              onChange: L => m("assessment", L.target.value),
              children: [(0, Q.jsx)("option", {
                value: "",
                children: "未标记"
              }), (0, Q.jsx)("option", {
                children: "是"
              }), (0, Q.jsx)("option", {
                children: "否"
              })]
            })]
          })]
        }) : (0, Q.jsxs)(Q.Fragment, {
          children: [t !== "engineering" && x("name", "项目名称", "text", !0), t !== "projects" && x("title", t === "goals" ? "年度目标" : "工程事项内容", "textarea", !0)]
        }), x("department", t === "goals" || t === "projects" ? "牵头科室 / 责任部门" : "责任部门", "text", !0), (0, Q.jsxs)("div", {
          className: "formfield full",
          children: [(0, Q.jsx)("label", {
            children: "责任人（可新增 / 移除）"
          }), (0, Q.jsx)(og, {
            value: d.owners,
            onChange: L => m("owners", L),
            suggestions: r
          })]
        }), t === "goals" && x("planStart", "计划完成（最早）", "date"), t !== "projects" && x("due", "计划完成日期（调整会记录变更）", "date"), t === "engineering" && x("dueRaw", "计划时间原文（可填月份或说明）")]
      }), t !== "projects" && (0, Q.jsxs)(Q.Fragment, {
        children: [t !== "goals" && (0, Q.jsxs)("div", {
          className: "formfield",
          children: [(0, Q.jsx)("label", {
            htmlFor: "edit-state",
            children: "当前状态"
          }), (0, Q.jsx)("select", {
            id: "edit-state",
            value: d.state,
            onChange: L => m("state", L.target.value),
            children: ["待反馈", "进行中", "受阻", "已完成", ...(t !== "tasks" || (e.taskKind || e.kind) === "日常事项" ? ["已关闭"] : [])].map(L => (0, Q.jsx)("option", {
              children: L
            }, L))
          })]
        }), t === "tasks" && x("progress", "完成进度（0—100%）", "number"), x("forecast", "最新预计完成日期", "date"), t === "goals" && x("actual", "实际完成日期", "date"), !A && x("update", "最新反馈 / 完成依据", "textarea", !0), t === "engineering" && x("risk", "瓶颈问题", "textarea", !0)]
      }), x("notes", "备注", "textarea", !0)]
    }), p && (0, Q.jsx)("p", {
      role: "alert",
      className: "formError",
      children: p
    }), (0, Q.jsx)("div", {
      className: "formactions",
      children: (0, Q.jsxs)("button", {
        type: "submit",
        className: "btn primary",
        disabled: a,
        children: [(0, Q.jsx)(or, {
          size: 14
        }), a ? "正在保存…" : u ? "新增事项" : "保存更新"]
      })
    })]
  });
}
var yr = $(kt());
