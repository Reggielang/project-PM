// 表内编辑、人员信息与反馈展示。
var pr = $(he());
function Tt({
  text: e,
  styles: t
}) {
  let a = 0,
    l = t.map(({
      start: n,
      end: r,
      bold: u,
      color: A
    }) => {
      let o = e.slice(a, n);
      return a = r, (0, pr.jsxs)("span", {
        children: [o, (0, pr.jsx)("span", {
          style: {
            fontWeight: u ? 700 : void 0,
            color: A ? fA[A]?.fill : void 0
          },
          children: e.slice(n, r)
        })]
      }, n);
    });
  return (0, pr.jsxs)(pr.Fragment, {
    children: [l, e.slice(a)]
  });
}
var pe = $(he()),
  LS = {
    projectCell: {
      label: "项目进度",
      type: "textarea"
    },
    projectShortCell: {
      label: "项目进度",
      type: "text"
    },
    projectStatus: {
      label: "状态",
      type: "select"
    },
    projectParent: {
      label: "调整层级",
      type: "select"
    },
    priority: {
      label: "重要级别",
      type: "select"
    },
    content: {
      label: "事项",
      type: "textarea"
    },
    informationSource: {
      label: "来源说明",
      type: "text"
    },
    department: {
      label: "责任部门",
      type: "textarea"
    },
    owners: {
      label: "责任人",
      type: "textarea"
    },
    forecast: {
      label: "预计完成",
      type: "date"
    },
    goalDate: {
      label: "日期",
      type: "date"
    },
    state: {
      label: "状态",
      type: "select"
    },
    progress: {
      label: "进度",
      type: "number"
    },
    update: {
      label: "最新反馈",
      type: "textarea"
    },
    assessment: {
      label: "是否纳入绩效考核",
      type: "select"
    }
  },
  A2 = (0, ft.createContext)(null);
