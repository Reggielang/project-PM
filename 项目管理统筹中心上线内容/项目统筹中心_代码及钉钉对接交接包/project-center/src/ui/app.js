// 主页面 Hp、视图状态、业务交互及数据装配。
function Hp({
  initialData: e = null,
  initialView: t = "overview"
} = {}) {
  const [meetingScreen, setMeetingScreen] = ue.useState("hub");
  const [taskFilters, setTaskFilters] = ue.useState({});
  const [activeTaskFilter, setActiveTaskFilter] = ue.useState("");
  function clearTaskFilters() {
    setTaskFilters({});
    setActiveTaskFilter("");
  }
  function applyTaskFilter(key, filter) {
    setTaskFilters(current => {
      const next = {
        ...current
      };
      if (filter) next[key] = filter;else delete next[key];
      return next;
    });
    setActiveTaskFilter("");
    Zi();
  }
  function openMeetingScreen(screen) {
    setMeetingScreen(screen);
    requestAnimationFrame(() => {
      const heading = document.getElementById("meeting-page-heading");
      heading?.focus({
        preventScroll: true
      });
      window.scrollTo(0, 0);
    });
  }
  let [a, l] = (0, ue.useState)(e),
    [n, r] = (0, ue.useState)(""),
    [u, A] = (0, ue.useState)(!e),
    [o, d] = (0, ue.useState)(""),
    [f, p] = (0, ue.useState)(t),
    [c, m] = (0, ue.useState)(""),
    [x, y] = (0, ue.useState)(""),
    [L, v] = (0, ue.useState)(""),
    [h, S] = (0, ue.useState)(""),
    [w, k] = (0, ue.useState)(""),
    [E, b] = (0, ue.useState)("全部事项"),
    [I, O] = (0, ue.useState)(Wc),
    [g, R] = (0, ue.useState)(null),
    [N, se] = (0, ue.useState)(""),
    [_, fe] = (0, ue.useState)(!1),
    [Re, D] = (0, ue.useState)(!1),
    [J, re] = (0, ue.useState)(""),
    [Y, F] = (0, ue.useState)("全部事项"),
    [Z, Be] = (0, ue.useState)(30),
    [ce, ne] = (0, ue.useState)(""),
    [Xe, B] = (0, ue.useState)(!1),
    [Le, ra] = (0, ue.useState)("priority"),
    [Vt, Nt] = (0, ue.useState)(""),
    [Dt, P] = (0, ue.useState)(""),
    [z, j] = (0, ue.useState)(""),
    [K, xe] = (0, ue.useState)(null),
    [Pe, we] = (0, ue.useState)("全部事项"),
    Ne = f === "daily" && Pe === "临期预警" || f === "meetings" && E === "临期预警",
    [ke, Ha] = (0, ue.useState)(null),
    [Xt, il] = (0, ue.useState)(null),
    [Wt, EA] = (0, ue.useState)(!1),
    [dl, Xp] = (0, ue.useState)(null),
    [Mp, Fi] = (0, ue.useState)(null);
  function Zi() {
    Xp(null), Fi(null);
  }
  function Uu(i) {
    Ha(i), il(null), EA(!1), Zi();
  }
  let [RA, Gu] = (0, ue.useState)(""),
    [PA, wr] = (0, ue.useState)(!1);
  function $e(i) {
    se(i), setTimeout(() => se(""), 4500);
  }
  async function pt(i, C, q = o) {
    return Cp(i, C, q);
  }
  async function We(i = o) {
    try {
      let C = await pt("data", void 0, i);
      return l(C), r(""), C;
    } catch (C) {
      r(C.message);
    } finally {
      A(!1);
    }
  }
  (0, ue.useEffect)(() => {
    let i = new URLSearchParams(location.search),
      C = i.get("share") || "";
    d(C), C ? p("mytasks") : i.get("view") && (p(i.get("view") === "it" ? "engineering" : i.get("view")), y(i.get("owner") || ""), i.get("view") === "meetings" && i.get("owner") && setMeetingScreen("followup")), We(C);
  }, []);
  function Zl(i, meetingDestination = "hub") {
    p(i), i === "meetings" && openMeetingScreen(meetingDestination), clearTaskFilters(), Uu(null), Gu(""), wr(!1), Nt(""), P(""), j(""), k(""), v(""), S(""), m(""), B(!1), i !== "meetings" && i !== "daily" && i !== "mytasks" && y("");
  }
  async function HA(i, C, q) {
    fe(!0);
    try {
      await pt("update", {
        id: i.id,
        kind: C,
        patch: q,
        version: i.version
      }), await We(), R(null), $e("信息已保存，汇总与修改记录已同步");
    } catch (H) {
      $e(H.message);
    } finally {
      fe(!1);
    }
  }
  async function d3(i, C, q) {
    fe(!0);
    try {
      let H = q ? await pt("save-project-meeting", {
        meeting: q,
        tasks: C
      }) : await pt("create-tasks", C);
      await We(), R(null), Zl(i === "日常事项" ? "daily" : "meetings", "followup"), b(i === "日常事项" ? "全部事项" : i), q && (Uu(q.project.trim()), il({
        meetingId: H.meeting.id
      })), y(""), !q && H.records.length && requestAnimationFrame(() => document.getElementById("task-" + H.records[0].id)?.scrollIntoView({
        block: "nearest"
      })), $e(q ? "已保存会议纪要和 " + H.records.length + " 条跟进事项" : "已新增 " + H.records.length + " 条事项");
    } finally {
      fe(!1);
    }
  }
  async function f3(i) {
    fe(!0);
    try {
      await pt("delete-task", {
        id: i.id,
        version: i.version
      }), await We(), R(null), $e("事项已移入已删除事项，可随时恢复");
    } catch (C) {
      $e(C.message);
    } finally {
      fe(!1);
    }
  }
  async function c3(i) {
    fe(!0);
    try {
      await pt("restore-task", {
        id: i
      }), await We(), $e("事项已恢复，统计已更新");
    } catch (C) {
      $e(C.message);
    } finally {
      fe(!1);
    }
  }
  function Yl(i, C) {
    R({
      kind: "taskGroup",
      title: i,
      rows: C
    });
  }
  function Kl(i, C, q) {
    return (0, s.jsx)("button", {
      className: "metricLink",
      "aria-label": "查看" + C + "详情",
      onClick: H => {
        H.stopPropagation(), q();
      },
      children: i
    });
  }
  let Se = a?.goals || [],
    It = a?.projects || [],
    Me = a?.tasks || [],
    Yi = a?.engineering || [],
    XA = a?.deviations || [],
    Ir = yi(a?.projectMeetings || [], Me),
    Tn = f === "meetings" && E === Ge && a?.role === "admin",
    qp = [...new Set(Ir.map(i => i.project || ""))].sort((i, C) => i.localeCompare(C, "zh-CN")),
    Ki = new Map(Ir.map(i => [i.id, i])),
    MA = i => i.kind === Ge ? Ki.get(nl(i)) : void 0,
    br = (0, ue.useMemo)(() => Array.from(new Set(Me.flatMap(i => i.owners))).sort((i, C) => ju(i).localeCompare(ju(C), "zh-CN")), [a]),
    Ql = Se.filter(i => i.actual && i.actual <= I),
    ua = Se.filter(i => rt(i, I) === "已延期"),
    Tp = Se.filter(i => rt(i, I) === "延期完成"),
    Qi = Ql.filter(i => i.due),
    Vp = Qi.filter(i => i.actual <= i.due),
    qA = Me.filter(i => !["已完成", "已关闭"].includes(i.state)),
    Bu = Me.filter(i => Va(i, I) === "已延期"),
    _i = ju(s3.find(i => i[0] === f)?.[1] || "我的事项"),
    {
      compareGoals: TA,
      compareGoalsByDate: Dp,
      compareProjects: jp,
      projectLabel: p3
    } = u3(Se),
    Up = It.filter(i => (!h || i.category === h) && (!L || i.department === L) && (!x || i.owners.includes(x)) && (!c || [i.code, i.name, ...i.owners].join(" ").toLowerCase().includes(c.toLowerCase()))).sort(jp),
    Nu = Se.filter(i => (!Vt || i.title === Vt) && (!Dt || (i.kpi || "其他目标") === Dt) && (!z || i.subtype === z) && (!h || i.category === h) && (!L || i.department === L) && (!x || i.owners.includes(x)) && (!w || rt(i, I) === w) && Mn(c, [i.code, i.name, i.title, i.department, ...i.owners]) && Mn(RA, i.owners)),
    m3 = Nu.filter(i => Na(rt(i, I))).length,
    Jt = PA ? Nu.filter(i => Na(rt(i, I))) : Nu;
  Le === "priority" ? Jt.sort(TA) : Jt.sort(Dp);
  const taskFilterContext = {
    meeting: MA,
    asOf: I,
    admin: a?.role === "admin"
  };
  let visibleTaskScope = Me.filter(i => (f === "daily" ? i.kind === "日常事项" : f === "meetings" ? i.kind !== "日常事项" : !0) && (f === "daily" ? Pe === "全部事项" || ku(i) === Pe : E === "全部事项" || i.kind === E) && (!Tn || Zx(i, ke, Xt?.meetingId ?? null, MA(i))) && Bc(i, x) && (!L || i.department === L) && (!w || Va(i, I) === w) && Mn(c, [i.number, i.informationSource, MA(i)?.project, i.meetingName, i.meetingDate, i.content, i.update, i.title, i.department, ...i.owners]) && Mn(RA, i.owners)),
    Wu = visibleTaskScope.filter(i => taskMatchesColumns(i, taskFilters, taskFilterContext)),
    Gp = Wu.filter(i => Na(i.state)).length,
    Ju = PA ? Wu.filter(i => Na(i.state)) : Wu;
  function VA(i) {
    let C = It.find(q => q.code === i);
    C && (g?.kind === "goalGroup" ? xe(g) : xe(null), R({
      ...C,
      kind: "project"
    }));
  }
  function v3() {
    Pp("项目统筹中心_事项跟进_" + I, Ju.map(i => ({
      来源: i.kind === "日常事项" && i.informationSource || MA(i)?.source || i.kind,
      所属项目: MA(i)?.project || "",
      会议名称: i.meetingName || "",
      会议日期: i.meetingDate || "",
      重要级别: i.priority || "",
      事项: i.content,
      责任部门: i.department,
      责任人: i.owners,
      事项ID: i.id,
      原计划日期: i.dueRaw,
      预计完成: i.forecast || "",
      状态: Va(i, I),
      完成进度: i.progress == null ? "" : i.progress + "%",
      进度详情: i.update,
      反馈录入人: i.feedbackBy || "",
      反馈时间: i.feedbackAt ? bi(i.feedbackAt) : "",
      是否纳入绩效考核: i.assessment,
      备注: i.notes,
      源文件行: Lr(i)
    })));
  }
  function h3() {
    Pp("项目统筹中心_年度目标_" + I, Jt.map(i => ({
      项目代码: i.code,
      项目名称: i.name,
      年度目标: i.title,
      优先顺序: i.priority.rank ?? "待确认",
      排序分组: i.priority.group,
      责任人: i.owners,
      原计划: i.dueRaw,
      实际完成: i.actual,
      状态: rt(i, I),
      延期天数: jl(i, I) ?? "",
      源文件行: Lr(i)
    })));
  }
  async function x3() {
    if (!J) return $e("请选择责任人");
    let i = "preview:" + JSON.stringify({
      owner: J,
      scope: Y
    });
    d(i), p("mytasks"), y(""), b("全部事项"), D(!1), await We(i), $e("已进入个人视图演示；数据仍仅保存在当前浏览器");
  }
  function Bp() {
    re(x || ""), F(f === "daily" ? "日常事项" : E), ne(""), D(!0);
  }
  async function y3(i) {
    try {
      await navigator.clipboard.writeText(i), $e("链接已复制");
    } catch {
      $e("请选中链接文字进行复制");
    }
  }
  function Np(i, C = !1, q = !1) {
    async function saveGoalField(id, version, patch) {
      await pt("update", {
        id,
        kind: "goals",
        patch,
        version
      });
      await We();
      $e("目标已保存");
    }
    function editGoal(record, field, label, value, children) {
      return (0, s.jsx)(ut, {
        record: {
          ...record,
          [field]: value
        },
        field,
        fieldLabel: label,
        allowed: a?.role === "admin",
        save: (id, version, patch) => saveGoalField(id, version, field === "projectCell" ? {
          update: patch.projectCell
        } : field === "goalDate" ? {
          [label === "实际完成" ? "actual" : "due"]: patch.goalDate
        } : {
          [field]: patch[field]
        }),
        children
      });
    }
    return i = [...i].sort(Le === "date" ? Dp : TA), (0, s.jsx)(Ul, {
      children: (0, s.jsxs)("div", {
        className: "tablewrap",
        children: [(0, s.jsxs)("table", {
          className: "dataTable goalInlineTable",
          children: [(0, s.jsx)("thead", {
            children: (0, s.jsxs)("tr", {
              children: [(0, s.jsx)("th", {
                children: "项目 / 年度目标"
              }), !C && (0, s.jsx)("th", {
                children: "优先顺序"
              }), (0, s.jsx)("th", {
                children: "责任人"
              }), (0, s.jsx)("th", {
                children: "责任部门"
              }), (0, s.jsx)("th", {
                children: "计划完成"
              }), (0, s.jsx)("th", {
                children: "实际完成"
              }), (0, s.jsx)("th", {
                children: "达成情况"
              }), (0, s.jsx)("th", {
                children: "最新反馈"
              }), !C && (0, s.jsx)("th", {
                children: "延期天数"
              }), (0, s.jsx)("th", {
                children: "操作"
              })]
            })
          }), (0, s.jsx)("tbody", {
            children: i.map(H => (0, s.jsxs)("tr", {
              className: ea(rt(H, I)) ? "completedRow" : void 0,
              onClick: () => q ? VA(H.code) : R({
                ...H,
                kind: "goal"
              }),
              children: [(0, s.jsxs)("td", {
                className: "cellTitle",
                children: [(0, s.jsxs)("strong", {
                  children: [(0, s.jsx)("span", {
                    className: "code",
                    children: H.code
                  }), "　", H.title]
                }), (0, s.jsx)("small", {
                  children: H.name
                })]
              }), !C && (0, s.jsxs)("td", {
                children: [(0, s.jsx)("span", {
                  className: "code",
                  children: H.priority.rank ?? "—"
                }), (0, s.jsx)("div", {
                  style: {
                    fontSize: 9,
                    color: "#536c65",
                    maxWidth: 140
                  },
                  children: H.priority.group || H.priority.match
                })]
              }), (0, s.jsx)("td", {
                children: editGoal(H, "owners", "责任人", H.owners, (0, s.jsx)(Fl, {
                  names: H.owners
                }))
              }), (0, s.jsx)("td", {
                children: editGoal(H, "department", "责任部门", H.department, H.department || "待补充")
              }), (0, s.jsx)("td", {
                className: "nowrap",
                children: editGoal(H, "goalDate", "计划完成", H.due, H.due || "待补日期")
              }), (0, s.jsx)("td", {
                className: "nowrap muted",
                children: editGoal(H, "goalDate", "实际完成", H.actual, H.actual || "—")
              }), (0, s.jsx)("td", {
                children: (0, s.jsx)(Sr, {
                  value: rt(H, I)
                })
              }), (0, s.jsx)("td", {
                className: "projectFeedbackWide",
                children: editGoal(H, "projectCell", "最新反馈", H.update, H.update || "点击填写")
              }), !C && (0, s.jsx)("td", {
                style: {
                  color: (jl(H, I) || 0) > 0 ? "#d85a63" : ""
                },
                children: jl(H, I) == null ? "—" : jl(H, I) + "天"
              }), (0, s.jsx)("td", {
                children: (0, s.jsx)("button", {
                  className: "btn small",
                  onClick: Ae => {
                    Ae.stopPropagation(), R({
                      ...H,
                      kind: "goal"
                    });
                  },
                  children: "详情"
                })
              })]
            }, H.id))
          })]
        }), !i.length && (0, s.jsx)(gr, {
          title: "暂无符合条件的目标",
          description: "调整筛选条件后查看其他年度目标。"
        })]
      })
    });
  }
  async function Wp(i, C, q, H) {
    H !== void 0 && (q = {
      ...q,
      textStyles: {
        [Object.keys(q)[0]]: H
      }
    });
    try {
      await pt("update", {
        id: i,
        kind: "tasks",
        patch: q,
        version: C
      });
    } catch (Ae) {
      throw Ae instanceof Error && Ae.message.startsWith("记录已更新") ? (await We(), new Error("记录已更新，请取消后重新点击字段")) : Ae;
    }
    await We(), $e("事项已保存");
  }
  let $i = async (i, C, q, H) => {
    let Ae = H === void 0 ? {
      update: q
    } : {
      update: q,
      textStyles: {
        update: H
      }
    };
    try {
      await pt("update", {
        id: i,
        kind: "tasks",
        patch: Ae,
        version: C
      });
    } catch (He) {
      throw He instanceof Error && He.message.startsWith("记录已更新") && (await We()), He;
    }
    let qe = (await We())?.tasks.find(He => He.id === i);
    qe && R(He => He?.kind === "task" && He.id === i ? {
      ...He,
      version: qe.version
    } : He), $e("最新反馈已保存");
  };
  function Jp(i, C = !1, q = !1) {
    let H = a?.role === "admin",
      Ae = C ? Yx(i, Ir) : [{
        theme: "",
        rows: i
      }],
      Ie = q ? a?.meetingCellMerges || [] : [],
      qe = Ae.map(Ot => {
        let fl = Ot.rows.map(Dn => String(Dn.id));
        return {
          ...Ot,
          ids: fl,
          merges: c2(Ie, fl)
        };
      }),
      He = dl && qe.find(Ot => Ot.ids.includes(dl.id)),
      bt = Wt && He && dl && He.merges.find(Ot => Oi(Ot, dl)),
      T = Wt && He && dl && d2(He.ids, dl, Mp || dl),
      ht = !!T && !Ie.some(Ot => ki(Ot, T)) && (T.rows.length > 1 || T.first < T.last);
    function Vn(Ot, fl) {
      !dl || Mp || !fl.includes(dl.id) || bt ? (Xp(Ot), Fi(null)) : Fi(Ot);
    }
    async function Zp(Ot, fl) {
      try {
        await pt("save-meeting-cell-merge", {
          action: Ot,
          range: fl
        }), await We(), Zi();
      } catch (Dn) {
        $e(Dn instanceof Error ? Dn.message : "单元格布局保存失败");
      }
    }
    const filterColumn = TaskColumnFilters.find(column => column.key === activeTaskFilter);
    return (0, s.jsxs)(Ul, {
      children: [Object.keys(taskFilters).length > 0 && (0, s.jsxs)("div", {
        className: "toolbar taskFilterSummary",
        children: [(0, s.jsx)("span", {
          children: "已筛选：" + TaskColumnFilters.filter(column => taskFilters[column.key]).map(column => column.label).join("、")
        }), (0, s.jsx)("button", {
          className: "btn small",
          type: "button",
          onClick: () => {
            clearTaskFilters();
            Zi();
          },
          children: "清除全部列筛选"
        })]
      }), filterColumn && (0, s.jsx)(TaskColumnFilterPanel, {
        column: filterColumn,
        rows: visibleTaskScope,
        context: taskFilterContext,
        filter: taskFilters[filterColumn.key],
        onApply: value => applyTaskFilter(filterColumn.key, value),
        onClose: () => setActiveTaskFilter("")
      }, filterColumn.key), q && (0, s.jsxs)("div", {
        className: "toolbar meetingMergeTools",
        children: [(0, s.jsx)("button", {
          type: "button",
          className: "btn small " + (Wt ? "primary" : ""),
          "aria-pressed": Wt,
          onClick: () => {
            Zi(), EA(!Wt);
          },
          children: Wt ? "退出选择" : "选择单元格"
        }), Wt && (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsx)("button", {
            type: "button",
            className: "btn small",
            disabled: !ht,
            onClick: () => {
              T && ht && Zp("merge", T);
            },
            children: "合并单元格"
          }), (0, s.jsx)("button", {
            type: "button",
            className: "btn small",
            disabled: !bt,
            onClick: () => {
              bt && Zp("unmerge", bt);
            },
            children: "取消合并"
          }), (0, s.jsx)("small", {
            children: "依次点击选区的两个对角单元格。选中已合并单元格后可拆开。"
          })]
        })]
      }), (0, s.jsxs)("div", {
        className: "tablewrap",
        tabIndex: 0,
        role: "region",
        "aria-label": "事项列表",
        children: [(0, s.jsxs)("table", {
          className: "dataTable taskTable",
          children: [(0, s.jsxs)("colgroup", {
            children: [(0, s.jsx)("col", {
              className: "taskSourceCol"
            }), (0, s.jsx)("col", {
              className: "taskPriorityCol"
            }), (0, s.jsx)("col", {
              className: "taskContentCol"
            }), (0, s.jsx)("col", {
              className: "taskDepartmentCol"
            }), (0, s.jsx)("col", {
              className: "taskOwnerCol"
            }), (0, s.jsx)("col", {
              className: "taskDateCol"
            }), (0, s.jsx)("col", {
              className: "taskStatusCol"
            }), (0, s.jsx)("col", {
              className: "taskFeedbackCol"
            }), (0, s.jsx)("col", {
              className: "taskHistoryCol"
            }), (0, s.jsx)("col", {
              className: "taskAssessmentCol"
            }), (0, s.jsx)("col", {
              className: "taskActionsCol"
            })]
          }), (0, s.jsx)("thead", {
            children: (0, s.jsx)("tr", {
              children: TaskColumnFilters.map(column => (0, s.jsx)("th", {
                scope: "col",
                className: column.key === "assessment" ? "taskAssessmentCell" : undefined,
                children: (0, s.jsxs)("button", {
                  type: "button",
                  className: "taskHeaderFilter" + (taskFilters[column.key] ? " active" : ""),
                  title: (taskFilters[column.key] ? "已筛选：" : "筛选：") + column.label,
                  "aria-label": "筛选" + column.label,
                  "aria-pressed": !!taskFilters[column.key],
                  "aria-expanded": activeTaskFilter === column.key,
                  onClick: () => setActiveTaskFilter(activeTaskFilter === column.key ? "" : column.key),
                  children: [column.label, (0, s.jsx)("span", {
                    className: "taskFilterGlyph",
                    "aria-hidden": "true",
                    children: "▾"
                  })]
                })
              }, column.key))
            })
          }), qe.map(({
            theme: Ot,
            rows: fl,
            ids: Dn,
            merges: I3
          }) => (0, s.jsxs)("tbody", {
            children: [Ot && (0, s.jsx)("tr", {
              className: "meetingTopicRow",
              children: (0, s.jsxs)("th", {
                scope: "rowgroup",
                colSpan: 11,
                children: [Ot, " ", (0, s.jsxs)("span", {
                  className: "pillcount",
                  children: [fl.length, " 条"]
                })]
              })
            }), fl.map(le => {
              let cl = {
                  record: le,
                  save: Wp
                },
                Yp = () => R({
                  ...le,
                  taskKind: le.kind,
                  kind: "task"
                }),
                ed = (0, s.jsxs)("tr", {
                  id: "task-" + le.id,
                  className: ea(Va(le, I)) ? "completedRow" : void 0,
                  onClick: Yp,
                  children: [(0, s.jsxs)("td", {
                    className: "sourceCell",
                    children: [(0, s.jsx)("span", {
                      className: "badge gray",
                      children: le.kind
                    }), le.kind === "日常事项" ? (0, s.jsx)(ut, {
                      ...cl,
                      field: "informationSource",
                      allowed: H,
                      children: (0, s.jsx)("small", {
                        children: le.informationSource || "未提供具体来源"
                      })
                    }) : (0, s.jsx)("small", {
                      children: le.kind === Ge ? [MA(le)?.source !== Ge ? MA(le)?.source : "", MA(le)?.project, A3(le)].filter(Boolean).join(" · ") : [le.year, le.month].filter(Boolean).join(" / ")
                    })]
                  }), (0, s.jsx)("td", {
                    children: (0, s.jsx)(ut, {
                      ...cl,
                      field: "priority",
                      allowed: H,
                      children: (0, s.jsx)("span", {
                        className: "badge " + (le.priority === "1" ? "red" : le.priority === "2" ? "orange" : "gray"),
                        children: le.priority || "未标记"
                      })
                    })
                  }), (0, s.jsxs)("td", {
                    className: "cellTitle taskContentCell",
                    children: [(0, s.jsxs)("div", {
                      className: "taskStarTitle",
                      children: [(0, s.jsx)(ut, {
                        ...cl,
                        field: "content",
                        allowed: H,
                        formatting: le.textStyles?.content || [],
                        children: (0, s.jsx)("span", {
                          className: "taskStyledContent",
                          children: (0, s.jsx)(Tt, {
                            text: le.content,
                            styles: le.textStyles?.content || []
                          })
                        })
                      }), H && (0, s.jsx)(hr, {
                        label: "事项 " + le.number,
                        starred: le.starred,
                        onToggle: () => Wp(le.id, le.version || 0, {
                          starred: !le.starred
                        })
                      })]
                    }), (0, s.jsxs)("small", {
                      children: ["#", le.number, " · ", le.title]
                    })]
                  }), (0, s.jsxs)("td", {
                    className: "departmentCell",
                    children: [(0, s.jsx)(ut, {
                      ...cl,
                      field: "department",
                      allowed: H,
                      formatting: le.textStyles?.department || [],
                      children: (0, s.jsx)(Tt, {
                        text: le.department || "待补充",
                        styles: le.textStyles?.department || []
                      })
                    }), le.departmentInferred && (0, s.jsx)("small", {
                      title: le.departmentBasis,
                      children: "按资料补充 · 可修改"
                    })]
                  }), (0, s.jsx)("td", {
                    children: (0, s.jsx)(ut, {
                      ...cl,
                      field: "owners",
                      allowed: H,
                      children: (0, s.jsx)(Fl, {
                        names: le.owners
                      })
                    })
                  }), (0, s.jsxs)("td", {
                    children: [(0, s.jsx)(ut, {
                      ...cl,
                      field: "forecast",
                      allowed: !0,
                      children: (0, s.jsx)("span", {
                        children: le.forecast || le.due || le.dueRaw || "待补充"
                      })
                    }), le.forecast && (0, s.jsxs)("div", {
                      className: "muted",
                      style: {
                        fontSize: 9
                      },
                      children: ["原计划 ", le.dueRaw || "未填"]
                    })]
                  }), (0, s.jsxs)("td", {
                    children: [(0, s.jsx)(ut, {
                      ...cl,
                      field: "state",
                      allowed: !0,
                      children: (0, s.jsx)(Sr, {
                        value: Va(le, I)
                      })
                    }), (0, s.jsx)("div", {
                      style: {
                        marginTop: 8
                      },
                      children: (0, s.jsx)(ut, {
                        ...cl,
                        field: "progress",
                        allowed: !0,
                        children: (0, s.jsx)(Jl, {
                          value: le.progress
                        })
                      })
                    })]
                  }), (0, s.jsx)("td", {
                    className: "taskFeedbackCell",
                    children: (0, s.jsx)(vA, {
                      task: le,
                      save: $i
                    })
                  }), (0, s.jsx)("td", {
                    children: (0, s.jsx)(Xn, {
                      history: le.progressHistory,
                      original: le.history
                    })
                  }), (0, s.jsx)("td", {
                    children: (0, s.jsx)(ut, {
                      ...cl,
                      field: "assessment",
                      allowed: H,
                      children: (0, s.jsx)(Sr, {
                        value: le.assessment || "未标记"
                      })
                    })
                  }), (0, s.jsxs)("td", {
                    children: [(0, s.jsxs)("button", {
                      className: "btn small",
                      onClick: jn => {
                        jn.stopPropagation(), Yp();
                      },
                      children: ["详情 ", (0, s.jsx)($a, {
                        size: 11
                      })]
                    }), H && (0, s.jsx)("button", {
                      className: "btn small danger",
                      onClick: jn => {
                        jn.stopPropagation(), R({
                          ...le,
                          kind: "deleteTask"
                        });
                      },
                      children: "删除"
                    })]
                  })]
                }, le.id);
              if (!q) return ed;
              let b3 = ue.Children.toArray(ed.props.children);
              return (0, ue.cloneElement)(ed, {}, b3.map((jn, td) => {
                if (td >= 10) return jn;
                let Fu = {
                    id: String(le.id),
                    column: td
                  },
                  _l = I3.find(pl => Oi(pl, Fu));
                if (_l && (_l.rows[0] !== Fu.id || _l.first !== td)) return null;
                let O3 = !!((bt || T) && Oi(bt || T, Fu));
                return (0, ue.cloneElement)(jn, {
                  rowSpan: _l?.rows.length,
                  colSpan: _l ? _l.last - _l.first + 1 : void 0,
                  className: [jn.props.className, _l ? "meetingMergedCell" : "", O3 ? "meetingSelectedCell" : ""].filter(Boolean).join(" "),
                  tabIndex: Wt ? 0 : void 0,
                  onClickCapture: Wt ? pl => {
                    pl.preventDefault(), pl.stopPropagation(), Vn(Fu, Dn);
                  } : void 0,
                  onKeyDownCapture: Wt ? pl => {
                    (pl.key === " " || pl.key === "Enter") && (pl.preventDefault(), pl.stopPropagation(), Vn(Fu, Dn));
                  } : void 0
                });
              }));
            })]
          }, Ot))]
        }), !i.length && (0, s.jsx)(gr, {
          title: "暂无符合条件的事项",
          description: "可按责任人、来源或状态重新筛选。"
        })]
      }), (0, s.jsxs)("div", {
        className: "tablefoot",
        children: [(0, s.jsxs)("span", {
          children: ["共 ", i.length, " 条事项 · 单击字段直接编辑"]
        }), (0, s.jsx)("span", {
          children: "通过「详情」查看完整内容与历史反馈"
        })]
      })]
    }, JSON.stringify([f, c, x, w, E, L, C, ke, Xt?.meetingId]));
  }
  function S3() {
    let i = new Map();
    for (let C of Jt) {
      let q = C.title + "|" + C.category;
      i.has(q) || i.set(q, {
        key: q,
        title: C.title,
        category: C.category,
        rows: []
      }), i.get(q).rows.push(C);
    }
    return [...i.values()].sort((C, q) => TA(C.rows[0], q.rows[0]));
  }
  function mt(i, C) {
    xe(null), R({
      kind: "goalGroup",
      title: i,
      rows: C
    });
  }
  function Fp(i, C = !1) {
    let q = C && i ? [...i].sort(jp) : i ? Up.filter(H => i.some(Ae => Ae.id === H.id)) : Up;
    return (0, s.jsxs)("div", {
      id: "projects",
      className: "panel",
      children: [(0, s.jsxs)("div", {
        className: "panelhead",
        children: [(0, s.jsxs)("h2", {
          children: ["研发项目清单 ", (0, s.jsx)("span", {
            className: "pillcount",
            children: q.length
          })]
        }), (0, s.jsx)("small", {
          children: "点击项目查看年度目标、偏离分析与关联事项"
        })]
      }), !C && (0, s.jsxs)("div", {
        className: "toolbar",
        children: [(0, s.jsx)("input", {
          "aria-label": "搜索项目",
          placeholder: "搜索项目代码、名称或负责人…",
          value: c,
          onChange: H => m(H.target.value)
        }), (0, s.jsxs)("select", {
          "aria-label": "项目类型",
          value: h,
          onChange: H => S(H.target.value),
          children: [(0, s.jsx)("option", {
            value: "",
            children: "全部类型"
          }), Array.from(new Set(It.map(H => H.category))).map(H => (0, s.jsx)("option", {
            children: H
          }, H))]
        }), (0, s.jsxs)("select", {
          "aria-label": "牵头科室",
          value: L,
          onChange: H => v(H.target.value),
          children: [(0, s.jsx)("option", {
            value: "",
            children: "全部科室"
          }), Array.from(new Set(It.map(H => H.department))).map(H => (0, s.jsx)("option", {
            children: H
          }, H))]
        })]
      }), (0, s.jsx)("div", {
        className: "tablewrap",
        children: (0, s.jsxs)("table", {
          className: "dataTable",
          children: [(0, s.jsx)("thead", {
            children: (0, s.jsxs)("tr", {
              children: [(0, s.jsx)("th", {
                children: "项目代码"
              }), (0, s.jsx)("th", {
                children: "项目名称"
              }), (0, s.jsx)("th", {
                children: "类型"
              }), (0, s.jsx)("th", {
                children: "优先顺序 / 分组"
              }), (0, s.jsx)("th", {
                children: "牵头科室"
              }), (0, s.jsx)("th", {
                children: "责任人"
              }), (0, s.jsx)("th", {
                children: "年度目标"
              }), (0, s.jsx)("th", {})]
            })
          }), (0, s.jsx)("tbody", {
            children: q.map(H => (0, s.jsxs)("tr", {
              onClick: () => VA(H.code),
              children: [(0, s.jsx)("td", {
                className: "code",
                children: H.code
              }), (0, s.jsxs)("td", {
                className: "cellTitle",
                children: [(0, s.jsx)("strong", {
                  children: H.name
                }), (0, s.jsxs)("small", {
                  children: ["年度目标组：", p3(H)]
                })]
              }), (0, s.jsx)("td", {
                children: (0, s.jsx)("span", {
                  className: "badge gray",
                  children: H.subtype
                })
              }), (0, s.jsxs)("td", {
                children: [(0, s.jsx)("span", {
                  className: "code",
                  children: H.priority.rank ?? "—"
                }), (0, s.jsx)("div", {
                  className: "muted",
                  style: {
                    fontSize: 9
                  },
                  children: H.priority.group || H.priority.match
                })]
              }), (0, s.jsx)("td", {
                className: "nowrap muted",
                children: H.department
              }), (0, s.jsx)("td", {
                children: (0, s.jsx)(Fl, {
                  names: H.owners
                })
              }), (0, s.jsxs)("td", {
                className: "muted",
                children: [Se.filter(Ae => Ae.code === H.code).length, "项"]
              }), (0, s.jsx)("td", {
                children: (0, s.jsx)(Ta, {
                  size: 14,
                  color: "#79968e"
                })
              })]
            }, H.code))
          })]
        })
      }), (0, s.jsxs)("div", {
        className: "tablefoot",
        children: [(0, s.jsxs)("span", {
          children: ["共", q.length, "个项目，保留全部", Se.length, "条目标记录"]
        }), (0, s.jsx)("span", {
          children: "先按年度目标分组，再按组内优先顺序；缺失排序保留原表顺序"
        })]
      })]
    });
  }
  function g3() {
    let i = Jt.filter(C => C.due?.startsWith("2026"));
    return (0, s.jsxs)(na, {
      title: "年度目标时间轴",
      side: (0, s.jsx)("small", {
        children: "2026年度 · 标记计划与实际完成日期"
      }),
      children: [(0, s.jsx)("div", {
        className: "gantt",
        tabIndex: 0,
        role: "region",
        "aria-label": "年度目标时间轴项目列表",
        children: (0, s.jsxs)("div", {
          className: "ganttInner",
          children: [(0, s.jsxs)("div", {
            className: "ganttHead",
            children: [(0, s.jsx)("span", {
              className: "muted",
              children: "项目 / 年度目标"
            }), (0, s.jsx)("div", {
              className: "months",
              children: Array.from({
                length: 12
              }, (C, q) => (0, s.jsxs)("span", {
                children: [q + 1, "月"]
              }, q))
            })]
          }), i.map(C => {
            let q = qe => Math.min(99, Math.max(0, (Date.parse(qe) - Date.parse("2026-01-01")) / 31536e6 * 100)),
              H = q(C.due),
              Ae = C.actual ? q(C.actual) : null,
              Ie = rt(C, I) === "已延期" ? "#db6b76" : rt(C, I) === "延期完成" ? "#e3ab51" : C.actual ? "#22a76a" : "#53a6de";
            return (0, s.jsxs)("div", {
              className: "ganttRow",
              onClick: () => R({
                ...C,
                kind: "goal"
              }),
              children: [(0, s.jsxs)("div", {
                className: "ganttName",
                children: [C.code, "　", C.title]
              }), (0, s.jsxs)("div", {
                className: "ganttTrack",
                children: [(0, s.jsx)("div", {
                  className: "ganttLine",
                  title: "计划：" + C.due,
                  style: {
                    left: Math.max(0, H - 7) + "%",
                    width: Math.max(1, Math.min(7, H)) + "%",
                    background: Ie
                  }
                }), Ae != null && (0, s.jsx)("div", {
                  className: "ganttDot",
                  title: "实际：" + C.actual,
                  style: {
                    left: `calc(${Ae}% - 6px)`,
                    background: Ie
                  }
                })]
              })]
            }, C.id);
          })]
        })
      }), (0, s.jsxs)("div", {
        className: "tablefoot",
        children: [(0, s.jsx)("span", {
          children: "短条末端为计划日期，圆点为实际完成日期；原表未提供任务开始时间，因此不推定工期。"
        }), (0, s.jsxs)("span", {
          children: ["共", i.length, "条有完整日期的目标"]
        })]
      })]
    });
  }
  function L3() {
    let i = f === "daily",
      C = Me.filter(T => i ? T.kind === "日常事项" : f === "meetings" ? T.kind !== "日常事项" : !0),
      q = T => i ? ku(T) : T.kind,
      H = new Map();
    for (let T of C) H.set(q(T), (H.get(q(T)) || 0) + 1);
    let Ae = i ? Jc.filter(T => H.has(T)) : f === "mytasks" ? fr : zn,
      Ie = f === "mytasks" ? [] : Kx(C, I, i ? "daily" : "meetings"),
      qe = Ie.reduce((T, ht) => T + ht.late.length + ht.near.length, 0),
      He = i ? Pe : E,
      bt = [{
        name: "全部事项",
        count: C.length,
        tone: 0
      }, ...Ae.map((T, ht) => ({
        name: T,
        count: H.get(T) || 0,
        tone: ht + 1
      })), ...(f === "mytasks" ? [] : [{
        name: "临期预警",
        count: qe,
        tone: "alert"
      }])];
    return (0, s.jsxs)(s.Fragment, {
      children: [!Ne && (0, s.jsxs)("div", {
        className: "cards",
        children: [(0, s.jsx)(ct, {
          title: f === "daily" ? "日常事项总数" : f === "mytasks" ? "个人事项总数" : "会议事项总数",
          value: Ju.length,
          unit: "条",
          foot: "当前筛选范围",
          icon: ql
        }), (0, s.jsx)(ct, {
          title: "未完成事项",
          value: Gp,
          unit: "条",
          foot: "点击切换未完成筛选",
          icon: Tl,
          tone: "orange",
          onClick: () => wr(T => !T)
        }), (0, s.jsx)(ct, {
          title: "已延期",
          value: Ju.filter(T => Va(T, I) === "已延期").length,
          unit: "条",
          foot: "按原计划日期计算",
          icon: qt,
          tone: "red",
          onClick: () => k("已延期")
        }), (0, s.jsx)(ct, {
          title: "纳入绩效考核",
          value: Ju.filter(T => T.assessment === "是").length,
          unit: "条",
          foot: "沿用原表标记",
          icon: ir,
          tone: "green"
        })]
      }), (0, s.jsxs)("div", {
        className: "panel",
        children: [(0, s.jsx)("div", {
          className: "tabs " + (f === "mytasks" ? "" : "meetingSourceTabs"),
          "aria-label": "事项来源",
          children: bt.map(({
            name: T,
            count: ht,
            tone: Vn
          }) => (0, s.jsxs)("button", {
            type: "button",
            className: "tab " + (He === T ? "active" : ""),
            "data-tone": Vn,
            "aria-pressed": He === T,
            onClick: () => {
              setActiveTaskFilter("");
              i ? we(T) : (b(T), Uu(null));
            },
            children: [T, (0, s.jsx)("span", {
              className: "pillcount",
              children: ht
            })]
          }, T))
        }), Ne ? (0, s.jsx)(ep, {
          sources: Ie,
          asOf: I,
          onExport: T => Pp((i ? "日常事项" : "会议事项") + "_预警提醒_" + I, T),
          saveFeedback: $i
        }, f) : (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsxs)("div", {
            className: "toolbar",
            children: [(0, s.jsx)(bu, {
              size: 15,
              className: "muted"
            }), (0, s.jsx)("input", {
              "aria-label": "模糊搜索事项",
              placeholder: "搜索事项内容、责任人或反馈…",
              value: c,
              onChange: T => m(T.target.value)
            }), (0, s.jsx)("input", {
              className: "taskOwnerKeyword",
              type: "search",
              "aria-label": "按责任人模糊搜索",
              placeholder: "责任人姓名关键词",
              value: RA,
              onChange: T => Gu(T.target.value)
            }), a?.role === "admin" && (0, s.jsxs)("select", {
              "aria-label": "筛选责任人",
              value: x,
              onChange: T => y(T.target.value),
              children: [(0, s.jsx)("option", {
                value: "",
                children: "全部责任人"
              }), br.map(T => (0, s.jsx)("option", {
                children: T
              }, T))]
            }), (0, s.jsxs)("select", {
              "aria-label": "筛选事项状态",
              value: w,
              onChange: T => k(T.target.value),
              children: [(0, s.jsx)("option", {
                value: "",
                children: "全部状态"
              }), ["待反馈", "进行中", "受阻", "已延期", "已完成", ...(f === "meetings" || f === "mytasks" && E !== "日常事项" && !Me.some(T => T.kind === "日常事项") ? [] : ["已关闭"])].map(T => (0, s.jsx)("option", {
                children: T
              }, T))]
            }), (0, s.jsx)("button", {
              className: "iconbtn",
              title: "清除筛选",
              onClick: () => {
                y(""), k(""), m(""), Gu(""), wr(!1), clearTaskFilters(), Zi();
              },
              children: (0, s.jsx)(Dl, {
                size: 14
              })
            }), (0, s.jsx)(ji, {
              total: Wu.length,
              open: Gp,
              onlyOpen: PA,
              onToggle: () => wr(T => !T)
            })]
          }), "  ", Tn && (0, s.jsxs)("div", {
            className: "toolbar meetingProjectEntries",
            "aria-label": "专项会议项目列表",
            children: [qp.map(T => (0, s.jsxs)("button", {
              type: "button",
              className: "btn" + (ke === T ? " primary" : ""),
              "aria-pressed": ke === T,
              onClick: () => Uu(T),
              children: [T || "未归属项目", " ", (0, s.jsx)("span", {
                className: "pillcount",
                children: Ir.filter(ht => (ht.project || "") === T).length
              })]
            }, T)), !qp.length && (0, s.jsx)("span", {
              className: "muted",
              children: "暂无专项会议项目"
            })]
          }), Tn && ke !== null && Xt === null && (0, s.jsx)(bp, {
            project: ke,
            meetings: Ir,
            tasks: Me,
            asOf: I,
            onBack: () => Uu(null),
            onViewAll: () => il({
              meetingId: null
            }),
            onSelectMeeting: T => il({
              meetingId: T
            }),
            onSave: async T => {
              let ht = await pt("save-project-meeting", {
                meeting: T,
                identifyItems: !0
              });
              await We(), $e(ht.records.length ? "会议纪要已保存，新加入 " + ht.records.length + " 条跟进事项" : "会议纪要已保存");
            }
          }, ke), Tn && ke !== null && Xt && (0, s.jsxs)("div", {
            className: "panelhead",
            children: [(0, s.jsxs)("div", {
              children: [(0, s.jsxs)("h2", {
                children: [ke || "未归属项目", " · ", Xt.meetingId ? Ki.get(Xt.meetingId)?.name || "本场事项" : "本项目全部事项"]
              }), Xt.meetingId && (0, s.jsx)("small", {
                children: Ki.get(Xt.meetingId)?.date
              })]
            }), (0, s.jsx)("button", {
              type: "button",
              className: "btn small",
              onClick: () => il(null),
              children: "返回会议列表"
            })]
          }), (!Tn || ke !== null && Xt !== null) && Jp(Ju, Tn && ke !== null && Xt?.meetingId === null, f === "meetings" && a?.role === "admin"), a?.role === "admin" && (0, s.jsxs)("div", {
            className: "taskActions",
            children: [(0, s.jsxs)("button", {
              className: "btn primary",
              onClick: () => R({
                kind: "newTask",
                taskKind: f === "daily" ? "日常事项" : zn.includes(E) ? E : "研发月例会"
              }),
              children: [(0, s.jsx)(Pa, {
                size: 14
              }), "新增事项"]
            }), (0, s.jsx)("button", {
              className: "btn",
              onClick: () => {
                Zl("data"), $e("请选择附件4、5（会议）或附件6（日常）的“导入底单”");
              },
              children: "导入事项内容"
            }), (0, s.jsxs)("button", {
              className: "link",
              onClick: () => R({
                kind: "trash"
              }),
              children: ["已删除事项（", (a.trash || []).length, "）"]
            })]
          })]
        })]
      })]
    });
  }
  function w3() {
    if (!a || ["phase3", "engineering", "civil"].includes(f)) return null;
    let i = [],
      C = (qe, He) => ({
        label: qe,
        rows: a2(He)
      }),
      q = qe => ({
        label: "年度目标",
        rows: l2(qe, I)
      }),
      H = [],
      Ae = [],
      Ie = _i;
    if (["meetings", "daily", "mytasks"].includes(f)) {
      let qe = Ne || Tn && ke === null ? Me.filter(T => f === "daily" ? T.kind === "日常事项" : Ne ? T.kind !== "日常事项" : T.kind === Ge) : Wu,
        He = new Map();
      for (let T of qe) {
        let ht = T.kind === "日常事项" ? ku(T) : T.kind,
          Vn = He.get(ht) || [];
        Vn.push(T), He.set(ht, Vn);
      }
      i.push(...(He.size ? [...He].map(([T, ht]) => C(T, ht)) : [C("事项", [])])), Ie += Ne ? " · 本模块事项" : " · 当前筛选条件";
      let bt = qe.filter(T => T.state === "已关闭").length;
      bt && Ae.push({
        label: "已关闭（单列）",
        value: bt
      });
    } else if (f === "logs") {
      let qe = a.logs || [],
        He = new Set(qe.map(bt => bt.record_id));
      Ae.push({
        label: "近期变更记录",
        value: qe.length
      }, {
        label: "涉及记录",
        value: He.size
      }), H.push({
        label: "复核建议",
        text: qe.length ? "优先复核涉及状态、预计完成日或责任人的变更，确认反馈内容与计划调整的依据已记录。" : "暂无变更。后续保存进度、状态或计划后，可在日志核对修改人和修改前后内容。"
      });
    } else if (i.push(q(f === "progress" ? Nu : Se)), f === "progress" && (Ie += " · 当前筛选条件"), ["overview", "risk", "data"].includes(f) && i.push(C("会议事项", Me.filter(qe => qe.kind !== "日常事项")), C("日常事项", Me.filter(qe => qe.kind === "日常事项"))), f === "indicators" && Ae.push({
      label: "有完整计划日期的已完成目标按期率",
      value: Qi.length ? (Vp.length / Qi.length * 100).toFixed(1) + "%" : "—"
    }), f === "data") {
      let qe = Me.filter(bt => !bt.owners?.length).length,
        He = Se.filter(bt => !bt.due).length;
      Ae.push({
        label: "已登记底单",
        value: a.sources?.length || 0
      }, {
        label: "事项缺责任人",
        value: qe
      }, {
        label: "目标缺计划日期",
        value: He
      }), (qe || He) && H.push({
        label: "底单补齐",
        text: "优先补充缺少责任人的事项和缺少计划日期的年度目标，再复核导入后的预警范围。"
      });
    }
    return (0, s.jsx)(cr, {
      scope: Ie,
      asOf: I,
      groups: i,
      notes: H,
      facts: Ae
    }, f);
  }
  if (u) return (0, s.jsxs)("div", {
    className: "loader",
    children: [(0, s.jsx)("span", {
      className: "spin"
    }), (0, s.jsx)("strong", {
      style: {
        fontWeight: 500,
        fontSize: 15
      },
      children: "项目统筹中心"
    }), (0, s.jsx)("small", {
      children: "正在加载项目与事项数据…"
    })]
  });
  if (n || !a) return (0, s.jsxs)("div", {
    className: "errorpage",
    children: [(0, s.jsx)(uA, {
      color: "#376c60",
      size: 35
    }), (0, s.jsx)("h2", {
      children: "暂时无法进入工作台"
    }), (0, s.jsx)("p", {
      children: n || "数据尚未加载"
    }), (0, s.jsx)("a", {
      className: "btn primary",
      href: "/signin-with-chatgpt?return_to=" + encodeURIComponent("/" + location.search),
      target: "_top",
      children: "登录后继续"
    }), (0, s.jsx)("button", {
      className: "btn",
      onClick: () => We(),
      children: "重新加载"
    })]
  });
  let vt = a.role === "admin";
  const isMeetingAdmin = vt && f === "meetings";
  const isMeetingHub = isMeetingAdmin && meetingScreen === "hub";
  const isMeetingMinutes = isMeetingAdmin && meetingScreen === "minutes";
  const meetingTitle = isMeetingHub ? "会议事项总览" : isMeetingMinutes ? "会议纪要整理" : "会议事项跟进";
  return (0, s.jsxs)("div", {
    className: "app",
    children: [(0, s.jsxs)("aside", {
      className: "sidebar " + (Xe ? "open" : ""),
      children: [(0, s.jsxs)("div", {
        className: "brand",
        children: [(0, s.jsx)("span", {
          className: "brandMark",
          children: (0, s.jsx)(Vl, {
            size: 22
          })
        }), (0, s.jsxs)("div", {
          children: [(0, s.jsx)("strong", {
            children: "项目统筹中心"
          }), (0, s.jsx)("small", {
            children: "PROJECT COORDINATION CENTER"
          })]
        })]
      }), (0, s.jsx)("div", {
        className: "navlabel",
        children: vt ? "工作空间 / WORKSPACE" : "个人事项 / MY TASKS"
      }), (0, s.jsx)("nav", {
        children: (vt ? s3 : [["mytasks", "我的事项", ql]]).map(([i, C, q]) => (0, s.jsxs)("button", {
          className: "navbutton " + (f === i ? "active" : ""),
          onClick: () => Zl(i),
          children: [(0, s.jsx)(q, {
            size: 17,
            strokeWidth: 1.7
          }), (0, s.jsx)("span", {
            children: C
          }), i === "meetings" ? (0, s.jsx)("span", {
            className: "navcount",
            children: Me.filter(H => H.kind !== "日常事项").length
          }) : i === "daily" ? (0, s.jsx)("span", {
            className: "navcount",
            children: Me.filter(H => H.kind === "日常事项").length
          }) : null]
        }, i))
      }), (0, s.jsxs)("div", {
        className: "sidebarbottom",
        children: [(0, s.jsx)("span", {
          className: "statusdot"
        }), "本地试用版 · 单机保存", (0, s.jsx)("br", {}), (0, s.jsxs)("span", {
          style: {
            color: "#526963",
            fontSize: 10
          },
          children: ["数据导入于 2026.11.17", (0, s.jsx)("br", {}), "项目管理部 PMO"]
        })]
      })]
    }), (0, s.jsxs)("div", {
      className: "main",
      children: [(0, s.jsxs)("div", {
        className: "offline-banner",
        children: [(0, s.jsxs)("span", {
          children: [(0, s.jsx)("strong", {
            children: "本地试用版"
          }), "　无需登录 · 更改仅保存在当前浏览器 · 多人协作需公司部署"]
        }), (0, s.jsxs)("div", {
          className: "actions",
          children: [o && (0, s.jsx)("button", {
            className: "btn small",
            onClick: () => {
              d(""), p("overview"), We("");
            },
            children: "返回管理视图"
          }), (0, s.jsx)("button", {
            className: "btn small",
            onClick: () => {
              let i = document.createElement("input");
              i.type = "file", i.accept = ".json", i.onchange = async () => {
                if (i.files?.[0]) try {
                  await l3(i.files[0]), d(""), p("overview"), await We(""), $e("备份已导入");
                } catch (C) {
                  $e(C.message);
                }
              }, i.click();
            },
            children: "导入JSON备份"
          }), (0, s.jsx)("button", {
            className: "btn small",
            onClick: async () => {
              let i = await Cp("data");
              Ji("项目统筹中心_本地备份_" + I + ".json", new Blob([JSON.stringify(i, null, 2)], {
                type: "application/json"
              }));
            },
            children: "导出JSON备份"
          })]
        })]
      }), (0, s.jsxs)("header", {
        className: "topbar",
        children: [(0, s.jsx)("button", {
          className: "iconbtn mobileToggle",
          "aria-label": "打开导航",
          onClick: () => B(!Xe),
          children: (0, s.jsx)(nA, {
            size: 20
          })
        }), (0, s.jsxs)("div", {
          className: "breadcrumb",
          children: ["工作空间 ", (0, s.jsx)(Ta, {
            size: 12
          }), (0, s.jsx)("strong", {
            children: isMeetingAdmin ? meetingTitle : _i
          })]
        }), (0, s.jsxs)("div", {
          className: "topright",
          children: [(0, s.jsxs)("div", {
            className: "globalSearch",
            children: [(0, s.jsx)(bu, {
              size: 14
            }), (0, s.jsx)("input", {
              value: c,
              placeholder: "搜索项目或事项",
              onChange: i => m(i.target.value)
            })]
          }), (0, s.jsxs)("button", {
            className: "iconbtn",
            title: "查看风险预警",
            onClick: () => vt && Zl("risk"),
            children: [(0, s.jsx)(Qs, {
              size: 18
            }), vt && (0, s.jsx)("span", {
              style: {
                fontSize: 9,
                color: "#d85a63",
                marginLeft: 4
              },
              children: ua.length + Bu.length
            })]
          }), (0, s.jsx)("span", {
            className: "divider"
          }), (0, s.jsx)("div", {
            className: "avatar",
            children: vt ? "PM" : "协"
          }), (0, s.jsxs)("div", {
            className: "profile",
            children: [vt ? "项目管理部" : a.owner, (0, s.jsx)("small", {
              children: vt ? "PMO 管理视图" : "个人事项演示视图"
            })]
          })]
        })]
      }), !vt && (0, s.jsxs)("div", {
        className: "shareHeader",
        children: [(0, s.jsx)(Iu, {
          size: 13,
          style: {
            display: "inline",
            verticalAlign: "middle",
            marginRight: 7
          }
        }), a.owner, "的", a.scope, " · 可试填进度；此为本地筛选演示，不提供账号权限隔离。"]
      }), (0, s.jsxs)("main", {
        className: "content" + (isMeetingMinutes ? " meetingDetail meetingMinutesDetail" : isMeetingAdmin && !isMeetingHub ? " meetingDetail meetingFollowupDetail" : ""),
        children: [(0, s.jsxs)("div", {
          className: "pagehead",
          children: [(0, s.jsxs)("div", {
            children: [(0, s.jsx)("div", {
              className: "eyebrow",
              children: "PROJECT COORDINATION / 项目统筹中心"
            }), isMeetingAdmin && !isMeetingHub && (0, s.jsx)("button", {
              className: "btn meetingBack",
              type: "button",
              onClick: () => openMeetingScreen("hub"),
              children: "← 返回会议事项总览"
            }), (0, s.jsx)("h1", {
              id: isMeetingAdmin ? "meeting-page-heading" : undefined,
              tabIndex: isMeetingAdmin ? -1 : undefined,
              children: isMeetingAdmin ? meetingTitle : f === "overview" ? "项目总览" : _i
            }), (0, s.jsx)("div", {
              className: "subtitle",
              children: f === "overview" ? "聚焦关键节点，让每一项进展清晰可见。" : f === "meetings" ? isMeetingHub || isMeetingMinutes ? null : "按责任人跟进研发月例会、生产月例会和项目专项会议事项。" : f === "daily" ? "集中跟进日常指令与协调事项，保留每一次进展。" : f === "phase3" ? "总览工程建设进度，汇报瓶颈和提请协调事项。" : f === "engineering" ? "查看泽宇工程建设及土建验收进度。" : f === "civil" ? "按大类和子项跟进土建部各项目节点。" : f === "launch" ? "查看国内上市筹备项目、节点及完成情况。" : f === "costOptimization" ? "按产品、市场和工艺方案组织成本优化测算。" : f === "mytasks" ? `${a.owner} · 共${Me.length}条关联事项` : "基于上传资料，统一查看项目进度与任务信息。"
            })]
          }), !isMeetingHub && !isMeetingMinutes && (0, s.jsxs)("div", {
            className: "actions",
            children: [(0, s.jsx)("input", {
              className: "asof",
              type: "date",
              "aria-label": "统计截止日",
              value: I,
              onChange: i => O(i.target.value || Wc())
            }), Ne ? null : ["meetings", "daily", "mytasks"].includes(f) ? (0, s.jsxs)(s.Fragment, {
              children: [vt && (0, s.jsxs)("button", {
                className: "btn primary",
                onClick: () => R({
                  kind: "newTask",
                  taskKind: f === "daily" ? "日常事项" : zn.includes(E) ? E : "研发月例会"
                }),
                children: [(0, s.jsx)(Pa, {
                  size: 14
                }), "新增事项"]
              }), (0, s.jsxs)("button", {
                className: "btn",
                onClick: v3,
                children: [(0, s.jsx)(Ra, {
                  size: 14
                }), "导出事项"]
              }), vt && (0, s.jsxs)("button", {
                className: "btn primary",
                onClick: Bp,
                children: [(0, s.jsx)(rA, {
                  size: 14
                }), "个人视图演示"]
              })]
            }) : ["overview", "progress", "risk"].includes(f) ? (0, s.jsxs)(s.Fragment, {
              children: [(0, s.jsxs)("button", {
                className: "btn",
                onClick: h3,
                children: [(0, s.jsx)(Ra, {
                  size: 14
                }), "导出目标"]
              }), (0, s.jsxs)("button", {
                className: "btn primary",
                onClick: () => R({
                  kind: "summary"
                }),
                children: [(0, s.jsx)(aA, {
                  size: 14
                }), "进度简报"]
              })]
            }) : null]
          })]
        }), isMeetingHub && (0, s.jsx)(MeetingHub, {
          meetings: a.projectMeetings || [],
          tasks: Me,
          asOf: I,
          onOpen: openMeetingScreen
        }), isMeetingAdmin && (0, s.jsx)("div", {
          hidden: !isMeetingMinutes,
          children: (0, s.jsx)(MinutesWorkbench, {
            initialKind: E,
            knownOwners: br,
            archive: (a.projectMeetings || []).filter(record => record.fromWorkbench),
            onSave: async payload => {
              const result = await pt("save-minutes-workbench", payload);
              await We();
              return result;
            },
            onView: record => {
              Zl("meetings", "followup");
              b(record.kind);
              y("");
              if (record.kind === Ge) {
                Uu(record.project);
                il({
                  meetingId: record.id
                });
              } else m([record.kind, record.name, record.date].join(" / "));
            }
          })
        }), f === "overview" && (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsxs)("div", {
            className: "cards",
            children: [(0, s.jsx)(ct, {
              title: "纳入管理的研发项目",
              value: It.length,
              unit: "个",
              foot: (0, s.jsxs)(s.Fragment, {
                children: [Se.length, " 条年度目标 · 按项目代码去重"]
              }),
              icon: wu,
              onClick: () => R({
                kind: "projectSubset",
                title: "纳入管理的研发项目",
                rows: It,
                exact: !0
              })
            }), (0, s.jsx)(ct, {
              title: "年度目标已完成",
              value: Ql.length,
              unit: "/ " + Se.length,
              foot: (0, s.jsxs)(s.Fragment, {
                children: ["完成率 ", (0, s.jsxs)("em", {
                  style: {
                    color: "#26997b"
                  },
                  children: [Se.length ? (Ql.length / Se.length * 100).toFixed(1) : "0.0", "%"]
                })]
              }),
              icon: dr,
              tone: "green",
              onClick: () => mt("年度目标已完成", Ql)
            }), (0, s.jsx)(ct, {
              title: "当前延期目标",
              value: ua.length,
              unit: "项",
              foot: (0, s.jsxs)(s.Fragment, {
                children: ["另有 ", Tp.length, " 项延期完成"]
              }),
              icon: qt,
              tone: "red",
              onClick: () => mt("当前延期目标", ua)
            }), (0, s.jsx)(ct, {
              title: "待跟进协同事项",
              value: qA.length,
              unit: "条",
              foot: (0, s.jsxs)(s.Fragment, {
                children: ["会议 ", qA.filter(i => i.kind !== "日常事项").length, " · 日常 ", qA.filter(i => i.kind === "日常事项").length]
              }),
              icon: ql,
              tone: "orange",
              onClick: () => Yl("待跟进协同事项", qA)
            })]
          }), (0, s.jsxs)("div", {
            className: "chartgrid",
            children: [(0, s.jsxs)(na, {
              title: "年度目标达成",
              side: (0, s.jsx)("small", {
                children: "实际完成 / 计划数量"
              }),
              children: [(0, s.jsx)("div", {
                className: "bararea",
                children: Array.from(new Set(Se.map(i => i.kpi || "其他目标"))).slice(0, 7).map(i => {
                  let C = Se.filter(Ae => (Ae.kpi || "其他目标") === i),
                    q = C.filter(Ae => Ae.actual && Ae.actual <= I).length,
                    H = Math.max(...Array.from(new Set(Se.map(Ae => Ae.kpi || "其他目标"))).map(Ae => Se.filter(Ie => (Ie.kpi || "其他目标") === Ae).length));
                  return (0, s.jsxs)("button", {
                    className: "baritem",
                    onClick: () => {
                      Zl("progress"), P(i);
                    },
                    children: [(0, s.jsxs)("div", {
                      className: "bars",
                      children: [(0, s.jsx)("div", {
                        className: "bar",
                        style: {
                          height: C.length / H * 112,
                          background: Du.plan
                        },
                        children: (0, s.jsx)("b", {
                          style: {
                            color: Du.planText
                          },
                          children: C.length
                        })
                      }), (0, s.jsx)("div", {
                        className: "bar",
                        style: {
                          height: q / H * 112,
                          background: Du.actual
                        },
                        children: (0, s.jsx)("b", {
                          style: {
                            color: Du.actualText
                          },
                          children: q
                        })
                      })]
                    }), (0, s.jsx)("div", {
                      className: "barlabel",
                      children: i
                    })]
                  }, i);
                })
              }), (0, s.jsxs)("div", {
                className: "legend",
                children: [(0, s.jsxs)("span", {
                  children: [(0, s.jsx)("i", {
                    style: {
                      background: Du.plan
                    }
                  }), "计划数量"]
                }), (0, s.jsxs)("span", {
                  children: [(0, s.jsx)("i", {
                    style: {
                      background: Du.actual
                    }
                  }), "实际完成"]
                })]
              })]
            }), (0, s.jsxs)(na, {
              title: "研发项目类型构成",
              side: (0, s.jsx)("small", {
                children: "按项目代码统计"
              }),
              children: [(0, s.jsx)("div", {
                className: "donutrow",
                children: (() => {
                  let i = Array.from(new Set(It.map(H => H.category))),
                    C = 0,
                    q = i.map((H, Ae) => {
                      let Ie = C;
                      return C += It.filter(qe => qe.category === H).length / It.length * 100, `${Wi[Ae % Wi.length]} ${Ie}% ${C}%`;
                    });
                  return (0, s.jsxs)(s.Fragment, {
                    children: [(0, s.jsx)("div", {
                      className: "donut",
                      style: {
                        background: `conic-gradient(${q.join(",")})`
                      },
                      children: (0, s.jsxs)("div", {
                        className: "donuthole",
                        children: [(0, s.jsx)("strong", {
                          children: It.length
                        }), (0, s.jsx)("small", {
                          children: "管理中项目"
                        })]
                      })
                    }), (0, s.jsx)("div", {
                      className: "donutlegend",
                      children: i.map((H, Ae) => (0, s.jsxs)("button", {
                        className: "legendrow",
                        onClick: () => {
                          Zl("progress"), S(H);
                        },
                        children: [(0, s.jsx)("i", {
                          style: {
                            background: Wi[Ae % Wi.length]
                          }
                        }), H, (0, s.jsx)("strong", {
                          children: It.filter(Ie => Ie.category === H).length
                        })]
                      }, H))
                    })]
                  });
                })()
              }), (0, s.jsx)("div", {
                className: "legend",
                children: "点击分类查看对应项目清单"
              })]
            })]
          }), (0, s.jsxs)("div", {
            className: "twoCol",
            children: [(0, s.jsx)(na, {
              title: "近期关键节点",
              side: (0, s.jsxs)("button", {
                className: "link",
                onClick: () => {
                  Zl("progress"), ra("date");
                },
                children: ["查看全部 ", (0, s.jsx)(Ks, {
                  size: 11,
                  style: {
                    display: "inline"
                  }
                })]
              }),
              children: Se.filter(i => (!i.actual || i.actual > I) && i.due && i.due >= I).sort((i, C) => i.due.localeCompare(C.due)).slice(0, 4).map((i, C) => (0, s.jsxs)("div", {
                className: "listitem",
                onClick: () => {
                  Zl("progress"), VA(i.code);
                },
                children: [(0, s.jsxs)("span", {
                  className: "itemnumber",
                  children: ["0", C + 1]
                }), (0, s.jsxs)("div", {
                  className: "itembody",
                  children: [(0, s.jsxs)("strong", {
                    children: [i.code, " · ", i.title]
                  }), (0, s.jsxs)("small", {
                    children: [i.name, " · ", i.owners.join("、")]
                  })]
                }), (0, s.jsx)("span", {
                  className: "badge",
                  children: i.due
                })]
              }, i.id))
            }), (0, s.jsxs)(na, {
              title: "需要关注",
              side: (0, s.jsx)("span", {
                className: "badge orange",
                children: "数据与进度"
              }),
              children: [(0, s.jsxs)("div", {
                className: "qualityrow",
                children: [(0, s.jsx)(qt, {
                  size: 15,
                  color: "#d69b42"
                }), "延期未完成目标", (0, s.jsxs)("span", {
                  children: [ua.length, "项"]
                })]
              }), (0, s.jsxs)("div", {
                className: "qualityrow",
                children: [(0, s.jsx)(Tl, {
                  size: 15,
                  color: "#d69b42"
                }), "缺少完整计划日期", (0, s.jsxs)("span", {
                  children: [Se.filter(i => !i.due).length, "项"]
                })]
              }), (0, s.jsxs)("div", {
                className: "qualityrow",
                children: [(0, s.jsx)(ir, {
                  size: 15,
                  color: "#d69b42"
                }), "优先顺序待补充 / 待确认", (0, s.jsxs)("span", {
                  children: [It.filter(i => i.priority.rank == null).length, "项"]
                })]
              }), (0, s.jsxs)("div", {
                className: "qualityrow",
                children: [(0, s.jsx)(oA, {
                  size: 15,
                  color: "#d69b42"
                }), "事项缺少责任人", (0, s.jsxs)("span", {
                  children: [Me.filter(i => !i.owners.length).length, "条"]
                })]
              })]
            })]
          })]
        }), f === "progress" && (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsx)("div", {
            className: "panel",
            children: (0, s.jsxs)("div", {
              className: "toolbar",
              children: [(0, s.jsx)("input", {
                "aria-label": "搜索进度",
                placeholder: "搜索项目代码、名称或责任人…",
                value: c,
                onChange: i => m(i.target.value)
              }), (0, s.jsx)("input", {
                className: "taskOwnerKeyword",
                type: "search",
                "aria-label": "按责任人模糊搜索",
                placeholder: "责任人姓名关键词",
                value: RA,
                onChange: i => Gu(i.target.value)
              }), (0, s.jsxs)("select", {
                "aria-label": "进度科室",
                value: L,
                onChange: i => v(i.target.value),
                children: [(0, s.jsx)("option", {
                  value: "",
                  children: "全部科室"
                }), Array.from(new Set(Se.map(i => i.department))).map(i => (0, s.jsx)("option", {
                  children: i
                }, i))]
              }), (0, s.jsxs)("select", {
                "aria-label": "进度项目大类",
                value: h,
                onChange: i => S(i.target.value),
                children: [(0, s.jsx)("option", {
                  value: "",
                  children: "全部大类"
                }), Array.from(new Set(Se.map(i => i.category))).map(i => (0, s.jsx)("option", {
                  children: i
                }, i))]
              }), (0, s.jsxs)("select", {
                "aria-label": "进度项目子类",
                value: z,
                onChange: i => j(i.target.value),
                children: [(0, s.jsx)("option", {
                  value: "",
                  children: "全部子类"
                }), Array.from(new Set(Se.map(i => i.subtype))).map(i => (0, s.jsx)("option", {
                  children: i
                }, i))]
              }), (0, s.jsxs)("select", {
                "aria-label": "筛选年度目标",
                value: Vt,
                onChange: i => Nt(i.target.value),
                children: [(0, s.jsx)("option", {
                  value: "",
                  children: "全部年度目标"
                }), Array.from(new Set([...Se].sort(TA).map(i => i.title))).map(i => (0, s.jsx)("option", {
                  children: i
                }, i))]
              }), (0, s.jsxs)("select", {
                "aria-label": "进度排序",
                value: Le,
                onChange: i => ra(i.target.value),
                children: [(0, s.jsx)("option", {
                  value: "priority",
                  children: "年度目标 → 优先顺序"
                }), (0, s.jsx)("option", {
                  value: "date",
                  children: "年度目标 → 计划日期"
                })]
              }), (0, s.jsx)("button", {
                className: "iconbtn",
                title: "清除进度筛选",
                onClick: () => {
                  m(""), S(""), v(""), j(""), Nt(""), P(""), k(""), Gu(""), wr(!1);
                },
                children: (0, s.jsx)(Dl, {
                  size: 14
                })
              }), (0, s.jsx)(ji, {
                total: Nu.length,
                open: m3,
                unit: "项",
                onlyOpen: PA,
                onToggle: () => wr(i => !i)
              })]
            })
          }), (0, s.jsxs)("div", {
            className: "cards",
            children: [(0, s.jsx)(ct, {
              title: "年度计划目标",
              value: Jt.length,
              unit: "项",
              foot: "当前筛选范围",
              icon: dr,
              onClick: () => mt("全部年度目标", Jt)
            }), (0, s.jsx)(ct, {
              title: "已完成",
              value: Jt.filter(i => i.actual && i.actual <= I).length,
              unit: "项",
              foot: "点击查看已完成目标",
              icon: gu,
              tone: "green",
              onClick: () => mt("已完成年度目标", Jt.filter(i => i.actual && i.actual <= I))
            }), (0, s.jsx)(ct, {
              title: "按期完成",
              value: Jt.filter(i => rt(i, I) === "按期完成").length,
              unit: "项",
              foot: "点击查看按期完成目标",
              icon: Ml,
              tone: "green",
              onClick: () => mt("按期完成年度目标", Jt.filter(i => rt(i, I) === "按期完成"))
            }), (0, s.jsx)(ct, {
              title: "延期未完成",
              value: Jt.filter(i => rt(i, I) === "已延期").length,
              unit: "项",
              foot: "点击查看延期未完成目标",
              icon: qt,
              tone: "red",
              onClick: () => mt("延期未完成年度目标", Jt.filter(i => rt(i, I) === "已延期"))
            })]
          }), (0, s.jsxs)(na, {
            title: "年度目标达成汇总",
            side: (0, s.jsx)("small", {
              children: "点击目标组查看项目，再点击项目查看完整详情"
            }),
            children: [(0, s.jsxs)("div", {
              className: "tablewrap",
              children: [(0, s.jsxs)("table", {
                className: "dataTable",
                children: [(0, s.jsx)("thead", {
                  children: (0, s.jsxs)("tr", {
                    children: [(0, s.jsx)("th", {
                      children: "年度目标"
                    }), (0, s.jsx)("th", {
                      children: "大类"
                    }), (0, s.jsx)("th", {
                      children: "计划"
                    }), (0, s.jsx)("th", {
                      children: "实际完成"
                    }), (0, s.jsx)("th", {
                      children: "其中按期"
                    }), (0, s.jsx)("th", {
                      children: "其中延期完成"
                    }), (0, s.jsx)("th", {
                      children: "未完成"
                    }), (0, s.jsx)("th", {
                      children: "完成率"
                    }), (0, s.jsx)("th", {
                      children: "按期率"
                    }), (0, s.jsx)("th", {
                      children: "KPI分组"
                    }), (0, s.jsx)("th", {})]
                  })
                }), (0, s.jsx)("tbody", {
                  children: S3().map(i => {
                    let C = i.rows,
                      q = C.filter(Ie => Ie.actual && Ie.actual <= I),
                      H = q.filter(Ie => Ie.due),
                      Ae = C.filter(Ie => rt(Ie, I) === "按期完成").length;
                    return (0, s.jsxs)("tr", {
                      onClick: () => mt(i.title, C),
                      children: [(0, s.jsx)("td", {
                        children: (0, s.jsx)("strong", {
                          style: {
                            fontWeight: 500
                          },
                          children: i.title
                        })
                      }), (0, s.jsx)("td", {
                        children: i.category
                      }), (0, s.jsx)("td", {
                        children: C.length
                      }), (0, s.jsx)("td", {
                        children: q.length
                      }), (0, s.jsx)("td", {
                        children: Ae
                      }), (0, s.jsx)("td", {
                        children: C.filter(Ie => rt(Ie, I) === "延期完成").length
                      }), (0, s.jsx)("td", {
                        children: C.length - q.length
                      }), (0, s.jsx)("td", {
                        children: (0, s.jsx)(Jl, {
                          value: C.length ? q.length / C.length * 100 : 0
                        })
                      }), (0, s.jsx)("td", {
                        children: H.length ? (Ae / H.length * 100).toFixed(1) + "%" : "—"
                      }), (0, s.jsx)("td", {
                        className: "muted",
                        children: [...new Set(C.map(Ie => Ie.kpi).filter(Boolean))].join("、") || "—"
                      }), (0, s.jsx)("td", {
                        children: (0, s.jsx)(Ta, {
                          size: 14
                        })
                      })]
                    }, i.key);
                  })
                })]
              }), !Jt.length && (0, s.jsx)(gr, {
                title: "暂无符合条件的目标",
                description: "可清除筛选后查看其他目标组。"
              })]
            }), (0, s.jsxs)("div", {
              className: "tablefoot",
              children: [(0, s.jsx)("span", {
                children: "先按年度目标大类排序，再在每组内按优先顺序排序。按期率分母为有完整计划日期的已完成目标。"
              }), (0, s.jsx)("button", {
                className: "link",
                onClick: () => R({
                  kind: "projectList"
                }),
                children: "查看全部研发项目清单 →"
              })]
            })]
          }), g3(), (0, s.jsx)("div", {
            className: "panel",
            children: (0, s.jsxs)("div", {
              className: "panelhead",
              children: [(0, s.jsx)("h2", {
                children: "偏离分析与纠偏措施"
              }), (0, s.jsxs)("button", {
                className: "btn small",
                onClick: () => R({
                  kind: "deviationList"
                }),
                children: ["查看", XA.length, "条纠偏记录 ", (0, s.jsx)($a, {
                  size: 12
                })]
              })]
            })
          })]
        }), ["meetings", "daily", "mytasks"].includes(f) && !isMeetingHub && !isMeetingMinutes && L3(), vt && f === "costOptimization" && (0, s.jsx)(CostOptimization, {}), vt && f === "launch" && (0, s.jsx)(LaunchPreparation, {
          book: a.launchBook || launchInitialBook,
          edits: a.launchEdits,
          onEdit: async change => {
            const saved = await pt("edit-launch-cell", {
              ...change,
              base64: (a.launchBook || launchInitialBook).base64
            });
            await We();
            return saved;
          },
          onReplace: async (name, bytes) => {
            await pt("replace-launch-workbook", {
              name,
              base64: Hi(bytes)
            });
            await We();
          }
        }), vt && f === "civil" && (0, s.jsx)(Ip, {
          asOf: I,
          projects: a.civilProjects ?? mA,
          onCreateProject: async i => {
            let C = await pt("save-civil-project", {
              type: "project",
              name: i
            });
            return await We(), C.projectId;
          },
          onRename: async (i, C) => {
            await pt("save-civil-project", {
              type: "rename",
              projectId: i,
              name: C
            }), await We();
          },
          onCreateRow: async i => {
            await pt("save-civil-project", {
              type: "row",
              ...i
            }), await We();
          },
          onCreateColumn: async i => {
            await pt("save-civil-project", {
              type: "column",
              ...i
            }), await We();
          },
          onEditCell: async i => {
            await pt("save-civil-project", {
              type: "cell",
              ...i
            }), await We();
          },
          onEdit: async i => {
            await pt("save-civil-project", {
              type: "edit",
              ...i
            }), await We();
          },
          onStar: async i => {
            await pt("save-civil-project", {
              type: "star",
              ...i
            }), await We();
          }
        }), vt && (f === "phase3" || f === "engineering") && (0, s.jsx)(wp, {
          asOf: I,
          number: f === "phase3" ? 8 : 7,
          source: a.progressBooks?.[f === "phase3" ? 8 : 7],
          edits: a.progressEdits?.[f === "phase3" ? 8 : 7],
          version: a.progressVersions?.[f === "phase3" ? 8 : 7] || 0,
          followup: f === "phase3" ? a.phase3Followup : a.engineeringFollowup,
          buildingReports: a.buildingReports,
          onBuildingSave: async (sheet, field, value, week) => {
            await pt("save-building-report", {
              sheet,
              field,
              value,
              week
            });
            await We();
          },
          onFollowup: async i => {
            await pt("edit-book-followup", {
              number: f === "phase3" ? 8 : 7,
              ...i
            }), await We();
          },
          onEdit: async i => {
            await pt("edit-progress-cells", {
              number: f === "phase3" ? 8 : 7,
              ...i
            }), await We(), $e("项目进度已保存");
          },
          onReplace: async i => {
            await pt("replace-progress-book", {
              number: f === "phase3" ? 8 : 7,
              source: i
            }), await We(), $e("项目进度底单已更新");
          }
        }, f), f === "risk" && (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsxs)("div", {
            className: "notice",
            children: [(0, s.jsx)(ha, {
              size: 16
            }), "按统计截止日核算。先查看预警合集，点击数量或分组查看清单，再进入项目 / 事项详情。"]
          }), (0, s.jsxs)("div", {
            className: "cards",
            children: [(0, s.jsx)(ct, {
              title: "延期未完成目标",
              value: ua.length,
              unit: "项",
              foot: "点击查看延期目标",
              icon: qt,
              tone: "red",
              onClick: () => mt("延期未完成年度目标", ua)
            }), (0, s.jsx)(ct, {
              title: "会议与日常事项延期",
              value: Bu.length,
              unit: "条",
              foot: "点击查看延期事项",
              icon: Tl,
              tone: "red",
              onClick: () => Yl("延期未关闭事项", Bu)
            }), (0, s.jsx)(ct, {
              title: "年度目标日期待补",
              value: Se.filter(i => !i.due).length,
              unit: "项",
              foot: "点击查看待补日期目标",
              icon: Su,
              tone: "orange",
              onClick: () => mt("年度目标日期待补", Se.filter(i => !i.due))
            }), (0, s.jsx)(ct, {
              title: "优先顺序待确认",
              value: It.filter(i => i.priority.rank == null).length,
              unit: "个",
              foot: "点击查看待确认项目",
              icon: ir,
              tone: "orange",
              onClick: () => R({
                kind: "projectSubset",
                title: "优先顺序待确认",
                rows: It.filter(i => i.priority.rank == null)
              })
            })]
          }), (0, s.jsx)(na, {
            title: "延期未完成年度目标合集",
            side: (0, s.jsx)("small", {
              children: "按年度目标分组 · 点击查看详情"
            }),
            children: (0, s.jsxs)("div", {
              className: "tablewrap",
              children: [(0, s.jsxs)("table", {
                className: "dataTable",
                children: [(0, s.jsx)("thead", {
                  children: (0, s.jsxs)("tr", {
                    children: [(0, s.jsx)("th", {
                      children: "年度目标"
                    }), (0, s.jsx)("th", {
                      children: "大类"
                    }), (0, s.jsx)("th", {
                      children: "延期未完成"
                    }), (0, s.jsx)("th", {
                      children: "最长延期"
                    }), (0, s.jsx)("th", {
                      children: "涉及科室"
                    }), (0, s.jsx)("th", {
                      children: "操作"
                    })]
                  })
                }), (0, s.jsx)("tbody", {
                  children: Array.from(new Set(ua.map(i => i.title + "|" + i.category))).map(i => {
                    let C = ua.filter(q => q.title + "|" + q.category === i);
                    return (0, s.jsxs)("tr", {
                      onClick: () => mt(C[0].title + " · 延期预警", C),
                      children: [(0, s.jsx)("td", {
                        children: C[0].title
                      }), (0, s.jsx)("td", {
                        children: C[0].category
                      }), (0, s.jsx)("td", {
                        children: Kl(C.length, C[0].title + "延期目标", () => mt(C[0].title + " · 延期预警", C))
                      }), (0, s.jsxs)("td", {
                        children: [Math.max(...C.map(q => jl(q, I) || 0)), "天"]
                      }), (0, s.jsx)("td", {
                        children: [...new Set(C.map(q => q.department))].join("、")
                      }), (0, s.jsx)("td", {
                        children: (0, s.jsx)(Ta, {
                          size: 14
                        })
                      })]
                    }, i);
                  })
                })]
              }), !ua.length && (0, s.jsx)(gr, {
                title: "暂无延期目标",
                description: "当前截止日内未发现延期未完成目标。"
              })]
            })
          }), (0, s.jsx)(na, {
            title: "延期未关闭事项合集",
            side: (0, s.jsx)("small", {
              children: "按事项来源分组 · 点击查看详情"
            }),
            children: (0, s.jsx)("div", {
              className: "tablewrap",
              children: (0, s.jsxs)("table", {
                className: "dataTable",
                children: [(0, s.jsx)("thead", {
                  children: (0, s.jsxs)("tr", {
                    children: [(0, s.jsx)("th", {
                      children: "来源"
                    }), (0, s.jsx)("th", {
                      children: "延期事项"
                    }), (0, s.jsx)("th", {
                      children: "纳入绩效考核"
                    }), (0, s.jsx)("th", {
                      children: "涉及责任人"
                    }), (0, s.jsx)("th", {
                      children: "操作"
                    })]
                  })
                }), (0, s.jsx)("tbody", {
                  children: fr.map(i => {
                    let C = Bu.filter(q => q.kind === i);
                    return (0, s.jsxs)("tr", {
                      onClick: () => Yl(i + " · 延期预警", C),
                      children: [(0, s.jsx)("td", {
                        children: i
                      }), (0, s.jsx)("td", {
                        children: Kl(C.length, i + "延期", () => Yl(i + " · 延期预警", C))
                      }), (0, s.jsx)("td", {
                        children: Kl(C.filter(q => q.assessment === "是").length, i + "延期且纳入绩效", () => Yl(i + " · 延期且纳入绩效", C.filter(q => q.assessment === "是")))
                      }), (0, s.jsxs)("td", {
                        children: [[...new Set(C.flatMap(q => q.owners))].length, "人"]
                      }), (0, s.jsx)("td", {
                        children: (0, s.jsx)(Ta, {
                          size: 14
                        })
                      })]
                    }, i);
                  })
                })]
              })
            })
          })]
        }), f === "indicators" && (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsxs)("div", {
            className: "notice",
            children: [(0, s.jsx)(ha, {
              size: 16
            }), "完成率以当前全部", Se.length, "条年度目标为分母；按期率以有完整计划日期的已完成目标为分母。点击指标数字查看对应清单。"]
          }), (0, s.jsxs)("div", {
            className: "cards",
            children: [(0, s.jsx)(ct, {
              title: "年度计划目标",
              value: Se.length,
              unit: "项",
              foot: "查看全部年度目标",
              icon: dr,
              onClick: () => mt("全部年度目标", Se)
            }), (0, s.jsx)(ct, {
              title: "已完成目标",
              value: Ql.length,
              unit: "项",
              foot: "查看已完成目标",
              icon: gu,
              tone: "green",
              onClick: () => mt("已完成年度目标", Ql)
            }), (0, s.jsx)(ct, {
              title: "延期未完成目标",
              value: ua.length,
              unit: "项",
              foot: "查看延期目标",
              icon: qt,
              tone: "red",
              onClick: () => mt("延期未完成年度目标", ua)
            }), (0, s.jsx)(ct, {
              title: "会议与日常事项",
              value: Me.length,
              unit: "条",
              foot: "查看全部事项",
              icon: ql,
              onClick: () => Yl("全部会议与日常事项", Me)
            })]
          }), (0, s.jsx)(na, {
            title: "年度目标分组达成情况",
            side: (0, s.jsx)("small", {
              children: "每个指标均可点击查看对应明细"
            }),
            children: (0, s.jsx)("div", {
              className: "tablewrap",
              children: (0, s.jsxs)("table", {
                className: "dataTable",
                children: [(0, s.jsx)("thead", {
                  children: (0, s.jsxs)("tr", {
                    children: [(0, s.jsx)("th", {
                      children: "目标分组"
                    }), (0, s.jsx)("th", {
                      children: "计划数"
                    }), (0, s.jsx)("th", {
                      children: "已完成"
                    }), (0, s.jsx)("th", {
                      children: "按期完成"
                    }), (0, s.jsx)("th", {
                      children: "延期完成"
                    }), (0, s.jsx)("th", {
                      children: "延期未完成"
                    }), (0, s.jsx)("th", {
                      children: "完成率"
                    })]
                  })
                }), (0, s.jsx)("tbody", {
                  children: Array.from(new Set(Se.map(i => i.kpi || "其他目标"))).map(i => {
                    let C = Se.filter(H => (H.kpi || "其他目标") === i),
                      q = C.filter(H => H.actual && H.actual <= I);
                    return (0, s.jsxs)("tr", {
                      onClick: () => mt(i, C),
                      children: [(0, s.jsx)("td", {
                        children: i
                      }), (0, s.jsx)("td", {
                        children: Kl(C.length, i + "计划", () => mt(i + " · 全部目标", C))
                      }), (0, s.jsx)("td", {
                        children: Kl(q.length, i + "已完成", () => mt(i + " · 已完成", q))
                      }), ["按期完成", "延期完成", "已延期"].map(H => {
                        let Ae = C.filter(Ie => rt(Ie, I) === H);
                        return (0, s.jsx)("td", {
                          children: Kl(Ae.length, i + H, () => mt(i + " · " + H, Ae))
                        }, H);
                      }), (0, s.jsx)("td", {
                        children: Kl(C.length ? (q.length / C.length * 100).toFixed(1) + "%" : "—", i + "完成率", () => mt(i + " · 完成率分子（已完成）", q))
                      })]
                    }, i);
                  })
                })]
              })
            })
          }), (0, s.jsx)(na, {
            title: "事项跟进指标",
            children: (0, s.jsx)("div", {
              className: "tablewrap",
              children: (0, s.jsxs)("table", {
                className: "dataTable",
                children: [(0, s.jsx)("thead", {
                  children: (0, s.jsxs)("tr", {
                    children: [(0, s.jsx)("th", {
                      children: "来源"
                    }), (0, s.jsx)("th", {
                      children: "事项数"
                    }), (0, s.jsx)("th", {
                      children: "已完成/关闭"
                    }), (0, s.jsx)("th", {
                      children: "延期"
                    }), (0, s.jsx)("th", {
                      children: "纳入绩效考核"
                    })]
                  })
                }), (0, s.jsx)("tbody", {
                  children: fr.map(i => {
                    let C = Me.filter(q => q.kind === i);
                    return (0, s.jsxs)("tr", {
                      onClick: () => Yl(i, C),
                      children: [(0, s.jsx)("td", {
                        children: i
                      }), [C, C.filter(q => ["已完成", "已关闭"].includes(q.state)), C.filter(q => Va(q, I) === "已延期"), C.filter(q => q.assessment === "是")].map((q, H) => (0, s.jsx)("td", {
                        children: Kl(q.length, i + ["全部事项", "已完成或关闭", "延期事项", "纳入绩效考核"][H], () => Yl(i + " · " + ["全部事项", "已完成 / 关闭", "延期事项", "纳入绩效考核"][H], q))
                      }, H))]
                    }, i);
                  })
                })]
              })
            })
          })]
        }), f === "data" && (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsxs)("div", {
            className: "notice",
            children: [(0, s.jsx)(Lu, {
              size: 16
            }), "以下为项目与事项底单。三期和泽宇的最新底单请在各自的项目进度页更新和下载。更改保存在当前浏览器，可导出JSON备份。"]
          }), (0, s.jsxs)("div", {
            className: "actions",
            style: {
              marginBottom: 18
            },
            children: [(0, s.jsxs)("button", {
              className: "btn",
              onClick: () => Ji("项目统筹中心_数据备份_" + I + ".json", new Blob([JSON.stringify(a, null, 2)], {
                type: "application/json"
              })),
              children: [(0, s.jsx)(Ra, {
                size: 14
              }), "导出全部数据备份"]
            }), (0, s.jsxs)("button", {
              className: "btn",
              onClick: () => We(),
              children: [(0, s.jsx)(Dl, {
                size: 14
              }), "刷新数据"]
            })]
          }), (0, s.jsx)(Rp, {
            data: a,
            onRefresh: () => We(),
            notify: $e
          }), (0, s.jsx)(na, {
            title: "优先顺序待补充 / 待确认",
            side: (0, s.jsx)("small", {
              children: "不以相似名称自动合并项目"
            }),
            children: (0, s.jsxs)("table", {
              className: "dataTable",
              children: [(0, s.jsx)("thead", {
                children: (0, s.jsxs)("tr", {
                  children: [(0, s.jsx)("th", {
                    children: "项目代码"
                  }), (0, s.jsx)("th", {
                    children: "项目名称"
                  }), (0, s.jsx)("th", {
                    children: "原因"
                  })]
                })
              }), (0, s.jsx)("tbody", {
                children: It.filter(i => i.priority.rank == null).map(i => (0, s.jsxs)("tr", {
                  onClick: () => VA(i.code),
                  children: [(0, s.jsx)("td", {
                    className: "code",
                    children: i.code
                  }), (0, s.jsx)("td", {
                    children: i.name
                  }), (0, s.jsx)("td", {
                    children: (0, s.jsx)(Sr, {
                      value: i.priority.match
                    })
                  })]
                }, i.code))
              })]
            })
          }), (0, s.jsx)(na, {
            title: "个人视图演示管理",
            side: (0, s.jsx)("button", {
              className: "link",
              onClick: Bp,
              children: "打开个人视图演示"
            }),
            children: a.shares?.length ? (0, s.jsxs)("table", {
              className: "dataTable",
              children: [(0, s.jsx)("thead", {
                children: (0, s.jsxs)("tr", {
                  children: [(0, s.jsx)("th", {
                    children: "责任人"
                  }), (0, s.jsx)("th", {
                    children: "范围"
                  }), (0, s.jsx)("th", {
                    children: "到期时间"
                  }), (0, s.jsx)("th", {
                    children: "状态"
                  }), (0, s.jsx)("th", {
                    children: "操作"
                  })]
                })
              }), (0, s.jsx)("tbody", {
                children: a.shares.map(i => (0, s.jsxs)("tr", {
                  children: [(0, s.jsx)("td", {
                    children: i.owner
                  }), (0, s.jsx)("td", {
                    children: i.scope
                  }), (0, s.jsx)("td", {
                    children: i.expires.slice(0, 10)
                  }), (0, s.jsx)("td", {
                    children: (0, s.jsx)(Sr, {
                      value: i.revoked ? "已撤销" : new Date(i.expires) < new Date() ? "已过期" : "有效"
                    })
                  }), (0, s.jsx)("td", {
                    children: !i.revoked && (0, s.jsx)("button", {
                      className: "btn small danger",
                      onClick: async () => {
                        try {
                          await pt("revoke", {
                            id: i.id
                          }), We(), $e("链接已撤销");
                        } catch (C) {
                          $e(C.message);
                        }
                      },
                      children: "撤销"
                    })
                  })]
                }, i.id))
              })]
            }) : (0, s.jsx)(gr, {
              title: "尚未生成个人链接",
              description: "本地版可演示按责任人筛选和填写。多人共享链接需部署公司服务器。"
            })
          }), (0, s.jsx)(na, {
            title: "数据处理说明",
            children: (0, s.jsxs)("div", {
              className: "summaryBox",
              style: {
                fontSize: 12
              },
              children: [a.meta.notes.map((i, C) => (0, s.jsxs)("div", {
                children: [C + 1, ". ", i]
              }, i)), (0, s.jsx)("div", {
                children: "5. 原表“唐钢”和“唐刚”等不同写法分别保留，不自动认定为同一人。"
              }), (0, s.jsx)("div", {
                children: "6. 本版尚未接入钉钉免登、自动消息和大模型；进度简报采用确定性统计。"
              })]
            })
          })]
        }), f === "logs" && (0, s.jsx)(na, {
          title: "在线修改记录",
          side: (0, s.jsx)("small", {
            children: "最近200条 · 原始导入不计入修改"
          }),
          children: a.logs?.length ? (0, s.jsx)("div", {
            className: "tablewrap",
            children: (0, s.jsxs)("table", {
              className: "dataTable",
              children: [(0, s.jsx)("thead", {
                children: (0, s.jsxs)("tr", {
                  children: [(0, s.jsx)("th", {
                    children: "更新时间"
                  }), (0, s.jsx)("th", {
                    children: "记录"
                  }), (0, s.jsx)("th", {
                    children: "操作者"
                  }), (0, s.jsx)("th", {
                    children: "操作"
                  })]
                })
              }), (0, s.jsx)("tbody", {
                children: a.logs.map(i => (0, s.jsxs)("tr", {
                  onClick: () => R({
                    ...i,
                    kind: "log"
                  }),
                  children: [(0, s.jsx)("td", {
                    className: "nowrap",
                    children: new Date(i.created_at).toLocaleString("zh-CN", {
                      timeZone: "Asia/Shanghai"
                    })
                  }), (0, s.jsx)("td", {
                    className: "code",
                    children: i.record_id
                  }), (0, s.jsx)("td", {
                    children: i.actor
                  }), (0, s.jsx)("td", {
                    className: "link",
                    children: "查看变更前后"
                  })]
                }, i.id))
              })]
            })
          }) : (0, s.jsx)(gr, {
            title: "暂无在线修改记录",
            description: "更新任一事项或目标后，这里会记录修改前后内容与操作时间。"
          })
        }), w3(), (0, s.jsxs)("footer", {
          className: "footer",
          children: [(0, s.jsx)("span", {
            children: "项目统筹中心 · 项目管理部　|　本地试用版 V1.0"
          }), (0, s.jsxs)("span", {
            children: ["资料导入：2026.11.17　 ·　统计截止：", I, "　 ·　数据按实际反馈更新"]
          })]
        })]
      })]
    }), N && (0, s.jsx)("div", {
      className: "toast",
      role: "status",
      children: N
    }), g && (0, s.jsx)("div", {
      className: "overlay" + (g.kind === "newTask" ? " centeredOverlay" : ""),
      onClick: () => {
        g.kind !== "newTask" && R(null);
      },
      children: (0, s.jsxs)("section", {
        className: "drawer " + (g.kind === "newTask" ? "largeDialog " : "") + (["goalGroup", "project", "projectList", "deviationList", "taskGroup", "trash", "projectSubset"].includes(g.kind) ? "wide" : ""),
        role: "dialog",
        "aria-modal": "true",
        "aria-labelledby": "detailTitle",
        onClick: i => i.stopPropagation(),
        children: [(0, s.jsxs)("div", {
          className: "drawerhead",
          children: [(0, s.jsxs)("div", {
            children: [(0, s.jsx)("div", {
              className: "eyebrow",
              children: g.kind === "project" ? "PROJECT DETAIL" : g.kind === "task" ? "ACTION DETAIL" : "PROJECT COORDINATION CENTER"
            }), (0, s.jsx)("h2", {
              id: "detailTitle",
              children: ["taskGroup", "projectSubset"].includes(g.kind) ? g.title : g.kind === "newTask" ? g.minutesWorkflow ? "会议纪要整理" : g.taskKind === Ge ? "录入项目专项会议事项" : "新增事项" : g.kind === "deleteTask" ? "删除事项" : g.kind === "trash" ? "已删除事项" : g.kind === "goalGroup" ? g.title : g.kind === "projectList" ? "研发项目清单" : g.kind === "deviationList" ? "偏离分析与纠偏措施" : g.kind === "project" ? g.code + " · 项目详情" : g.kind === "goal" ? "年度目标详情" : g.kind === "task" ? "事项详情与进度反馈" : g.kind === "engineering" ? "工程事项详情" : g.kind === "summary" ? "项目进度简报" : g.kind === "log" ? "变更记录" : "偏离分析与纠偏措施"
            })]
          }), K && g.kind === "project" && (0, s.jsx)("button", {
            className: "btn small",
            onClick: () => {
              R(K), xe(null);
            },
            children: "← 返回目标清单"
          }), (0, s.jsx)("button", {
            className: "iconbtn",
            "aria-label": "关闭详情",
            onClick: () => R(null),
            children: (0, s.jsx)(tl, {
              size: 21
            })
          })]
        }), (0, s.jsxs)("div", {
          className: "drawerbody",
          children: [g.kind === "goalGroup" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsxs)("div", {
              className: "notice",
              children: [(0, s.jsx)(ha, {
                size: 15
              }), (0, s.jsxs)("div", {
                children: [g.rows.length, "项目标 · 已完成", g.rows.filter(i => i.actual && i.actual <= I).length, "项 · 未完成", g.rows.filter(i => !i.actual || i.actual > I).length, "项。点击任一项目查看完整项目详情。"]
              })]
            }), Np(g.rows, !1, !0)]
          }), g.kind === "projectList" && Fp(), g.kind === "projectSubset" && Fp(g.rows, g.exact), g.kind === "taskGroup" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsxs)("div", {
              className: "notice",
              children: [(0, s.jsx)(ha, {
                size: 15
              }), g.rows.length, "条事项 · 点击事项查看完整内容并编辑。"]
            }), Jp(g.rows.map(i => Me.find(C => C.id === i.id)).filter(Boolean))]
          }), g.kind === "newTask" && vt && (0, s.jsx)(yp, {
            initialKind: g.taskKind,
            minutesWorkflow: g.minutesWorkflow,
            tasks: Me,
            trash: a.trash || [],
            busy: _,
            initialProject: g.taskKind === Ge && ke || "",
            meetingProjects: [...new Set(Ir.map(i => i.project).filter(Boolean))],
            onCreate: d3,
            onCancel: () => R(null)
          }), g.kind === "deleteTask" && vt && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsx)("div", {
              className: "notice warn",
              children: "删除后该事项将从当前清单和统计中移除，可在“已删除事项”中恢复。历史底单再次导入时会跳过这条已删除记录。"
            }), (0, s.jsx)("div", {
              className: "longtext",
              children: g.content
            }), (0, s.jsx)(Fl, {
              names: g.owners
            }), (0, s.jsxs)("div", {
              className: "formactions actions",
              children: [(0, s.jsx)("button", {
                className: "btn",
                onClick: () => R(null),
                children: "取消"
              }), (0, s.jsx)("button", {
                className: "btn danger",
                disabled: _,
                onClick: () => f3(g),
                children: "确认删除事项"
              })]
            })]
          }), g.kind === "trash" && vt && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsxs)("div", {
              className: "notice",
              children: [(0, s.jsx)(ha, {
                size: 15
              }), "删除事项保存在这里，恢复后会重新计入清单和统计。"]
            }), (a.trash || []).map(i => (0, s.jsxs)("div", {
              className: "historyitem",
              children: [(0, s.jsxs)("small", {
                children: [i.record.kind, " · ", new Date(i.deletedAt).toLocaleDateString("zh-CN", {
                  timeZone: "Asia/Shanghai"
                })]
              }), (0, s.jsx)("p", {
                children: i.record.content
              }), (0, s.jsxs)("div", {
                className: "actions",
                children: [(0, s.jsx)(Fl, {
                  names: i.record.owners
                }), (0, s.jsx)("button", {
                  className: "btn small",
                  disabled: _,
                  onClick: () => c3(i.id),
                  children: "恢复事项"
                })]
              })]
            }, i.id)), !(a.trash || []).length && (0, s.jsx)(gr, {
              title: "暂无已删除事项",
              description: "删除后的会议与日常事项会出现在这里。"
            })]
          }), g.kind === "deviationList" && (0, s.jsx)("div", {
            className: "tablewrap",
            children: (0, s.jsxs)("table", {
              className: "dataTable",
              children: [(0, s.jsx)("thead", {
                children: (0, s.jsxs)("tr", {
                  children: [(0, s.jsx)("th", {
                    children: "项目"
                  }), (0, s.jsx)("th", {
                    children: "原计划"
                  }), (0, s.jsx)("th", {
                    children: "纠偏计划"
                  }), (0, s.jsx)("th", {
                    children: "原因分类"
                  }), (0, s.jsx)("th", {
                    children: "延期原因"
                  })]
                })
              }), (0, s.jsx)("tbody", {
                children: XA.map(i => (0, s.jsxs)("tr", {
                  onClick: () => R({
                    ...i,
                    kind: "deviation"
                  }),
                  children: [(0, s.jsx)("td", {
                    className: "code",
                    children: i.code
                  }), (0, s.jsx)("td", {
                    children: i.original
                  }), (0, s.jsx)("td", {
                    children: i.adjusted
                  }), (0, s.jsx)("td", {
                    children: i.cause
                  }), (0, s.jsx)("td", {
                    style: {
                      maxWidth: 400
                    },
                    children: (0, s.jsx)("span", {
                      className: "clamp",
                      children: i.reason
                    })
                  })]
                }, i.id))
              })]
            })
          }), g.kind === "project" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsx)("h3", {
              style: {
                fontSize: 20,
                marginTop: 4
              },
              children: g.name
            }), (0, s.jsxs)("div", {
              className: "detailgrid",
              children: [(0, s.jsx)(Oe, {
                label: "项目代码",
                value: g.code
              }), (0, s.jsx)(Oe, {
                label: "类型",
                value: g.category + " / " + g.subtype
              }), (0, s.jsx)(Oe, {
                label: "牵头科室",
                value: g.department
              }), (0, s.jsx)(Oe, {
                label: "责任人",
                value: (0, s.jsx)(Fl, {
                  names: g.owners
                })
              }), (0, s.jsx)(Oe, {
                label: "优先顺序",
                value: g.priority.rank ?? g.priority.match
              }), (0, s.jsx)(Oe, {
                label: "排序所属分组",
                value: g.priority.group || g.priority.candidates?.map(i => i.group + "：第" + i.rank).join("；") || "待确认"
              })]
            }), g.names?.length > 1 && (0, s.jsxs)("div", {
              className: "notice",
              children: ["同一项目代码在原表存在不同名称写法，均已保留：", g.names.join("；")]
            }), (0, s.jsxs)("div", {
              className: "sectionTitle",
              children: ["年度目标 ", (0, s.jsx)("span", {
                className: "pillcount",
                children: Se.filter(i => i.code === g.code).length
              })]
            }), Np(Se.filter(i => i.code === g.code), !0), (0, s.jsx)("div", {
              className: "sectionTitle",
              children: "偏离分析与纠偏措施"
            }), XA.filter(i => Ou(i.code, g.code)).map(i => (0, s.jsxs)("div", {
              className: "historyitem",
              children: [(0, s.jsxs)("small", {
                children: [i.cause, " · 原计划 ", i.original, " → ", i.adjusted]
              }), (0, s.jsx)("p", {
                children: i.reason
              }), (0, s.jsx)("p", {
                children: i.measures
              }), (0, s.jsx)("p", {
                children: i.siteMeasures
              }), (0, s.jsx)("div", {
                className: "sourceline",
                children: Lr(i)
              })]
            }, i.id)), !XA.some(i => Ou(i.code, g.code)) && (0, s.jsx)("p", {
              className: "muted",
              style: {
                fontSize: 12
              },
              children: "暂无按项目代码匹配的偏离记录。"
            }), (0, s.jsx)("div", {
              className: "sectionTitle",
              children: "关联会议与日常事项"
            }), Me.filter(i => Ou(i.content, g.code)).map(i => (0, s.jsxs)("div", {
              className: "listitem",
              onClick: () => R({
                ...i,
                taskKind: i.kind,
                kind: "task"
              }),
              children: [(0, s.jsxs)("div", {
                className: "itembody",
                children: [(0, s.jsx)("strong", {
                  className: "clamp",
                  style: {
                    whiteSpace: "normal"
                  },
                  children: i.content
                }), (0, s.jsxs)("small", {
                  children: [i.kind, " · ", i.owners.join("、")]
                })]
              }), (0, s.jsx)($a, {
                size: 14
              })]
            }, i.id)), !Me.some(i => Ou(i.content, g.code)) && (0, s.jsx)("p", {
              className: "muted",
              style: {
                fontSize: 12
              },
              children: "暂无明确包含该项目代码的事项。"
            }), (0, s.jsx)("div", {
              className: "sectionTitle",
              children: "关联泽宇工程事项"
            }), Yi.filter(i => Ou(i.code + " " + i.title, g.code)).map(i => (0, s.jsxs)("div", {
              className: "listitem",
              onClick: () => R({
                ...i,
                kind: "engineering"
              }),
              children: [(0, s.jsxs)("div", {
                className: "itembody",
                children: [(0, s.jsxs)("strong", {
                  children: [i.region, " · ", i.title]
                }), (0, s.jsx)("small", {
                  children: i.dueRaw || "未填日期"
                })]
              }), (0, s.jsx)($a, {
                size: 14
              })]
            }, i.id)), (0, s.jsx)("div", {
              className: "sectionTitle",
              children: "项目基础信息维护"
            }), (0, s.jsx)("div", {
              className: "notice",
              children: "项目层面的名称、科室或责任人修改，将同步至本项目的全部年度目标；单个目标也可单独编辑。"
            }), (0, s.jsx)(qu, {
              record: g,
              canManage: vt,
              suggestions: br,
              kind: "projects",
              busy: _,
              onSave: i => HA(g, "projects", i)
            }, g.id)]
          }), g.kind === "goal" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsx)("span", {
              className: "badge",
              children: g.code
            }), (0, s.jsx)("h3", {
              style: {
                fontSize: 19,
                lineHeight: 1.7,
                margin: "12px 0"
              },
              children: g.title
            }), (0, s.jsx)("div", {
              className: "subtitle",
              children: g.name
            }), (0, s.jsxs)("div", {
              className: "detailgrid",
              children: [(0, s.jsx)(Oe, {
                label: "责任人",
                value: (0, s.jsx)(Fl, {
                  names: g.owners
                })
              }), (0, s.jsx)(Oe, {
                label: "牵头科室",
                value: g.department
              }), (0, s.jsx)(Oe, {
                label: "计划完成（最早）",
                value: g.planStart || "未提供"
              }), (0, s.jsx)(Oe, {
                label: "计划完成（最晚 / 核算日）",
                value: g.due || "未提供"
              }), (0, s.jsx)(Oe, {
                label: "实际完成",
                value: g.actual || "未完成 / 未提供"
              }), (0, s.jsx)(Oe, {
                label: "核算状态",
                value: (0, s.jsx)(Sr, {
                  value: rt(g, I)
                })
              }), (0, s.jsx)(Oe, {
                label: "原表状态（保留）",
                value: g.sourceStatus || "未填"
              }), (0, s.jsx)(Oe, {
                label: "延期天数",
                value: jl(g, I) == null ? "无法计算" : jl(g, I) + "天"
              })]
            }), g.sourceStatus?.includes("完成") && !g.actual && (0, s.jsxs)("div", {
              className: "notice warn",
              children: [(0, s.jsx)(ha, {
                size: 15
              }), "原表标记为完成，但未提供实际完成日期；本版按日期计算，请补充实际日期后确认。"]
            }), g.planChanges?.length > 0 && (0, s.jsxs)("div", {
              className: "notice",
              children: ["首次计划：", g.originalPlanStart || "未填", " 至 ", g.originalDue || "未填", " · 已调整", g.planChanges.length, "次，变更前后记录可在系统日志查看。"]
            }), (0, s.jsxs)("div", {
              className: "sourceline",
              children: ["来源：", Lr(g)]
            }), (0, s.jsx)(qu, {
              record: g,
              canManage: vt,
              suggestions: br,
              kind: "goals",
              busy: _,
              onSave: i => HA(g, "goals", i)
            }, g.id)]
          }), g.kind === "task" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsxs)("div", {
              className: "actions",
              children: [(0, s.jsx)("span", {
                className: "badge",
                children: g.taskKind || Me.find(i => i.id === g.id)?.kind
              }), (0, s.jsx)(Sr, {
                value: Va(g, I)
              }), g.assessment === "是" && (0, s.jsx)("span", {
                className: "badge orange",
                children: "纳入绩效"
              })]
            }), g.taskKind === Ge && (0, s.jsx)("p", {
              className: "muted",
              children: A3(g)
            }), (0, s.jsx)("div", {
              className: "longtext",
              style: {
                margin: "18px 0",
                fontSize: 14
              },
              children: g.content
            }), (0, s.jsxs)("div", {
              className: "detailgrid",
              children: [(0, s.jsx)(Oe, {
                label: "责任人",
                value: (0, s.jsx)(Fl, {
                  names: g.owners
                })
              }), (0, s.jsx)(Oe, {
                label: "责任部门",
                value: g.department || "未提供"
              }), g.departmentBasis && (0, s.jsx)(Oe, {
                label: "责任部门补充依据",
                value: g.departmentBasis
              }), (0, s.jsx)(Oe, {
                label: "原计划完成时间",
                value: g.due || g.dueRaw || "未提供"
              }), (0, s.jsx)(Oe, {
                label: "完成进度",
                value: (0, s.jsx)(Jl, {
                  value: g.progress
                })
              })]
            }), g.informationSource && (0, s.jsx)(Oe, {
              label: "信息来源",
              value: g.informationSource
            }), (0, s.jsx)("div", {
              className: "sectionTitle",
              children: "当前进度反馈"
            }), (0, s.jsx)(Ul, {
              children: (0, s.jsx)(vA, {
                task: Me.find(i => i.id === g.id) || g,
                save: $i
              })
            }), (0, s.jsx)(Xn, {
              history: Me.find(i => i.id === g.id)?.progressHistory || g.progressHistory
            }), (0, s.jsxs)("div", {
              className: "sourceline",
              children: ["来源：", Lr(g), g.updatedAt && " · 最近更新：" + new Date(g.updatedAt).toLocaleString("zh-CN", {
                timeZone: "Asia/Shanghai"
              })]
            }), (0, s.jsx)(qu, {
              record: g,
              canManage: vt,
              hideFeedback: !0,
              suggestions: br,
              kind: "tasks",
              busy: _,
              onSave: i => HA(g, "tasks", i)
            }, g.id), g.history?.length > 0 && (0, s.jsxs)(s.Fragment, {
              children: [(0, s.jsx)("div", {
                className: "sectionTitle",
                children: "原表历史反馈"
              }), g.history.map(i => (0, s.jsxs)("div", {
                className: "historyitem",
                children: [(0, s.jsx)("small", {
                  children: i.label
                }), (0, s.jsx)("p", {
                  children: i.content
                })]
              }, i.label))]
            })]
          }), g.kind === "engineering" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsx)("span", {
              className: "badge",
              children: g.region
            }), (0, s.jsx)("h3", {
              style: {
                fontSize: 18,
                lineHeight: 1.8
              },
              children: g.title
            }), (0, s.jsxs)("div", {
              className: "detailgrid",
              children: [(0, s.jsx)(Oe, {
                label: "对应项目",
                value: g.code || "未提供"
              }), (0, s.jsx)(Oe, {
                label: "责任人",
                value: (0, s.jsx)(Fl, {
                  names: g.owners
                })
              }), (0, s.jsx)(Oe, {
                label: "责任部门",
                value: g.department || "待补充"
              }), g.departmentInferred && (0, s.jsx)(Oe, {
                label: "部门建议依据（可修改）",
                value: g.departmentBasis
              }), (0, s.jsx)(Oe, {
                label: "原计划时间（原文）",
                value: g.due || g.dueRaw || "未提供"
              }), (0, s.jsx)(Oe, {
                label: "事项类型",
                value: g.detail
              })]
            }), (0, s.jsx)("div", {
              className: "sectionTitle",
              children: "最新进展"
            }), (0, s.jsx)("div", {
              className: "longtext",
              children: g.update || "未提供"
            }), g.risk && (0, s.jsxs)(s.Fragment, {
              children: [(0, s.jsx)("div", {
                className: "sectionTitle",
                children: "瓶颈问题"
              }), (0, s.jsx)("div", {
                className: "longtext",
                children: g.risk
              })]
            }), (0, s.jsxs)("div", {
              className: "sourceline",
              children: ["来源：", Lr(g)]
            }), (0, s.jsx)(qu, {
              record: g,
              canManage: vt,
              suggestions: br,
              kind: "engineering",
              busy: _,
              onSave: i => HA(g, "engineering", i)
            }, g.id)]
          }), g.kind === "deviation" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsx)("span", {
              className: "badge",
              children: g.code
            }), (0, s.jsxs)("div", {
              className: "detailgrid",
              children: [(0, s.jsx)(Oe, {
                label: "原计划",
                value: g.original
              }), (0, s.jsx)(Oe, {
                label: "纠偏计划",
                value: g.adjusted
              }), (0, s.jsx)(Oe, {
                label: "延迟时间",
                value: g.delay
              }), (0, s.jsx)(Oe, {
                label: "原因大类",
                value: g.cause
              })]
            }), [["延期原因", g.reason], ["研发措施", g.measures], ["内江基地措施", g.siteMeasures], ["备注", g.notes]].map(([i, C]) => (0, s.jsxs)("div", {
              children: [(0, s.jsx)("div", {
                className: "sectionTitle",
                children: i
              }), (0, s.jsx)("div", {
                className: "longtext",
                children: C || "未提供"
              })]
            }, i)), (0, s.jsxs)("div", {
              className: "sourceline",
              children: ["来源：", Lr(g)]
            })]
          }), g.kind === "summary" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsxs)("div", {
              className: "notice",
              children: [(0, s.jsx)(ha, {
                size: 16
              }), "以下为当前本地数据的规则统计简报，尚未接入大模型。导入资料包含历史快照，结论以负责人最新反馈为准。"]
            }), (0, s.jsx)("div", {
              className: "summaryBox",
              id: "summary",
              children: `截至${I}，平台纳入研发项目${It.length}个，年度目标${Se.length}项。

一、目标执行
已完成${Ql.length}项，完成率${(Ql.length / Se.length * 100).toFixed(1)}%；其中按期完成${Vp.length}项、延期完成${Tp.length}项。当前延期未完成${ua.length}项。

二、事项跟进
会议事项${Me.filter(i => i.kind !== "日常事项").length}条，日常事项${Me.filter(i => i.kind === "日常事项").length}条；延期未关闭事项${Bu.length}条。

三、工程进度
泽宇工程建设与验收事项${Yi.length}条，已记录瓶颈${Yi.filter(i => i.risk).length}条。

四、需协调的延期目标
${ua.slice(0, 8).map(i => `${i.code} ${i.title}：原计划${i.due}，延期${jl(i, I)}天，责任人${i.owners.join("、")}。`).join(`
`)}

五、数据完善
${It.filter(i => i.priority.rank == null).length}个项目优先顺序待补充或确认；${Se.filter(i => !i.due).length}条年度目标缺少完整计划日期，建议优先补齐。`
            }), (0, s.jsxs)("button", {
              className: "btn primary",
              onClick: () => Ji("项目统筹中心_进度简报_" + I + ".txt", new Blob([document.getElementById("summary")?.textContent || ""], {
                type: "text/plain;charset=utf-8"
              })),
              children: [(0, s.jsx)(Ra, {
                size: 14
              }), "下载简报"]
            })]
          }), g.kind === "log" && (0, s.jsxs)(s.Fragment, {
            children: [(0, s.jsxs)("div", {
              className: "sourceline",
              children: [g.actor, " · ", new Date(g.created_at).toLocaleString("zh-CN", {
                timeZone: "Asia/Shanghai"
              })]
            }), (() => {
              let i = JSON.parse(g.before),
                C = JSON.parse(g.after);
              return Object.keys(C).filter(q => JSON.stringify(i[q]) !== JSON.stringify(C[q]) && q !== "updatedAt").map(q => (0, s.jsxs)("div", {
                children: [(0, s.jsx)("div", {
                  className: "sectionTitle",
                  children: {
                    update: "进度详情",
                    progress: "完成进度",
                    state: "状态",
                    forecast: "预计完成",
                    actual: "实际完成",
                    notes: "备注",
                    risk: "瓶颈问题",
                    content: "事项内容",
                    department: "责任部门 / 牵头科室",
                    owners: "责任人",
                    priority: "重要级别 / 优先顺序",
                    due: "计划完成日期",
                    dueRaw: "计划时间原文",
                    planStart: "计划完成（最早）",
                    name: "项目名称",
                    title: "目标 / 事项分类",
                    assessment: "是否纳入绩效考核",
                    informationSource: "信息来源",
                    originalDue: "首次计划完成日期",
                    planChanges: "计划变更记录"
                  }[q] || q
                }), (0, s.jsxs)("div", {
                  className: "detailgrid",
                  children: [(0, s.jsx)(Oe, {
                    label: "修改前",
                    value: (0, s.jsx)("div", {
                      className: "longtext",
                      children: ju(i[q]) || "空"
                    })
                  }), (0, s.jsx)(Oe, {
                    label: "修改后",
                    value: (0, s.jsx)("div", {
                      className: "longtext",
                      children: ju(C[q]) || "空"
                    })
                  })]
                })]
              }, q));
            })()]
          })]
        })]
      })
    }), Re && (0, s.jsx)("div", {
      className: "overlay",
      style: {
        justifyContent: "center"
      },
      onClick: () => D(!1),
      children: (0, s.jsxs)("div", {
        className: "sharewrap",
        role: "dialog",
        "aria-modal": "true",
        "aria-label": "生成个人视图演示",
        onClick: i => i.stopPropagation(),
        children: [(0, s.jsxs)("div", {
          style: {
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between"
          },
          children: [(0, s.jsx)("h2", {
            children: "生成个人视图演示"
          }), (0, s.jsx)("button", {
            className: "iconbtn",
            "aria-label": "关闭分享",
            onClick: () => D(!1),
            children: (0, s.jsx)(tl, {
              size: 19
            })
          })]
        }), (0, s.jsx)("p", {
          className: "subtitle",
          style: {
            marginTop: 10
          },
          children: "选择责任人，演示该责任人的事项列表与进度填写。"
        }), (0, s.jsxs)("div", {
          className: "formfield",
          children: [(0, s.jsx)("label", {
            children: "责任人"
          }), (0, s.jsxs)("select", {
            value: J,
            onChange: i => {
              re(i.target.value), ne("");
            },
            children: [(0, s.jsx)("option", {
              value: "",
              children: "请选择责任人"
            }), br.map(i => (0, s.jsx)("option", {
              children: i
            }, i))]
          })]
        }), (0, s.jsxs)("div", {
          className: "formgrid",
          children: [(0, s.jsxs)("div", {
            className: "formfield",
            children: [(0, s.jsx)("label", {
              children: "事项范围"
            }), (0, s.jsx)("select", {
              value: Y,
              onChange: i => {
                F(i.target.value), ne("");
              },
              children: ["全部事项", ...fr].map(i => (0, s.jsx)("option", {
                children: i
              }, i))
            })]
          }), (0, s.jsxs)("div", {
            className: "formfield",
            children: [(0, s.jsx)("label", {
              children: "演示模式"
            }), (0, s.jsxs)("select", {
              value: Z,
              onChange: i => Be(+i.target.value),
              children: [(0, s.jsx)("option", {
                value: "7",
                children: "7天"
              }), (0, s.jsx)("option", {
                value: "30",
                children: "30天"
              }), (0, s.jsx)("option", {
                value: "90",
                children: "90天"
              })]
            })]
          })]
        }), (0, s.jsxs)("div", {
          className: "shareWarning",
          children: ["本地版个人视图仅演示筛选和填写流程。此HTML包含全部数据，不提供人员身份验证或权限隔离，请勿将整个文件作为个人专属链接分发。多人共享编辑需部署公司服务器。", (0, s.jsx)("br", {}), "所选范围当前有 ", Me.filter(i => Bc(i, J) && (Y === "全部事项" || i.kind === Y)).length, " 条事项。"]
        }), ce && (0, s.jsxs)(s.Fragment, {
          children: [(0, s.jsx)("div", {
            className: "shareUrl",
            children: ce
          }), (0, s.jsxs)("button", {
            className: "btn",
            onClick: () => y3(ce),
            children: [(0, s.jsx)($s, {
              size: 14
            }), "复制链接"]
          }), (0, s.jsxs)("a", {
            className: "btn",
            href: ce,
            target: "_blank",
            rel: "noreferrer",
            style: {
              marginLeft: 8,
              textDecoration: "none"
            },
            children: [(0, s.jsx)(eA, {
              size: 14
            }), "预览个人视图"]
          })]
        }), (0, s.jsx)("div", {
          className: "formactions",
          children: (0, s.jsxs)("button", {
            className: "btn primary",
            disabled: _ || !J,
            onClick: x3,
            children: [(0, s.jsx)(Iu, {
              size: 14
            }), _ ? "正在生成…" : ce ? "重新打开个人视图" : "打开个人视图"]
          })
        })]
      })
    })]
  });
}
function Oe({
  label: e,
  value: t
}) {
  return (0, s.jsxs)("div", {
    className: "detailfield",
    children: [(0, s.jsx)("label", {
      children: e
    }), t || "—"]
  });
}
