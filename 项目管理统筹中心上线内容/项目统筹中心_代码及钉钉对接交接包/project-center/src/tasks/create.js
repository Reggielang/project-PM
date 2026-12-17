// 新增及批量导入事项界面。
var G = $(he()),
  Wl = {
    content: "",
    title: "",
    priority: "",
    department: "",
    owners: "",
    due: "",
    state: "待反馈",
    progress: "",
    update: "",
    assessment: "",
    informationSource: ""
  },
  KS = ["title", "priority", "department", "owners"],
  Vi = () => ({
    draft: {
      ...Wl
    },
    manual: {}
  });
function T2({
  draft: e,
  manual: t
}) {
  let a = p2(e.content),
    l = {
      ...a,
      owners: a.owners.join("、")
    },
    n = {
      ...e
    };
  for (let r of KS) t[r] || (n[r] = l[r]);
  return n;
}
function yp({
  initialKind: e,
  tasks: t,
  trash: a,
  busy: l,
  onCreate: n,
  onCancel: r,
  meetingProjects: u = [],
  initialProject: A = "",
  minutesWorkflow = false
}) {
  let [o, d] = (0, sl.useState)(e),
    [f, p] = (0, sl.useState)(() => Array.from({
      length: 11
    }, Vi)),
    [c, m] = (0, sl.useState)(""),
    [x, y] = (0, sl.useState)(""),
    [L, v] = (0, sl.useState)(""),
    [h, S] = (0, sl.useState)(A),
    [w, k] = (0, sl.useState)(""),
    [E, b] = (0, sl.useState)(""),
    [I, O] = (0, sl.useState)(0),
    g = o === Ge,
    showMinutes = g || minutesWorkflow,
    R = Number(Ru(t, a, o)),
    N = f.filter(D => D.draft.content.trim() && (!showMinutes || D.draft.owners.trim())).length;
  function se(D, J, re) {
    p(Y => Y.map((F, Z) => Z === D ? {
      ...F,
      draft: {
        ...F.draft,
        [J]: re
      },
      manual: {
        ...F.manual,
        [J]: !0
      }
    } : F));
  }
  function _(D) {
    k(D);
    let J = Nc(D);
    O(J.length), p(re => {
      let Y = re.filter(ne => !ne.source && Object.keys(Wl).some(Xe => ne.draft[Xe] !== Wl[Xe])),
        F = new Map(re.filter(ne => ne.source).map(ne => [ne.source, ne])),
        Z = new Set(Y.map(ne => ll(ne.draft.content))),
        ce = [...J.flatMap(ne => {
          let Xe = ll(ne.content);
          return Z.has(Xe) ? [] : [F.get(Xe) || {
            draft: {
              ...Wl,
              content: ne.content,
              department: ne.department,
              owners: ne.owners.join("、")
            },
            manual: {},
            source: Xe
          }];
        }), ...Y];
      return [...ce, ...Array.from({
        length: Math.max(0, 11 - ce.length)
      }, Vi)];
    });
  }
  function fe() {
    m("");
    try {
      let D = Fx(E).map((J, re) => {
        let Y = J.due ? Nl(J.due) : "";
        if (J.due && !Y) throw new Error("第 " + (re + 1) + " 条的预计完成日期无法识别，请使用 YYYY-MM-DD");
        return {
          draft: {
            ...Wl,
            ...J,
            due: Y
          },
          manual: Object.fromEntries(Object.keys(J).map(F => [F, !0]))
        };
      });
      if (!D.length) throw new Error("请粘贴至少一条事项");
      p(J => {
        let re = J.filter(({
            draft: Z
          }) => Object.keys(Wl).some(Be => Z[Be] !== Wl[Be])),
          Y = new Set(re.map(Z => ll(Z.draft.content))),
          F = [...re, ...D.filter(Z => !Y.has(ll(Z.draft.content)))];
        return [...F, ...Array.from({
          length: Math.max(0, J.length - F.length)
        }, Vi)];
      }), b("");
    } catch (D) {
      m(D instanceof Error ? D.message : "无法读取粘贴内容");
    }
  }
  async function Re(D) {
    if (D.preventDefault(), l) return;
    let J = f.findIndex(({
      draft: Y
    }) => !Y.content.trim() && Object.keys(Wl).some(F => F !== "content" && Y[F] !== Wl[F]));
    if (J !== -1) {
      m("序号 " + (R + J) + " 已填写其他字段，请补充事项具体内容。");
      return;
    }
    if (minutesWorkflow) {
      const incomplete = f.findIndex(({
        draft
      }) => draft.content.trim() && !draft.owners.split(/[、,，;；\n]+/).some(owner => owner.trim()));
      if (incomplete !== -1) {
        m("第 " + (R + incomplete) + " 条事项缺少责任人，请补齐或清空该行。");
        return;
      }
      if (!x.trim()) {
        m("请填写会议名称。");
        return;
      }
    }
    if (!N && (minutesWorkflow || !(g && w.trim()))) return;
    let re = f.filter(Y => Y.draft.content.trim() && (!showMinutes || Y.draft.owners.trim())).map(Y => {
      let F = showMinutes ? Y.draft : T2(Y);
      return {
        ...F,
        kind: o,
        ...(minutesWorkflow ? {
          informationSource: [o, x.trim(), L].filter(Boolean).join(" / ")
        } : {}),
        ...(g ? {
          meetingName: x.trim(),
          meetingDate: L,
          meetingSourceKey: Y.source
        } : {}),
        dueRaw: F.due,
        content: F.content.trim(),
        title: F.title || "其他事项",
        owners: F.owners.split(/[、,，;；\n]+/).map(Z => Z.trim()).filter(Boolean),
        progress: F.progress === "" ? null : Number(F.progress)
      };
    });
    m("");
    try {
      await n(o, re, g ? {
        project: h,
        name: x,
        date: L,
        minutes: w
      } : void 0);
    } catch (Y) {
      m(Y instanceof Error ? Y.message : "保存失败，请重试");
    }
  }
  return (0, G.jsxs)("form", {
    className: "newTaskTableForm",
    onSubmit: Re,
    children: [(0, G.jsx)("div", {
      className: "formfield",
      children: (0, G.jsxs)("label", {
        children: ["事项来源", (0, G.jsx)("select", {
          disabled: l,
          value: o,
          onChange: D => d(D.target.value),
          children: (minutesWorkflow ? zn : e === "日常事项" || g ? [e] : ["研发月例会", "生产月例会"]).map(D => (0, G.jsx)("option", {
            children: D
          }, D))
        })]
      })
    }), minutesWorkflow && (0, G.jsx)("p", {
      className: "notice",
      children: "会议纪要整理 Skill 待接入。当前可粘贴已整理的纪要或行动项表格，核对待办后下推。"
    }), showMinutes && (0, G.jsxs)("fieldset", {
      disabled: l,
      className: "projectMeetingForm",
      children: [(0, G.jsxs)("div", {
        className: "formgrid",
        children: [g && (0, G.jsxs)("label", {
          children: ["所属项目", (0, G.jsx)("input", {
            required: !0,
            maxLength: 120,
            list: "special-meeting-projects",
            value: h,
            onChange: D => S(D.target.value)
          }), (0, G.jsx)("datalist", {
            id: "special-meeting-projects",
            children: u.map(D => (0, G.jsx)("option", {
              value: D
            }, D))
          })]
        }), (0, G.jsxs)("label", {
          children: ["会议名称", (0, G.jsx)("input", {
            required: !0,
            maxLength: 120,
            value: x,
            onChange: D => y(D.target.value)
          })]
        }), (0, G.jsxs)("label", {
          children: ["会议日期", (0, G.jsx)("input", {
            type: "date",
            required: !0,
            value: L,
            onChange: D => v(D.target.value)
          })]
        })]
      }), (0, G.jsxs)("label", {
        children: [minutesWorkflow ? "已整理的会议纪要" : "会议纪要正文", (0, G.jsx)("textarea", {
          rows: 4,
          maxLength: 3e4,
          value: w,
          onChange: D => _(D.target.value)
        })]
      }), (0, G.jsx)("p", {
        className: "muted",
        "aria-live": "polite",
        children: w.trim() ? "已识别 " + I + " 条有责任人的事项。" : "在事项后注明责任人，例如「核对清单；---RD 张三」或「责任人：张三」。"
      }), (0, G.jsxs)("label", {
        children: ["粘贴事项", (0, G.jsx)("textarea", {
          rows: 4,
          value: E,
          onChange: D => b(D.target.value),
          placeholder: "可粘贴多行文字，或从 Excel 复制事项表格"
        })]
      }), (0, G.jsx)("p", {
        className: "muted",
        children: "纯文字每行一条。从 Excel 粘贴时可带表头；无表头时按事项、责任人、责任部门、预计完成日期的顺序排列。"
      }), (0, G.jsx)("button", {
        type: "button",
        className: "btn small",
        disabled: !E.trim(),
        onClick: fe,
        children: "填入下方清单"
      })]
    }), (0, G.jsx)("p", {
      className: "muted",
      children: minutesWorkflow ? "请在下方核对事项、责任部门、责任人和预计完成时间。未明确期限可留空，在跟进中补齐。" : g ? "可在下方核对原文事项和责任人。事项和责任人都填写后才会加入跟进。" : "逐行填写事项具体内容，分类、部门、责任人和重要级别会自动建议，可手动调整。整行留空会跳过，保存时序号连续生成。"
    }), (0, G.jsxs)("fieldset", {
      disabled: l,
      children: [(0, G.jsx)("div", {
        className: "tablewrap newTaskBatchWrap",
        children: (0, G.jsxs)("table", {
          className: "dataTable newTaskTable",
          children: [(0, G.jsx)("thead", {
            children: (0, G.jsxs)("tr", {
              children: [(0, G.jsx)("th", {
                children: "序号"
              }), (0, G.jsx)("th", {
                children: "重要级别"
              }), (0, G.jsx)("th", {
                children: "事项"
              }), (0, G.jsx)("th", {
                children: "事项具体内容"
              }), (0, G.jsx)("th", {
                children: "责任部门"
              }), (0, G.jsx)("th", {
                children: "责任人"
              }), (0, G.jsx)("th", {
                children: "其他信息"
              })]
            })
          }), (0, G.jsx)("tbody", {
            children: f.map((D, J) => {
              let re = showMinutes ? D.draft : T2(D),
                Y = R + J,
                F = (Z, Be, ce = "text") => (0, G.jsx)("input", {
                  "aria-label": Be + " " + Y,
                  type: ce,
                  value: re[Z],
                  onChange: ne => se(J, Z, ne.target.value),
                  min: Z === "progress" ? 0 : void 0,
                  max: Z === "progress" ? 100 : void 0,
                  step: Z === "progress" ? "any" : void 0,
                  placeholder: Z === "department" || Z === "owners" ? "待确认" : void 0
                });
              return (0, G.jsxs)("tr", {
                children: [(0, G.jsx)("td", {
                  children: Y
                }), (0, G.jsx)("td", {
                  children: (0, G.jsxs)("select", {
                    "aria-label": "第 " + Y + " 行重要级别",
                    value: re.priority,
                    onChange: Z => se(J, "priority", Z.target.value),
                    children: [(0, G.jsx)("option", {
                      value: "",
                      disabled: !0,
                      children: "未标记"
                    }), al.map(Z => (0, G.jsx)("option", {
                      children: Z
                    }, Z))]
                  })
                }), (0, G.jsx)("td", {
                  children: F("title", "事项分类")
                }), (0, G.jsx)("td", {
                  children: (0, G.jsx)("textarea", {
                    "aria-label": "事项具体内容 " + Y,
                    autoFocus: !showMinutes && J === 0,
                    rows: 3,
                    value: re.content,
                    onChange: Z => se(J, "content", Z.target.value)
                  })
                }), (0, G.jsx)("td", {
                  children: F("department", "责任部门")
                }), (0, G.jsx)("td", {
                  children: F("owners", "责任人")
                }), (0, G.jsx)("td", {
                  children: (0, G.jsxs)("details", {
                    className: "newTaskRowDetails",
                    children: [(0, G.jsx)("summary", {
                      children: "填写"
                    }), (0, G.jsxs)("div", {
                      className: "newTaskRowExtras",
                      children: [(0, G.jsxs)("label", {
                        children: ["预计完成时间", F("due", "预计完成时间", "date")]
                      }), (0, G.jsxs)("label", {
                        children: ["任务状态", (0, G.jsx)("select", {
                          "aria-label": "任务状态 " + Y,
                          value: re.state,
                          onChange: Z => se(J, "state", Z.target.value),
                          children: ["待反馈", "进行中", "受阻", "已完成", ...(o === "日常事项" ? ["已关闭"] : [])].map(Z => (0, G.jsx)("option", {
                            children: Z
                          }, Z))
                        })]
                      }), (0, G.jsxs)("label", {
                        children: ["完成进度（%）", F("progress", "完成进度", "number")]
                      }), (0, G.jsxs)("label", {
                        children: ["纳入绩效", (0, G.jsxs)("select", {
                          "aria-label": "纳入绩效 " + Y,
                          value: re.assessment,
                          onChange: Z => se(J, "assessment", Z.target.value),
                          children: [(0, G.jsx)("option", {
                            value: "",
                            children: "未标记"
                          }), (0, G.jsx)("option", {
                            children: "是"
                          }), (0, G.jsx)("option", {
                            children: "否"
                          })]
                        })]
                      }), o === "日常事项" && (0, G.jsxs)("label", {
                        children: ["来源说明", F("informationSource", "来源说明")]
                      }), (0, G.jsxs)("label", {
                        children: ["进度详情", (0, G.jsx)("textarea", {
                          "aria-label": "进度详情 " + Y,
                          rows: 3,
                          value: re.update,
                          onChange: Z => se(J, "update", Z.target.value)
                        })]
                      })]
                    })]
                  })
                })]
              }, J);
            })
          })]
        })
      }), (0, G.jsxs)("div", {
        className: "newTaskBatchTools",
        children: [(0, G.jsx)("button", {
          className: "btn small",
          type: "button",
          onClick: () => p(D => [...D, Vi()]),
          children: "＋ 新增一行"
        }), (0, G.jsx)("button", {
          className: "btn small",
          type: "button",
          onClick: () => p(D => D.map(J => ({
            ...J,
            manual: {}
          }))),
          children: "恢复自动建议"
        }), (0, G.jsxs)("span", {
          className: "muted",
          children: ["已填写 ", N, " 条"]
        })]
      })]
    }), c && (0, G.jsx)("p", {
      className: "notice warn",
      role: "alert",
      children: c
    }), (0, G.jsxs)("div", {
      className: "formactions",
      children: [(0, G.jsx)("button", {
        className: "btn",
        type: "button",
        disabled: l,
        onClick: r,
        children: "取消"
      }), (0, G.jsx)("button", {
        className: "btn primary",
        type: "submit",
        disabled: l || !N && (minutesWorkflow || !(g && w.trim())),
        children: l ? "正在保存…" : minutesWorkflow ? "确认下推 " + N + " 条事项" : g ? "保存会议纪要" : N ? "保存 " + N + " 条事项" : "保存事项"
      })]
    })]
  });
}
