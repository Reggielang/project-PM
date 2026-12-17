// 左侧导航、公共组件和下载。
var ue = $(kt());
var s = $(he()),
  s3 = [["overview", "项目总览", lA], ["progress", "项目进度", Ar], ["meetings", "会议事项跟进", ql], ["daily", "日常事项跟进", Su], ["phase3", "工程建设项目", yu], ["engineering", "泽宇项目进度", yu], ["civil", "土建部项目", Vl], ["launch", "国内上市筹备", Ml], ["costOptimization", "上市后成本优化", Ml], ["risk", "风险预警", qt], ["indicators", "关键指标", Ml], ["data", "数据中心", Lu], ["logs", "系统日志", el]],
  Wi = ["#17854f", "#56c68b", "#1b6450", "#91d46a", "#2fa888"],
  Du = {
    plan: "#efa435",
    actual: "#22a76a",
    planText: "#875309",
    actualText: "#087545"
  };
function Sr({
  value: e
}) {
  let t = String(e || "待补充"),
    a = /延期|滞后|受阻/.test(t) ? "red" : /完成|关闭|按期/.test(t) ? "green" : /待|未/.test(t) ? "orange" : "gray";
  return (0, s.jsx)("span", {
    className: "badge " + a,
    children: t
  });
}
function Fl({
  names: e
}) {
  return (0, s.jsx)("div", {
    className: "owners",
    children: e?.length ? e.map(t => (0, s.jsx)("span", {
      className: "person",
      children: t
    }, t)) : (0, s.jsx)("span", {
      className: "muted",
      children: "待补充"
    })
  });
}
function na({
  title: e,
  side: t,
  children: a
}) {
  return (0, s.jsxs)("section", {
    className: "panel",
    children: [(0, s.jsxs)("div", {
      className: "panelhead",
      children: [(0, s.jsx)("h2", {
        children: e
      }), t]
    }), a]
  });
}
function ct({
  title: e,
  value: t,
  unit: a,
  foot: l,
  icon: n,
  tone: r = "forest",
  onClick: u
}) {
  return (0, s.jsxs)("button", {
    type: "button",
    className: "stat",
    "data-tone": r,
    onClick: u,
    children: [(0, s.jsxs)("div", {
      className: "stathead",
      children: [e, (0, s.jsx)("span", {
        className: "statIcon",
        children: (0, s.jsx)(n, {
          size: 17
        })
      })]
    }), (0, s.jsxs)("div", {
      className: "statvalue",
      children: [t, (0, s.jsx)("small", {
        children: a
      })]
    }), (0, s.jsx)("div", {
      className: "statfoot",
      children: l
    })]
  });
}
function gr({
  title: e,
  description: t
}) {
  return (0, s.jsxs)("div", {
    className: "empty",
    children: [(0, s.jsx)(wu, {
      size: 40,
      strokeWidth: 1.1
    }), (0, s.jsx)("h3", {
      children: e
    }), (0, s.jsx)("p", {
      children: t
    })]
  });
}
var ju = e => String(e ?? "");
function Pp(e, t) {
  if (!t.length) return;
  let a = Object.keys(t[0]),
    l = r => {
      let u = Array.isArray(r) ? r.join("、") : ju(r);
      return /^[=+@-]/.test(u) && (u = "	" + u), '"' + u.replaceAll('"', '""') + '"';
    },
    n = new Blob(["\uFEFF" + [a.map(l).join(","), ...t.map(r => a.map(u => l(r[u])).join(","))].join(`\r
`)], {
      type: "text/csv;charset=utf-8;"
    });
  Ji(e + ".csv", n);
}
function Ji(e, t) {
  let a = URL.createObjectURL(t),
    l = document.createElement("a");
  l.href = a, l.download = e, l.click(), setTimeout(() => URL.revokeObjectURL(a), 1e3);
}
var A3 = e => [e.meetingName, e.meetingDate].filter(Boolean).join(" · "),
  Lr = e => `${e.source?.file || ""} / ${e.source?.sheet || ""} / 第${e.source?.row || ""}行`;
