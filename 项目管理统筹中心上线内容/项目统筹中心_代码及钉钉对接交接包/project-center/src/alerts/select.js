// 识别日期，按会议或日常来源筛选临期、超期事项。
var cS = 864e5;
function Wc() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit"
  }).format(new Date());
}
function iA(e) {
  let a = String(e ?? "").normalize("NFKC").trim().match(/^(\d{4})[-/.年]\s*(\d{1,2})[-/.月]\s*(\d{1,2})日?$/);
  if (!a) return "";
  let [, l, n, r] = a,
    u = l + "-" + n.padStart(2, "0") + "-" + r.padStart(2, "0"),
    A = Date.parse(u + "T00:00:00Z");
  return Number.isFinite(A) && new Date(A).toISOString().slice(0, 10) === u ? u : "";
}
function dA(...e) {
  return e.map(iA).find(Boolean) || "";
}
var Jc = ["邮件", "群消息", "单独沟通", "其他来源", "未注明来源"];
function ku(e) {
  let t = String(e.informationSource ?? "").trim();
  return t ? /邮件|e-?mail/i.test(t) ? "邮件" : /群/.test(t) ? "群消息" : /沟通|面谈|电话|私聊/.test(t) ? "单独沟通" : "其他来源" : "未注明来源";
}
function Kx(e, t, a) {
  let l = iA(t),
    n = new Map(a === "meetings" ? zn.map(r => [r, {
      name: r,
      late: [],
      near: []
    }]) : Jc.filter(r => e.some(u => u.kind === "日常事项" && ku(u) === r)).map(r => [r, {
      name: r,
      late: [],
      near: []
    }]));
  if (!l) return [...n.values()];
  for (let r of e) {
    if (r.kind === "日常事项" != (a === "daily") || r.state === "已关闭" || ea(r.state)) continue;
    let u = dA(r.forecast, r.due, r.dueRaw);
    if (!u) continue;
    let A = (Date.parse(u) - Date.parse(l)) / cS;
    if (A > 15) continue;
    let o = a === "daily" ? ku(r) : zn.includes(r.kind) ? r.kind : "其他会议",
      d = n.get(o) || {
        name: o,
        late: [],
        near: []
      };
    d[A < 0 ? "late" : "near"].push({
      task: r,
      due: u,
      remaining: A
    }), n.set(o, d);
  }
  for (let r of n.values()) r.late.sort((u, A) => u.remaining - A.remaining), r.near.sort((u, A) => u.remaining - A.remaining);
  return [...n.values()];
}
