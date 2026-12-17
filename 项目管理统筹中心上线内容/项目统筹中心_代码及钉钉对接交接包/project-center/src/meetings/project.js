// 项目专项会议和纪要。
var Mu = $(kt());
var ee = $(he());
function bp({
  project: e,
  meetings: t,
  tasks: a,
  asOf: l,
  onBack: n,
  onSelectMeeting: r,
  onViewAll: u,
  onSave: A
}) {
  let [o, d] = (0, Mu.useState)(""),
    [f, p] = (0, Mu.useState)(() => new Set()),
    [c, m] = (0, Mu.useState)(null),
    [x, y] = (0, Mu.useState)(!1),
    [L, v] = (0, Mu.useState)(""),
    h = t.filter(b => (b.project || "") === e && (!o || b.date === o)),
    S = [...new Set(h.map(b => b.date))].sort((b, I) => I.localeCompare(b)),
    w = h.length > 0 && h.every(b => f.has(b.id)),
    k = new Map();
  for (let b of a) {
    if (b.kind !== Ge) continue;
    let I = nl(b);
    k.set(I, [...(k.get(I) || []), b]);
  }
  async function E(b) {
    if (b.preventDefault(), !(!c || x)) {
      y(!0), v("");
      try {
        await A(c), m(null);
      } catch (I) {
        v(I instanceof Error ? I.message : "会议纪要保存失败");
      } finally {
        y(!1);
      }
    }
  }
  return (0, ee.jsxs)("section", {
    className: "meetingArchive",
    "aria-label": "专项会议纪要",
    children: [(0, ee.jsxs)("div", {
      className: "panelhead",
      children: [(0, ee.jsxs)("h2", {
        children: [e || "未归属项目", " · 会议纪要"]
      }), (0, ee.jsx)("button", {
        type: "button",
        className: "btn small",
        onClick: n,
        children: "返回项目列表"
      })]
    }), (0, ee.jsxs)("div", {
      className: "toolbar",
      children: [(0, ee.jsx)("button", {
        type: "button",
        className: "btn small primary",
        onClick: u,
        children: "查看本项目全部事项"
      }), (0, ee.jsx)("label", {
        htmlFor: "archive-date",
        children: "会议日期"
      }), (0, ee.jsx)("input", {
        id: "archive-date",
        type: "date",
        value: o,
        onChange: b => d(b.target.value)
      }), o && (0, ee.jsx)("button", {
        type: "button",
        className: "btn small",
        onClick: () => d(""),
        children: "全部日期"
      }), (0, ee.jsxs)("span", {
        className: "muted",
        "aria-live": "polite",
        children: [h.length, " 场会议"]
      }), !!h.length && (0, ee.jsx)("button", {
        type: "button",
        className: "btn small",
        onClick: () => p(w ? new Set() : new Set(h.map(b => b.id))),
        children: w ? "收起全部" : "展开全部"
      })]
    }), !h.length && (0, ee.jsx)("p", {
      className: "meetingArchiveEmpty muted",
      children: "当前筛选无会议纪要"
    }), S.map(b => (0, ee.jsxs)("section", {
      className: "meetingDateGroup",
      children: [(0, ee.jsx)("h3", {
        children: b || "日期未填"
      }), h.filter(I => I.date === b).map(I => {
        let O = k.get(I.id) || [],
          g = f.has(I.id);
        return (0, ee.jsxs)("section", {
          className: "meetingArchiveItem",
          children: [(0, ee.jsxs)("div", {
            className: "meetingArchiveSummary",
            children: [(0, ee.jsxs)("button", {
              type: "button",
              className: "meetingEntry",
              onClick: () => r(I.id),
              children: [(0, ee.jsx)("strong", {
                children: I.name
              }), (0, ee.jsxs)("span", {
                children: [O.length, " 条事项"]
              })]
            }), (0, ee.jsx)("button", {
              type: "button",
              className: "btn small",
              "aria-expanded": g,
              onClick: () => p(R => {
                let N = new Set(R);
                return N.has(I.id) ? N.delete(I.id) : N.add(I.id), N;
              }),
              children: g ? "收起纪要" : "查看纪要"
            })]
          }), g && (0, ee.jsxs)("div", {
            className: "meetingArchiveBody",
            children: [c?.id === I.id ? (0, ee.jsxs)("form", {
              className: "projectMeetingForm meetingArchiveEdit",
              onSubmit: E,
              children: [(0, ee.jsxs)("div", {
                className: "formgrid",
                children: [(0, ee.jsxs)("label", {
                  children: ["所属项目", (0, ee.jsx)("input", {
                    maxLength: 120,
                    value: c.project,
                    onChange: R => m({
                      ...c,
                      project: R.target.value
                    })
                  })]
                }), (0, ee.jsxs)("label", {
                  children: ["会议名称", (0, ee.jsx)("input", {
                    required: !0,
                    maxLength: 120,
                    value: c.name,
                    onChange: R => m({
                      ...c,
                      name: R.target.value
                    })
                  })]
                }), (0, ee.jsxs)("label", {
                  children: ["会议日期", (0, ee.jsx)("input", {
                    type: "date",
                    value: c.date,
                    onChange: R => m({
                      ...c,
                      date: R.target.value
                    })
                  })]
                })]
              }), (0, ee.jsxs)("label", {
                children: ["会议纪要正文", (0, ee.jsx)("textarea", {
                  rows: 5,
                  maxLength: 3e4,
                  value: c.minutes,
                  onChange: R => m({
                    ...c,
                    minutes: R.target.value
                  })
                })]
              }), (0, ee.jsxs)("p", {
                className: "muted",
                children: ["从正文识别到 ", Si(c.minutes, O.map(R => ({
                  content: R.content,
                  meetingSourceKey: R.meetingSourceKey
                }))).length, " 条待核对事项。保存时跳过已录入或已删除的同条事项。"]
              }), (0, ee.jsxs)("div", {
                className: "actions",
                children: [(0, ee.jsx)("button", {
                  type: "submit",
                  className: "btn primary small",
                  disabled: x,
                  children: "保存纪要"
                }), (0, ee.jsx)("button", {
                  type: "button",
                  className: "btn small",
                  disabled: x,
                  onClick: () => m(null),
                  children: "取消"
                })]
              }), L && (0, ee.jsx)("p", {
                role: "alert",
                children: L
              })]
            }) : (0, ee.jsxs)(ee.Fragment, {
              children: [(0, ee.jsxs)("div", {
                className: "actions",
                children: [(0, ee.jsx)("button", {
                  type: "button",
                  className: "btn small",
                  onClick: () => {
                    v(""), m({
                      ...I
                    });
                  },
                  children: "编辑纪要"
                }), !!O.length && (0, ee.jsx)("button", {
                  type: "button",
                  className: "btn small",
                  onClick: () => r(I.id),
                  children: "查看本场事项"
                })]
              }), I.minutes && (0, ee.jsx)("div", {
                className: "longtext meetingMinutes",
                children: I.minutes
              })]
            }), !!O.length && (0, ee.jsx)("ol", {
              className: "meetingArchiveTasks",
              children: O.map((R, N) => (0, ee.jsxs)("li", {
                className: R.verbatimMeetingItem ? "meetingSourceItem" : void 0,
                children: [R.verbatimMeetingItem && O[N - 1]?.title !== R.title && (0, ee.jsx)("strong", {
                  children: R.title
                }), (0, ee.jsx)("div", {
                  children: R.content
                }), R.verbatimMeetingItem ? R.verbatimOwner && (0, ee.jsx)("small", {
                  children: R.verbatimOwner
                }) : (0, ee.jsx)("small", {
                  children: [R.owners?.join("、"), R.forecast || R.due || R.dueRaw, Va(R, l)].filter(Boolean).join(" · ")
                })]
              }, R.id))
            })]
          })]
        }, I.id);
      })]
    }, b))]
  });
}
