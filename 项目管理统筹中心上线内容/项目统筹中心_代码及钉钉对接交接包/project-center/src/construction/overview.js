// 工程项目总览与进度计算。
var be = $(he());
function IA({
  projects: e,
  asOf: t,
  onOpen: a,
  title: l = "项目进度总览",
  action: n,
  buildingSave
}) {
  let r = e.map(u => ({
    ...u,
    ...Cn(u.rows, t)
  })).sort((u, A) => (buildingSave ? Number(!!A.blocked.length) - Number(!!u.blocked.length) : 0) || A.blocked.length + A.late.length - u.blocked.length - u.late.length);
  return (0, be.jsxs)("section", {
    className: "panel portfolioOverview",
    children: [(0, be.jsxs)("div", {
      className: "panelhead",
      children: [(0, be.jsx)("h2", {
        children: l
      }), (0, be.jsxs)("div", {
        className: "actions",
        children: [(0, be.jsxs)("small", {
          children: ["截至 ", t]
        }), n]
      })]
    }), (0, be.jsxs)("div", {
      className: "portfolioTotals",
      "aria-label": "项目风险汇总",
      children: [(0, be.jsxs)("span", {
        children: ["项目 / 计划 ", (0, be.jsx)("strong", {
          children: r.length
        })]
      }), (0, be.jsxs)("span", {
        "data-risk": "late",
        children: ["有滞后 ", (0, be.jsx)("strong", {
          children: r.filter(u => u.late.length).length
        })]
      }), (0, be.jsxs)("span", {
        "data-risk": "blocked",
        children: ["有瓶颈 ", (0, be.jsx)("strong", {
          children: r.filter(u => u.blocked.length).length
        })]
      })]
    }), (0, be.jsx)("div", {
      className: "portfolioGrid",
      children: r.map(u => {
        let A = u.total ? Math.round(u.done / u.total * 100) : 0,
          o = [...new Map([...u.blocked, ...u.late].map(f => [f.id, f])).values()].slice(0, 3),
          d = new Set(u.blocked.map(f => f.id));
        return (0, be.jsxs)("article", {
          className: "portfolioCard",
          "data-risk": u.blocked.length ? "blocked" : u.late.length ? "late" : void 0,
          children: [(0, be.jsxs)("div", {
            className: "portfolioCardHead",
            children: [(0, be.jsx)("h3", {
              children: u.name
            }), (0, be.jsx)("strong", {
              title: "节点完成率",
              children: u.total ? A + "%" : "—"
            })]
          }), (0, be.jsx)("div", {
            className: "portfolioBar",
            role: "progressbar",
            "aria-label": u.name + "节点完成率",
            "aria-valuenow": A,
            children: (0, be.jsx)("span", {
              style: {
                width: A + "%"
              }
            })
          }), (0, be.jsxs)("p", {
            className: "muted",
            children: ["已完成 ", u.done, " / ", u.total, " 个节点", u.missingDates ? " · " + u.missingDates + " 个未完成节点待确认日期" : ""]
          }), buildingSave && (0, be.jsx)(BuildingFinish, {
            project: u,
            onSave: buildingSave
          }), buildingSave && (0, be.jsx)(BuildingCardNotes, {
            project: u,
            asOf: t
          }), (0, be.jsxs)("div", {
            className: "portfolioMetrics",
            children: [(0, be.jsxs)("button", {
              className: "btn small danger",
              type: "button",
              onClick: () => a(u.id, "late"),
              children: ["滞后 ", u.late.length]
            }), (0, be.jsxs)("button", {
              className: "btn small portfolioBlock",
              type: "button",
              onClick: () => a(u.id, "blocked"),
              children: ["瓶颈 ", u.blocked.length]
            }), (0, be.jsx)("button", {
              className: "btn small",
              type: "button",
              onClick: () => a(u.id, "all"),
              children: "查看详细计划"
            }), buildingSave && (0, be.jsx)("button", {
              className: "btn small primary",
              type: "button",
              onClick: () => a(u.id, "weekly"),
              children: "周会重点"
            })]
          }), !buildingSave && !!o.length && (0, be.jsx)("ul", {
            children: o.map(f => (0, be.jsxs)("li", {
              children: [(0, be.jsx)("strong", {
                children: f.name
              }), (0, be.jsx)("span", {
                children: [d.has(f.id) ? "瓶颈" : "滞后", f.owner, f.due && f.due + " 到期"].filter(Boolean).join(" · ")
              }), f.bottleneck && (0, be.jsx)("span", {
                children: f.bottleneck
              })]
            }, f.id))
          })]
        }, u.id);
      })
    }), (0, be.jsx)("div", {
      className: "tablefoot",
      children: "进度按已完成节点数计算。滞后和瓶颈可能涉及同一节点。"
    })]
  });
}
var QS = /^(?:状态|任务状态|当前任务状态|跟进状态|目前状态|完成情况)(?:[（(].*[）)])?$/,
  _S = /^(?:预计|计划)?(?:完成|结束)(?:日期|时间)$|^投用$|^日期$/,
  $S = /^(?:最新|调整后|更新后).*(?:完成|结束)(?:日期|时间)$/,
  eg = /^实际(?:完成|结束)(?:日期|时间)$/,
  tg = /^(?:完成比例|完成率|完成进度|进度)(?:[（(].*[）)])?$/,
  Sp = /^(?:完成|已完成|延期完成|按期完成|按时完成|已解决|已处理|已关闭|已验收|已投用|已上线)[。！!]?$/,
  ag = /^(?:受阻|已受阻|暂停|已暂停|滞后|已滞后|延期|已延期|停滞)(?:$|[:：\s])/,
  lg = /^(?:无|暂无|已解决|已解除|[—/\-]+)$/;
