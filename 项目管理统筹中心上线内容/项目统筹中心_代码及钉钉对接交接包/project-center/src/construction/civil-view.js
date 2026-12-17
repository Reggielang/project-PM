// 土建项目操作界面。
var ol = $(kt());
var M = $(he());
function Ip({
  projects: e,
  asOf: t,
  onCreateProject: a,
  onRename: l,
  onCreateRow: n,
  onCreateColumn: addColumn,
  onEditCell: editCell,
  onEdit: r,
  onStar: u
}) {
  let [A, o] = (0, ol.useState)(null),
    [d, f] = (0, ol.useState)("acceptance"),
    [p, c] = (0, ol.useState)(() => new Set()),
    [m, x] = (0, ol.useState)(null),
    [y, L] = (0, ol.useState)(!1),
    [v, h] = (0, ol.useState)(""),
    [S, w] = (0, ol.useState)(qn),
    [k, E] = (0, ol.useState)(!1),
    [b, I] = (0, ol.useState)(""),
    O = e.find(P => P.id === d) || e[0],
    customColumns = O?.columns || [],
    g = new Map();
  for (let P of O?.rows || []) {
    let z = g.get(P.parent) || [];
    z.push(P), g.set(P.parent, z);
  }
  function R(P = "", z = 0, j = !1) {
    return (g.get(P) || []).flatMap(K => [{
      row: K,
      depth: z
    }, ...(j || !p.has(K.id) ? R(K.id, z + 1, j) : [])]);
  }
  function N(P) {
    h(""), x(P);
  }
  async function se(P) {
    if (P.preventDefault(), y) return;
    let z = new FormData(P.currentTarget),
      j = K => String(z.get(K) || "");
    L(!0), h("");
    try {
      if (m === "project") {
        let K = await a(j("name"));
        f(K), c(new Set());
      } else if (m === "column" && O) {
        await addColumn({
          projectId: O.id,
          name: j("columnName")
        });
      } else if (O) {
        let K = j("parent");
        await n({
          projectId: O.id,
          parent: K,
          number: j("number"),
          title: j("title")
        }), c(xe => {
          let Pe = new Set(xe),
            we = O.rows.find(Ne => Ne.id === K);
          for (; we;) {
            Pe.delete(we.id);
            let Ne = we.parent;
            we = O.rows.find(ke => ke.id === Ne);
          }
          return Pe;
        });
      }
      x(null);
    } catch (K) {
      h(K instanceof Error ? K.message : "保存失败，请重试");
    } finally {
      L(!1);
    }
  }
  function _(P, z, j) {
    let K = z === "status" ? "projectStatus" : ["progress", "department", "owner"].includes(z) ? "projectCell" : "projectShortCell",
      xe = P[z] || "",
      Pe = Kc(z) ? P.styles?.[z] || [] : void 0;
    return (0, M.jsx)(ut, {
      record: {
        id: P.id,
        version: P.version,
        [K]: xe
      },
      field: K,
      fieldLabel: j,
      allowed: !0,
      formatting: Pe,
      save: (we, Ne, ke, Ha) => r({
        projectId: O.id,
        rowId: P.id,
        field: z,
        value: ke[K],
        styles: Ha,
        version: Ne
      }),
      children: z === "status" && xe ? (0, M.jsx)("span", {
        className: "badge " + (xe === "按时完成" ? "green" : xe === "延期完成" ? "red" : xe === "进行中" ? "orange" : "gray"),
        children: xe === "已完成" ? "已完成（待确认）" : xe
      }) : (0, M.jsx)("span", {
        className: z === "progress" ? "civilFeedback" : void 0,
        children: Pe?.length ? (0, M.jsx)(Tt, {
          text: xe,
          styles: Pe
        }) : xe || "—"
      })
    });
  }
  let fe = R("", 0, !0);
  function Re(P) {
    let z = P.completion == null || P.completion === "" ? null : Number(P.completion);
    return (0, M.jsx)(ut, {
      record: {
        id: P.id,
        version: P.version,
        progress: z
      },
      field: "progress",
      fieldLabel: "完成比例",
      allowed: !0,
      save: (j, K, xe) => r({
        projectId: O.id,
        rowId: P.id,
        field: "completion",
        value: String(xe.progress ?? ""),
        version: K
      }),
      children: (0, M.jsx)(Jl, {
        value: z ?? (ea(P.status) ? 100 : P.status === "未启动" ? 0 : null)
      })
    });
  }
  let D = e.map(P => ({
      id: P.id,
      name: P.name,
      rows: j2(P)
    })),
    J = Cn(D.find(P => P.id === O?.id)?.rows || [], t),
    re = A === "late" ? new Set(J.late.map(P => P.id)) : A === "blocked" ? new Set(J.blocked.map(P => P.id)) : null;
  function Y(P, z) {
    f(P), o(z), c(new Set()), w(qn), N(null);
  }
  let F = fe.filter(({
      row: P
    }) => (!re || re.has(P.id)) && Di(S, [P.number, P.title, P.department, P.progress, ...customColumns.map(column => P.cells?.[column.id])], [P.owner])),
    Z = F.filter(({
      row: P
    }) => P.status !== "已关闭" && !civilComplete(P)).length,
    Be = S.onlyOpen ? F.filter(({
      row: P
    }) => P.status !== "已关闭" && !civilComplete(P)) : F,
    ce = !!(re || S.query.trim() || S.owner.trim() || S.onlyOpen),
    ne = new Set(Be.map(({
      row: P
    }) => P.id)),
    Xe = new Set(ne),
    B = new Map(fe.map(({
      row: P
    }) => [P.id, P]));
  if (ce) for (let {
    row: P
  } of Be) {
    let z = P.parent;
    for (; z && !Xe.has(z);) Xe.add(z), z = B.get(z)?.parent || "";
  }
  let Le = ce ? fe.filter(({
    row: P
  }) => Xe.has(P.id)) : R();
  async function ra(P, z) {
    await r({
      projectId: O.id,
      rowId: P.id,
      field: "parent",
      value: z,
      version: P.version
    }), c(j => new Set([...j].filter(K => !Qc(O.rows, z, K))));
  }
  async function Vt(P, z) {
    if (!k) {
      E(!0), I("");
      try {
        await ra(P, z);
      } catch (j) {
        I(j instanceof Error ? j.message : "层级调整失败，请重试");
      } finally {
        E(!1);
      }
    }
  }
  function Nt(P) {
    let z = O.rows.find(we => we.id === P.parent),
      j = g.get(P.parent) || [],
      K = j[j.indexOf(P) - 1],
      xe = new Set(R(P.id, 0, !0).map(({
        row: we
      }) => we.id));
    xe.add(P.id);
    let Pe = [{
      value: "",
      label: "作为大类"
    }, ...fe.filter(({
      row: we
    }) => !xe.has(we.id)).map(({
      row: we,
      depth: Ne
    }) => ({
      value: we.id,
      label: "　".repeat(Ne) + [we.number, we.title].filter(Boolean).join(" ")
    }))];
    return (0, M.jsx)("div", {
      className: "civilLevelTools",
      children: (0, M.jsxs)("div", {
        className: "civilLevelActions",
        role: "group",
        "aria-label": "调整层级 · " + P.title,
        children: [(0, M.jsx)("button", {
          type: "button",
          disabled: !z || k,
          title: "升到上级所在层",
          onClick: () => z && void Vt(P, z.parent),
          children: "升一级"
        }), (0, M.jsx)("button", {
          type: "button",
          disabled: !K || k,
          title: K ? "移到「" + K.title + "」下" : "同级没有上一项",
          onClick: () => K && void Vt(P, K.id),
          children: "降一级"
        }), (0, M.jsx)(ut, {
          record: {
            id: P.id,
            version: P.version,
            projectParent: P.parent
          },
          field: "projectParent",
          selectOptions: Pe,
          fieldLabel: "换上级",
          allowed: !k,
          save: (we, Ne, ke) => ra({
            ...P,
            version: Ne
          }, ke.projectParent),
          children: "换上级"
        })]
      })
    });
  }
  let Dt = (0, M.jsx)(cr, {
    scope: A === null ? "全部土建项目" : (O?.name || "土建项目") + " · 全部节点",
    asOf: t,
    groups: (A === null ? D : D.filter(P => P.id === O?.id)).map(P => ({
      label: P.name,
      rows: P.rows
    }))
  }, A === null ? "overview" : O?.id);
  return A === null ? (0, M.jsxs)(M.Fragment, {
    children: [(0, M.jsx)(IA, {
      projects: D,
      asOf: t,
      onOpen: Y,
      action: (0, M.jsxs)("button", {
        type: "button",
        className: "btn small",
        onClick: () => {
          o("all"), N("project");
        },
        children: [(0, M.jsx)(Pa, {
          size: 14
        }), "新增项目"]
      })
    }), Dt]
  }) : (0, M.jsxs)(M.Fragment, {
    children: [(0, M.jsx)(Ul, {
      children: (0, M.jsxs)("section", {
        className: "panel",
        children: [(0, M.jsxs)("div", {
          className: "panelhead",
          children: [(0, M.jsxs)("h2", {
            children: [O?.name || "项目清单", " · ", A === "late" ? "滞后节点" : A === "blocked" ? "瓶颈节点" : "详细计划"]
          }), (0, M.jsxs)("div", {
            className: "actions",
            children: [A !== "all" && O && (0, M.jsx)("button", {
              type: "button",
              className: "btn small",
              onClick: () => Y(O.id, "all"),
              children: "查看详细计划"
            }), (0, M.jsxs)("button", {
              type: "button",
              className: "btn projectOverviewBack",
              disabled: y,
              onClick: () => {
                N(null), o(null);
              },
              children: [(0, M.jsx)(sr, {
                size: 19,
                "aria-hidden": "true"
              }), "返回项目总览"]
            }), (0, M.jsxs)("button", {
              type: "button",
              className: "btn small",
              disabled: y,
              onClick: () => N("project"),
              children: [(0, M.jsx)(Pa, {
                size: 14
              }), "新增项目"]
            })]
          })]
        }), (0, M.jsx)("div", {
          className: "tabs",
          "aria-label": "土建部项目列表",
          children: e.map(P => (0, M.jsx)("button", {
            type: "button",
            "aria-pressed": O?.id === P.id,
            className: "tab " + (O?.id === P.id ? "active" : ""),
            disabled: y,
            onClick: () => Y(P.id, "all"),
            children: P.name
          }, P.id))
        }), O && (0, M.jsxs)("div", {
          className: "toolbar civilToolbar",
          children: [(0, M.jsx)("div", {
            className: "civilProjectName",
            children: (0, M.jsx)(ut, {
              record: {
                id: O.id,
                projectShortCell: O.name
              },
              field: "projectShortCell",
              fieldLabel: "项目名称",
              allowed: !0,
              save: (P, z, j) => l(P, j.projectShortCell),
              children: O.name
            })
          }), (0, M.jsxs)("div", {
            className: "actions",
            children: [(0, M.jsxs)("button", {
              type: "button",
              className: "btn small",
              disabled: y,
              onClick: () => N("row"),
              children: [(0, M.jsx)(Pa, {
                size: 14
              }), "新增行"]
            }), (0, M.jsxs)("button", {
              type: "button",
              className: "btn small",
              disabled: y,
              onClick: () => N("column"),
              children: [(0, M.jsx)(Pa, {
                size: 14
              }), "新增列"]
            })]
          })]
        }), m && (0, M.jsxs)("form", {
          className: "civilForm",
          onSubmit: se,
          children: [m === "project" ? (0, M.jsxs)("label", {
            children: ["项目名称", (0, M.jsx)("input", {
              name: "name",
              required: !0,
              maxLength: 80,
              autoFocus: !0,
              disabled: y
            })]
          }) : m === "column" ? (0, M.jsxs)("label", {
            children: ["列名", (0, M.jsx)("input", {
              name: "columnName",
              required: true,
              maxLength: 40,
              autoFocus: true,
              disabled: y
            })]
          }) : (0, M.jsxs)(M.Fragment, {
            children: [(0, M.jsxs)("label", {
              children: ["上级事项", (0, M.jsxs)("select", {
                name: "parent",
                disabled: y,
                children: [(0, M.jsx)("option", {
                  value: "",
                  children: "作为大类"
                }), R("", 0, !0).map(({
                  row: P,
                  depth: z
                }) => (0, M.jsxs)("option", {
                  value: P.id,
                  children: ["　".repeat(z), [P.number, P.title].filter(Boolean).join(" ")]
                }, P.id))]
              })]
            }), (0, M.jsxs)("label", {
              children: ["序号（留空则自动编号）", (0, M.jsx)("input", {
                name: "number",
                maxLength: 30,
                disabled: y
              })]
            }), (0, M.jsxs)("label", {
              children: ["事项名称", (0, M.jsx)("input", {
                name: "title",
                required: !0,
                maxLength: 300,
                autoFocus: !0,
                disabled: y
              })]
            })]
          }), (0, M.jsxs)("div", {
            className: "actions",
            children: [(0, M.jsx)("button", {
              className: "btn small primary",
              disabled: y,
              children: "保存"
            }), (0, M.jsx)("button", {
              type: "button",
              className: "btn small",
              disabled: y,
              onClick: () => N(null),
              children: "取消"
            })]
          }), v && (0, M.jsx)("span", {
            role: "alert",
            className: "notice warn",
            children: v
          })]
        }, m), b && (0, M.jsx)("p", {
          className: "notice warn",
          role: "alert",
          children: b
        }), !!O?.rows.length && (0, M.jsx)(kA, {
          filters: S,
          onChange: w,
          total: F.length,
          open: Z
        }), O?.rows.length ? (0, M.jsxs)(M.Fragment, {
          children: [(0, M.jsx)("div", {
            className: "tablewrap",
            tabIndex: 0,
            role: "region",
            "aria-label": O.name + "进度表",
            children: (0, M.jsxs)("table", {
              className: "dataTable civilTable",
              style: {
                minWidth: 1338 + customColumns.length * 150
              },
              children: [(0, M.jsxs)("colgroup", {
                children: [(0, M.jsx)("col", {
                  style: {
                    width: 50
                  }
                }), (0, M.jsx)("col", {
                  style: {
                    width: 224
                  }
                }), (0, M.jsx)("col", {
                  style: {
                    width: 94
                  }
                }), (0, M.jsx)("col", {
                  style: {
                    width: 74
                  }
                }), (0, M.jsx)("col", {
                  style: {
                    width: 94
                  }
                }), (0, M.jsx)("col", {
                  style: {
                    width: 94
                  }
                }), (0, M.jsx)("col", {
                  style: {
                    width: 85
                  }
                }), (0, M.jsx)("col", {
                  style: {
                    width: 480
                  }
                }), ...customColumns.map(column => (0, M.jsx)("col", {
                  style: {
                    width: 150
                  }
                }, column.id)), (0, M.jsx)("col", {
                  style: {
                    width: 143
                  }
                })]
              }), (0, M.jsx)("thead", {
                children: (0, M.jsxs)("tr", {
                  children: [(0, M.jsx)("th", {
                    scope: "col",
                    children: "序号"
                  }), (0, M.jsx)("th", {
                    scope: "col",
                    children: "项目分类 / 事项"
                  }), (0, M.jsx)("th", {
                    scope: "col",
                    children: "负责部门"
                  }), (0, M.jsx)("th", {
                    scope: "col",
                    children: "负责人"
                  }), (0, M.jsx)("th", {
                    scope: "col",
                    children: "原预计完成"
                  }), (0, M.jsx)("th", {
                    scope: "col",
                    children: "调整后预计完成"
                  }), (0, M.jsx)("th", {
                    scope: "col",
                    children: "状态"
                  }), (0, M.jsxs)("th", {
                    scope: "col",
                    children: ["进度反馈", O.sourceDate && (0, M.jsxs)("small", {
                      children: [" · 底单 ", O.sourceDate]
                    })]
                  }), ...customColumns.map(column => (0, M.jsx)("th", {
                    scope: "col",
                    children: column.name
                  }, column.id)), (0, M.jsx)("th", {
                    scope: "col",
                    children: "更新历史"
                  })]
                })
              }), (0, M.jsx)("tbody", {
                children: Le.map(({
                  row: P,
                  depth: z
                }) => {
                  let j = g.has(P.id),
                    K = !p.has(P.id),
                    xe = [j ? "civilGroup" : "", civilComplete(P) ? "completedRow" : ""].filter(Boolean).join(" ");
                  return (0, M.jsxs)("tr", {
                    className: xe || void 0,
                    "data-context-only": ce && !ne.has(P.id) ? !0 : void 0,
                    children: [(0, M.jsx)("td", {
                      children: _(P, "number", "序号")
                    }), (0, M.jsxs)("td", {
                      children: [(0, M.jsxs)("div", {
                        className: "civilTreeCell",
                        style: {
                          paddingInlineStart: z * 19
                        },
                        children: [j ? (0, M.jsx)("button", {
                          type: "button",
                          className: "civilToggle",
                          disabled: ce,
                          "aria-expanded": ce ? Le.some(({
                            row: Pe
                          }) => Pe.parent === P.id) : K,
                          "aria-label": (K ? "收起" : "展开") + P.title,
                          onClick: () => c(Pe => {
                            let we = new Set(Pe);
                            return we.has(P.id) ? we.delete(P.id) : we.add(P.id), we;
                          }),
                          children: K ? (0, M.jsx)(_s, {
                            size: 16
                          }) : (0, M.jsx)(Ta, {
                            size: 16
                          })
                        }) : (0, M.jsx)("span", {
                          className: "civilTreeSpace"
                        }), _(P, "title", "事项名称"), (0, M.jsx)(hr, {
                          label: P.title,
                          starred: P.starred,
                          onToggle: () => u({
                            projectId: O.id,
                            rowId: P.id,
                            starred: !P.starred,
                            version: P.version
                          })
                        })]
                      }), Nt(P)]
                    }), (0, M.jsx)("td", {
                      children: _(P, "department", "负责部门")
                    }), (0, M.jsx)("td", {
                      children: _(P, "owner", "负责人")
                    }), (0, M.jsx)("td", {
                      children: _(P, "planned", "原预计完成")
                    }), (0, M.jsx)("td", {
                      className: "civilRevised",
                      children: _(P, "revised", "调整后预计完成")
                    }), (0, M.jsxs)("td", {
                      children: [_(P, "status", "状态"), (0, M.jsx)("div", {
                        className: "followupProgress",
                        children: Re(P)
                      })]
                    }), (0, M.jsx)("td", {
                      className: "projectFeedbackWide",
                      children: _(P, "progress", "进度反馈")
                    }), ...customColumns.map(column => (0, M.jsx)("td", {
                      children: (0, M.jsx)(ut, {
                        record: {
                          id: P.id + ":" + column.id,
                          version: P.version,
                          projectCell: P.cells?.[column.id] || ""
                        },
                        field: "projectCell",
                        fieldLabel: column.name,
                        allowed: true,
                        save: (_cell, version, patch) => editCell({
                          projectId: O.id,
                          rowId: P.id,
                          columnId: column.id,
                          version,
                          value: patch.projectCell
                        }),
                        children: P.cells?.[column.id] || "—"
                      })
                    }, column.id)), (0, M.jsx)("td", {
                      children: (0, M.jsx)(Xn, {
                        history: P.progressHistory
                      })
                    })]
                  }, P.id);
                })
              })]
            })
          }), !Le.length && (0, M.jsx)("p", {
            className: "civilEmpty muted",
            children: "没有匹配的事项"
          }), (0, M.jsx)("div", {
            className: "tablefoot",
            children: ce ? "上级事项仅用于显示层级，不计入匹配数量" : "点击分类前的箭头展开或收起，点击单元格编辑"
          })]
        }) : (0, M.jsx)("div", {
          className: "civilEmpty muted",
          children: "暂无事项"
        })]
      })
    }, O?.id), Dt]
  });
}