function Ul({
  children: e
}) {
  let [t, a] = (0, ft.useState)(null);
  return (0, pe.jsx)(A2.Provider, {
    value: {
      active: t,
      setActive: a
    },
    children: e
  });
}
function wS(e, t) {
  return t === "owners" ? e.owners.join("、") : t === "state" ? e.state || "待反馈" : String(e[t] ?? "");
}
function $c(e, t) {
  return e === "owners" ? [...new Set(t.split(/[、,，;；\n]+/).map(a => a.trim()).filter(Boolean))] : e === "progress" ? t === "" ? null : Number(t) : t;
}
function ut({
  record: e,
  field: t,
  allowed: a,
  save: l,
  children: n,
  fieldLabel: r,
  affectedRows: u,
  formatting: A,
  selectOptions: d
}) {
  let f = (0, ft.useId)(),
    p = (0, ft.useContext)(A2),
    [c, m] = (0, ft.useState)(""),
    [x, y] = (0, ft.useState)([]),
    [L, v] = (0, ft.useState)({
      value: "",
      version: 0,
      styles: []
    }),
    h = (0, ft.useRef)(null),
    S = (0, ft.useRef)(null),
    w = (0, ft.useRef)(null),
    k = (0, ft.useRef)(!1),
    [E, b] = (0, ft.useState)(""),
    [I, O] = (0, ft.useState)(!1),
    {
      label: g,
      type: R
    } = LS[t],
    N = r || g,
    se = p?.active === f;
  (0, ft.useLayoutEffect)(() => {
    if (!a) return;
    if (!se) {
      if (k.current) {
        w.current?.focus({
          preventScroll: true
        });
        k.current = false;
      }
      return;
    }
    const form = S.current;
    if (!form) return;
    const area = form.closest(".tablewrap");
    function alignEditor() {
      form.style.setProperty("--edit-shift", "0px");
      if (!area) return;
      const box = form.getBoundingClientRect(),
        limits = area.getBoundingClientRect();
      const limit = Math.min(limits.left + area.clientWidth, window.innerWidth) - 12;
      const left = Math.max(limits.left, 0) + 12;
      const shift = Math.min(0, limit - box.right);
      form.style.setProperty("--edit-shift", Math.min(0, Math.max(left - box.left, shift)) + "px");
    }
    alignEditor();
    form.querySelector("textarea,input,select")?.focus({
      preventScroll: true
    });
    if (area && form.getBoundingClientRect().bottom > area.getBoundingClientRect().bottom - 12) form.scrollIntoView({
      block: "nearest",
      inline: "nearest"
    });
    alignEditor();
    k.current = true;
    window.addEventListener("resize", alignEditor);
    area?.addEventListener("scroll", alignEditor, {
      passive: true
    });
    return () => {
      window.removeEventListener("resize", alignEditor);
      area?.removeEventListener("scroll", alignEditor);
    };
  }, [se, a]);
  if (!a) return (0, pe.jsx)(pe.Fragment, {
    children: n
  });
  if (!se) return (0, pe.jsx)("button", {
    type: "button",
    ref: w,
    className: "inlineTaskValue",
    title: "点击编辑" + N,
    "aria-disabled": p.active !== null,
    onClick: B => {
      if (B.stopPropagation(), p.active !== null) return;
      let Le = wS(e, t);
      v({
        value: Le,
        version: e.version || 0,
        styles: A || [],
        cellWidth: B.currentTarget.closest("td,dd")?.clientWidth || B.currentTarget.clientWidth || 0
      }), m(Le), y(A || []), b(""), p.setActive(f);
    },
    children: n
  });
  let _ = JSON.stringify($c(t, c)) !== JSON.stringify($c(t, L.value)) || A !== void 0 && JSON.stringify(x) !== JSON.stringify(L.styles);
  function fe(B) {
    A !== void 0 && y(Li(c, B, x)), m(B);
  }
  function Re(B) {
    let Le = h.current;
    if (!Le || !c) return;
    let ra = Le.selectionStart ?? 0,
      Vt = Le.selectionEnd ?? 0,
      Nt = Vt > ra ? ra : 0,
      Dt = Vt > ra ? Vt : c.length;
    y(n2(c, x, Nt, Dt, B)), Le.focus(), Le.setSelectionRange(Nt, Dt);
  }
  async function D() {
    if (!I) {
      if (!_) {
        p.setActive(null);
        return;
      }
      O(!0), b("");
      try {
        await l(e.id, L.version, {
          [t]: $c(t, c)
        }, A !== void 0 ? x : void 0), p.setActive(null);
      } catch (B) {
        b(B instanceof Error ? B.message : "保存失败，请重试");
      } finally {
        O(!1);
      }
    }
  }
  let J = t === "priority" ? ["", ...al] : t === "projectStatus" ? pA : t === "state" ? ["待反馈", "进行中", "受阻", "已完成", ...(e.kind === "日常事项" ? ["已关闭"] : [])] : ["", "是", "否"],
    re = {
      value: c,
      disabled: I,
      "aria-label": N
    },
    Y = R === "textarea",
    F = t === "owners" || t === "department" || /负责[人部门]|责任[人部门]|牵头科室/.test(N),
    cellWidth = L.cellWidth || 0,
    preferred = Y ? F ? Math.min(400, Math.max(265, 220 + L.value.length * 5)) : Math.min(560, Math.max(380, 318 + L.value.length * 2)) : Math.min(185, Math.max(92, cellWidth + 18)),
    Z = Y ? Math.min(650, Math.max(preferred, cellWidth + 36)) : preferred,
    Be = Math.max(10, Math.floor((Z - 48) / 15)),
    ce = Math.min(11, Math.max(F ? 2 : 3, c.split("\n").reduce((B, Le) => B + Math.max(1, Math.ceil(Le.length / Be)), 0) + 1)),
    ne = {
      "--editor-width": Z + "px"
    },
    Xe = (0, pe.jsxs)("form", {
      ref: S,
      "data-field": t,
      style: ne,
      className: "inlineTaskEditor" + (R === "textarea" ? " inlineTaskLong" : ""),
      onClick: B => B.stopPropagation(),
      onBlur: B => {
        !_ && !I && !B.currentTarget.contains(B.relatedTarget) && p.setActive(null);
      },
      onSubmit: B => {
        B.preventDefault(), D();
      },
      onKeyDown: B => {
        B.nativeEvent.isComposing || B.key === "Escape" && !I && (B.preventDefault(), B.stopPropagation(), p.setActive(null));
      },
      children: [R === "textarea" ? (0, pe.jsx)("textarea", {
        ...re,
        ref: B => {
          h.current = B;
        },
        rows: ce,
        placeholder: t === "owners" ? "多人可用顿号或换行分隔" : void 0,
        required: t === "content",
        onChange: B => fe(B.target.value)
      }) : R === "select" ? (0, pe.jsxs)("select", {
        ...re,
        onChange: B => m(B.target.value),
        children: [t === "projectStatus" && (0, pe.jsx)("option", {
          value: "",
          disabled: !0,
          children: "请选择状态"
        }), d ? d.map(B => (0, pe.jsx)("option", {
          value: B.value,
          children: B.label
        }, B.value)) : J.map(B => (0, pe.jsx)("option", {
          value: B,
          disabled: t === "priority" && !B,
          children: B || "未标记"
        }, B)), !d && c && !J.some(B => B === c) && (0, pe.jsx)("option", {
          value: c,
          disabled: t === "projectStatus",
          children: t === "projectStatus" && c === "已完成" ? "已完成（待确认）" : c
        })]
      }) : (0, pe.jsx)("input", {
        ...re,
        ref: B => {
          h.current = B;
        },
        type: R,
        min: t === "progress" ? 0 : void 0,
        max: t === "progress" ? 100 : void 0,
        step: t === "progress" ? "any" : void 0,
        onChange: B => fe(B.target.value)
      }), A !== void 0 && (0, pe.jsxs)(pe.Fragment, {
        children: [(0, pe.jsxs)("div", {
          className: "inlineTextTools",
          role: "group",
          "aria-label": "文字格式",
          children: [(0, pe.jsx)("button", {
            type: "button",
            className: "btn small",
            disabled: I || !c,
            onMouseDown: B => B.preventDefault(),
            onClick: () => Re("bold"),
            children: (0, pe.jsx)("strong", {
              children: "加粗"
            })
          }), (0, pe.jsxs)("select", {
            "aria-label": "文字颜色",
            value: "",
            disabled: I || !c,
            onChange: B => Re(B.target.value),
            children: [(0, pe.jsx)("option", {
              value: "",
              disabled: !0,
              children: "文字颜色"
            }), Object.entries(fA).map(([B, {
              label: Le
            }]) => (0, pe.jsx)("option", {
              value: B,
              children: Le
            }, B)), (0, pe.jsx)("option", {
              value: "default",
              children: "恢复默认颜色"
            })]
          })]
        }), (0, pe.jsx)("small", {
          children: "选中文字后设置格式，未选择时应用于整段"
        }), !!x.length && (0, pe.jsx)("div", {
          className: "inlineTextPreview",
          "aria-label": "格式预览",
          children: (0, pe.jsx)(Tt, {
            text: c,
            styles: x
          })
        })]
      }), _ && (0, pe.jsxs)("div", {
        className: "inlineTaskActions",
        children: [(0, pe.jsx)("button", {
          type: "submit",
          className: "btn primary small",
          disabled: I,
          children: "保存"
        }), (0, pe.jsx)("button", {
          type: "button",
          className: "btn small",
          disabled: I,
          onClick: () => p.setActive(null),
          children: "取消"
        })]
      }), _ && (u ?? 0) > 1 && (0, pe.jsxs)("small", {
        children: ["保存将同步更新这组 ", u, " 行"]
      }), t === "forecast" && (0, pe.jsx)("small", {
        children: "更新预计日期，原计划保留"
      }), E && (0, pe.jsx)("small", {
        role: "alert",
        children: E
      })]
    });
  return Xe;
}
function o2(e) {
  let t = Array.isArray(e.ownerFeedback) ? e.ownerFeedback : [];
  if (!t.length) return;
  let a = [...t].sort((n, r) => r.at.localeCompare(n.at))[0];
  e.update && e.update !== a.text && (e.history = [...(e.history || []), {
    label: "原有反馈",
    content: e.update
  }]), e.update = a.text, e.textStyles = {
    ...e.textStyles,
    update: a.styles
  }, e.feedbackAt = a.at, e.feedbackBy = a.enteredBy || a.owner;
  let l = new Map(t.map(n => [n.owner, n.enteredBy || n.owner]));
  e.progressHistory = (e.progressHistory || []).map(n => {
    if (!n.label) return n;
    let u = n.label.match(/^(.*?) · (.+)代录$/)?.[2] || l.get(n.label);
    return u ? {
      ...n,
      label: u + "录入"
    } : n;
  }), delete e.ownerFeedback;
}
function bi(e) {
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23"
  }).format(new Date(e));
}
var En = $(he());
function vA({
  task: e,
  save: t,
  inAlert: a = !1
}) {
  let l = e.textStyles?.update || [];
  return (0, En.jsxs)("div", {
    className: "taskFeedbackList",
    children: [(0, En.jsx)(ut, {
      record: e,
      field: "update",
      allowed: !0,
      formatting: l,
      fieldLabel: a ? "反馈最新进度" : void 0,
      save: (n, r, u, A) => t(n, r, u.update, A),
      children: (0, En.jsx)(Tt, {
        text: e.update || "暂无反馈，点击填写",
        styles: l
      })
    }), e.feedbackAt && (0, En.jsxs)("div", {
      className: "taskFeedbackMeta",
      children: [e.feedbackBy && (0, En.jsxs)("strong", {
        children: [e.feedbackBy, "录入"]
      }), (0, En.jsx)("time", {
        dateTime: e.feedbackAt,
        children: bi(e.feedbackAt)
      })]
    })]
  });
}