function V2(e) {
  let t = e.trim().replace(/[（(]\s*(\d{4}[./-]\d{1,2}[./-]\d{1,2})\s*[）)]$/, "$1"),
    a = t.match(/^\d{4}[./-]\d{1,2}[./-]\d{1,2}\s*[-~至～]\s*(\d{4}[./-]\d{1,2}[./-]\d{1,2})$/);
  if (a) return iA(a[1]);
  let n = t.split(/\n/).map(r => r.trim()).filter(Boolean).map(iA);
  return n.every(Boolean) && n.at(-1) || "";
}
function D2(e, t = {}, building = false) {
  let a = e.columns,
    l = ["三级子项目", "具体事项", "具体内容", "精益项目", "问题描述", "工作内容", "项目阶段", "关键任务", "实施内容", "事项", "项目"],
    n = l.flatMap(m => a.filter(x => x.label === m)),
    r = a.filter(m => QS.test(m.label)),
    u = a.filter(m => $S.test(m.label)),
    A = a.filter(m => _S.test(m.label)),
    o = a.filter(m => eg.test(m.label)),
    d = a.filter(m => tg.test(m.label)),
    f = a.filter(m => /^(?:责任人|负责人|跟进人|生产联系人|责任领导)$/.test(m.label)),
    p = a.filter(m => /^(?:瓶颈|卡点|阻碍)/.test(m.label)),
    c = a.find(m => /目前进度|最新进度|进度跟进|最新反馈|^目前状态|^进度$/.test(m.label)) || a.find(m => /^(?:进度更新\d|(?:\d{4}\.)?\d{1,2}\.\d{1,2}$)/.test(m.label));
  return e.records.flatMap(m => {
    let x = O => O.map(g => (m.values[g.index] || "").trim()).filter(Boolean),
      y = x(n).find(O => !l.includes(O) && O !== "—");
    if (m.values.filter(Boolean).length > 3 && /^[一二三四五六七八九十]+、/.test(m.values[0]) && m.values[0] === m.values[1] && m.values[1] === m.values[2]) return [];
    let L = t[e.name]?.[m.row];
    if (!y) return [];
    let v = x([...u, ...A]),
      h = [...x(r), ...v].find(O => Sp.test(O) || ag.test(O)),
      S = L?.feedback ?? (c && m.values[c.index]),
      w = L?.completion === 100 || x(d).some(O => /^100\s*%$/.test(O)),
      k = !!h && Sp.test(h) || !!S && Sp.test(S.trim()),
      E = L?.status || (w || k ? "已完成" : h) || "",
      b = (building ? L?.bottleneck : "") || x(p).find(O => !lg.test(O)) || Fc(S),
      I = v.length ? v : x(a.filter(O => O.label === "起止时间"));
    return [{
      id: m.row,
      name: y,
      status: E,
      owner: x(f)[0],
      due: V2(I[0] || ""),
      actual: dA(...x(o)),
      bottleneck: b,
      ...(building ? {
        starred: L?.starred,
        feedback: S
      } : {})
    }];
  });
}
function j2(e) {
  let t = new Set(e.rows.map(a => a.parent));
  return e.rows.filter(a => !t.has(a.id)).map(a => ({
    id: a.id,
    name: a.title,
    owner: a.owner,
    status: civilComplete(a) ? "已完成" : a.status,
    due: V2(a.revised.trim() || a.planned),
    bottleneck: Fc(a.progress)
  }));
}
var xa = $(kt());
