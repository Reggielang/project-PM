// 文本格式及更新历史。
var ft = $(kt());
var fA = {
  red: {
    label: "红色",
    fill: "#b32424"
  },
  orange: {
    label: "橙色",
    fill: "#914613"
  },
  green: {
    label: "绿色",
    fill: "#196644"
  },
  blue: {
    label: "蓝色",
    fill: "#225796"
  }
};
function Zc(e, t) {
  let a = Array.from({
    length: e
  }, () => ({}));
  for (let {
    start: l,
    end: n,
    bold: r,
    color: u
  } of t) if (!(!Number.isInteger(l) || !Number.isInteger(n) || l < 0 || n > e || l >= n)) for (let A = l; A < n; A++) r === !0 && (a[A].bold = !0), u && Object.hasOwn(fA, u) && (a[A].color = u);
  return a;
}
function Yc(e) {
  let t = [];
  for (let [a, l] of e.entries()) {
    if (!l.bold && !l.color) continue;
    let n = t.at(-1);
    n?.end === a && n.bold === l.bold && n.color === l.color ? n.end++ : t.push({
      start: a,
      end: a + 1,
      ...(l.bold ? {
        bold: !0
      } : {}),
      ...(l.color ? {
        color: l.color
      } : {})
    });
  }
  return t;
}
function zu(e, t) {
  return Yc(Zc(e.length, t));
}
function n2(e, t, a, l, n) {
  if (l <= a) return t;
  let r = Zc(e.length, t),
    u = n === "bold" && r.slice(a, l).every(A => A.bold);
  for (let A = a; A < l; A++) n === "bold" ? r[A].bold = u ? void 0 : !0 : r[A].color = n === "default" ? void 0 : n;
  return Yc(r);
}
function Li(e, t, a) {
  if (!a.length || e === t) return a;
  let l = 0,
    n = e.length,
    r = t.length;
  for (; l < n && l < r && e[l] === t[l];) l++;
  for (; n > l && r > l && e[n - 1] === t[r - 1];) n--, r--;
  let u = Zc(e.length, a),
    A = u[l] || u[l - 1] || {};
  return Yc([...u.slice(0, l), ...Array.from({
    length: r - l
  }, () => A), ...u.slice(n)]);
}
function Cu(e, t, a, l, n) {
  return a.text === l.text ? e : [{
    at: t,
    before: a,
    after: l,
    label: n
  }, ...(e || [])];
}
function wi(e, t, a, l, n) {
  let r = {
    ...e.textStyles
  };
  for (let d of ["content", "department", "update"]) l?.[d] ? r[d] = zu(t[d], l[d]) : t[d] !== e[d] && r[d]?.length && (r[d] = Li(e[d] || "", t[d] || "", r[d]));
  Object.keys(r).length && (t.textStyles = r);
  let u = (e.update || "") !== (t.update || ""),
    A = JSON.stringify(r.update || []) !== JSON.stringify(e.textStyles?.update || []);
  (u || A) && (t.feedbackAt = a, t.feedbackBy = n || "");
  let o = Cu(e.progressHistory, a, {
    text: e.update || "",
    styles: e.textStyles?.update || []
  }, {
    text: t.update || "",
    styles: r.update || []
  }, n && n + "录入");
  o && (t.progressHistory = o);
}
