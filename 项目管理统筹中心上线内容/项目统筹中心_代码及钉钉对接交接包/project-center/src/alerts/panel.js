// 临期明细、反馈入口及预警清单导出。
function ep({
  sources: e,
  asOf: t,
  saveFeedback: a,
  onExport: l
}) {
  let [n, r] = (0, Eu.useState)(null),
    u = (0, Eu.useRef)(null);
  (0, Eu.useEffect)(() => {
    let p = u.current;
    n && p && p.getBoundingClientRect().bottom > window.innerHeight && p.scrollIntoView({
      block: "nearest"
    });
  }, [n]);
  let A = e.find(p => p.name === n?.source),
    o = n && A?.[n.metric],
    d = p => e.reduce((c, m) => c + m[p].length, 0),
    f = weeklyReminderRows(e, t);
  return (0, te.jsxs)("section", {
    className: "meetingAlerts",
    children: [(0, te.jsxs)("div", {
      className: "panelhead",
      children: [(0, te.jsxs)("div", {
        children: [(0, te.jsx)("h2", {
          children: "临期预警"
        }), (0, te.jsxs)("small", {
          children: ["截至 ", t, " · 临期为未来 15 天内到期，含当天"]
        })]
      }), (0, te.jsx)("button", {
        type: "button",
        className: "btn small",
        disabled: !f.length,
        onClick: () => l(f),
        children: "导出预警提醒清单"
      })]
    }), (0, te.jsxs)("details", {
      className: "weeklyRiskRules",
      children: [(0, te.jsx)("summary", {
        children: "风险分级与钉钉提醒规则"
      }), (0, te.jsx)("p", {
        children: "按自然日计算：剩余 8–15 天为低风险，4–7 天为中风险，0–3 天或超期 1–7 天为高风险，超期 8 天及以上为严重风险。"
      }), (0, te.jsx)("p", {
        children: "重要级别 1 上调一级，未超期最高为高风险。已完成或已关闭不提醒。未填有效日期不参与分级。"
      }), (0, te.jsx)("p", {
        children: "钉钉对接后拟于每周一 09:00（北京时间）按责任人汇总推送。严重风险同步项目管理部，未分配责任人的事项由项目管理部补齐。当前为本地规则与清单导出。"
      })]
    }), (0, te.jsx)("div", {
      className: "alertTotals",
      children: i2.map(({
        key: p,
        label: c
      }) => (0, te.jsxs)("span", {
        "data-metric": p,
        children: [c, "合计 ", (0, te.jsx)("strong", {
          children: d(p)
        }), " 条"]
      }, p))
    }), (0, te.jsx)("div", {
      className: "alertSources",
      children: e.map((p, c) => (0, te.jsxs)("article", {
        className: "alertSourceCard",
        "data-tone": c % 5,
        children: [(0, te.jsx)("h3", {
          children: p.name
        }), (0, te.jsx)("div", {
          className: "alertMetrics",
          children: i2.map(({
            key: m,
            label: x,
            Icon: y
          }) => {
            let L = p[m].length,
              v = n?.source === p.name && n.metric === m;
            return (0, te.jsxs)("button", {
              type: "button",
              "data-metric": m,
              "data-empty": L === 0 || void 0,
              "aria-expanded": v,
              "aria-label": p.name + " " + x + " " + L + " 条",
              onClick: () => r(v ? null : {
                source: p.name,
                metric: m
              }),
              children: [(0, te.jsxs)("span", {
                children: [(0, te.jsx)(y, {
                  size: 15,
                  "aria-hidden": "true"
                }), x, (0, te.jsx)($a, {
                  className: "alertMetricArrow",
                  size: 14,
                  "aria-hidden": "true"
                })]
              }), (0, te.jsxs)("strong", {
                children: [L, (0, te.jsx)("small", {
                  children: "条"
                })]
              })]
            }, m);
          })
        })]
      }, p.name))
    }), !e.length && (0, te.jsx)("p", {
      className: "alertEmpty muted",
      children: "暂无事项来源。"
    }), n && o && (0, te.jsxs)("section", {
      className: "alertDetails",
      "aria-label": "预警事项明细",
      children: [(0, te.jsxs)("div", {
        className: "panelhead",
        children: [(0, te.jsxs)("h2", {
          ref: u,
          children: [n.source, " · ", n.metric === "late" ? "已超期" : "临期", "（", o.length, " 条）"]
        }), (0, te.jsx)("button", {
          className: "btn small",
          onClick: () => r(null),
          children: "收起明细"
        })]
      }), o.length > 0 ? (0, te.jsx)("div", {
        className: "tablewrap",
        tabIndex: 0,
        role: "region",
        "aria-label": "预警事项列表",
        children: (0, te.jsx)(Ul, {
          children: (0, te.jsxs)("table", {
            className: "dataTable alertTable",
            children: [(0, te.jsx)("thead", {
              children: (0, te.jsxs)("tr", {
                children: [(0, te.jsx)("th", {
                  children: "事项"
                }), (0, te.jsx)("th", {
                  children: "责任人"
                }), (0, te.jsx)("th", {
                  children: "预计完成"
                }), (0, te.jsx)("th", {
                  children: "到期情况"
                }), (0, te.jsx)("th", {
                  children: "风险等级"
                }), (0, te.jsx)("th", {
                  children: "反馈最新进度"
                })]
              })
            }), (0, te.jsx)("tbody", {
              children: o.map(({
                task: p,
                due: c,
                remaining: m
              }) => (0, te.jsxs)("tr", {
                children: [(0, te.jsxs)("td", {
                  className: "alertTask",
                  children: [(0, te.jsx)("strong", {
                    children: p.content
                  }), (0, te.jsx)("small", {
                    children: p.meetingName || p.informationSource || p.kind
                  })]
                }), (0, te.jsx)("td", {
                  children: p.owners?.join("、") || "待分配"
                }), (0, te.jsx)("td", {
                  children: c
                }), (0, te.jsx)("td", {
                  children: (0, te.jsx)("span", {
                    className: "badge " + (m < 0 ? "red" : "orange"),
                    children: m < 0 ? "已超期 " + -m + " 天" : m === 0 ? "今天到期" : "剩余 " + m + " 天"
                  })
                }), (0, te.jsx)("td", {
                  children: (0, te.jsx)("span", {
                    className: "weeklyRiskBadge",
                    "data-level": weeklyTaskRisk(m, p.priority)?.level,
                    children: weeklyTaskRisk(m, p.priority)?.label || "—"
                  })
                }), (0, te.jsx)("td", {
                  className: "alertFeedbackCell",
                  children: (0, te.jsx)(vA, {
                    task: p,
                    save: a,
                    inAlert: !0
                  })
                })]
              }, p.id))
            })]
          })
        })
      }) : (0, te.jsxs)("p", {
        className: "alertEmpty muted",
        children: ["该来源暂无", n.metric === "late" ? "超期" : "临期", "事项。"]
      })]
    }), (0, te.jsx)("div", {
      className: "tablefoot",
      children: "优先按最新预计完成日期统计，未填写时采用原计划日期。"
    })]
  });
}
