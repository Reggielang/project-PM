"""Render normalized F7 tasks as one self-contained, interactive HTML Gantt page.

The output is a single HTML string with inline CSS and vanilla JS and no
external requests, so it renders identically whether opened from a local file,
served over HTTP, or delivered as a file. It reads the same task contract as the
PNG renderer (``task_group``, ``task_name``, ``planned_start``, ``planned_end``,
``owner``) plus the optional ``completion``/``note``/``delay_reason`` fields for
the hover detail, and performs no data storage or YiDa access.
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime

_PALETTE = ("#2563EB", "#059669", "#7C3AED", "#D97706", "#DC2626", "#0F766E")


def _parse_date(value: object, field_name: str) -> date:
    """Parse the normalized ISO date contract used by F7 Gantt task rows."""
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{field_name} must be YYYY-MM-DD: {value!r}") from exc


def _escape(text: object) -> str:
    """Escape the few characters that would break the HTML title or JSON island."""
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _build_payload(
    project_name: str, tasks: Sequence[Mapping[str, object]], source_label: str
) -> dict[str, object]:
    """Group tasks and compute the plan range for the client-side timeline."""
    if not tasks:
        raise ValueError("cannot render a Gantt chart without tasks")
    grouped: dict[str, list[dict[str, object]]] = {}
    order: list[str] = []
    plan_start: date | None = None
    plan_end: date | None = None
    for task in tasks:
        start = _parse_date(task.get("planned_start"), "planned_start")
        end = _parse_date(task.get("planned_end"), "planned_end")
        if end < start:
            raise ValueError(f"planned_end must not precede planned_start: {task!r}")
        plan_start = start if plan_start is None or start < plan_start else plan_start
        plan_end = end if plan_end is None or end > plan_end else plan_end
        group = str(task.get("task_group") or "未分组")
        if group not in grouped:
            grouped[group] = []
            order.append(group)
        grouped[group].append({
            "name": str(task.get("task_name") or "未命名任务"),
            "start": start.isoformat(),
            "end": end.isoformat(),
            "owner": str(task.get("owner") or ""),
            "completion": str(task.get("completion") or ""),
            "note": str(task.get("note") or task.get("delay_reason") or ""),
        })
    return {
        "projectName": str(project_name or ""),
        "planStart": plan_start.isoformat(),
        "planEnd": plan_end.isoformat(),
        "source": str(source_label or ""),
        "taskCount": sum(len(rows) for rows in grouped.values()),
        "groups": [
            {"name": name, "color": _PALETTE[index % len(_PALETTE)], "tasks": grouped[name]}
            for index, name in enumerate(order)
        ],
    }


def render_gantt_html(
    project_name: str,
    tasks: Sequence[Mapping[str, object]],
    source_label: str = "F7-项目任务进度表",
) -> str:
    """Return a complete interactive HTML Gantt document as a UTF-8 string."""
    payload = _build_payload(project_name, tasks, source_label)
    # Escape every ``<`` as a JSON < so the island can never contain
    # ``</script>`` or an HTML comment opener that trips legacy parsers.
    island = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return (
        _TEMPLATE
        .replace("__TITLE__", _escape(f"{project_name} 甘特图"))
        .replace("__PAYLOAD__", island)
    )


def render_gantt_html_bytes(
    project_name: str,
    tasks: Sequence[Mapping[str, object]],
    source_label: str = "F7-项目任务进度表",
) -> bytes:
    """Return the interactive HTML page encoded as UTF-8 bytes for storage/delivery."""
    return render_gantt_html(project_name, tasks, source_label).encode("utf-8")


_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{
  --bg:#f3f6fa; --card:#ffffff; --ink:#0f172a; --muted:#64748b; --line:#e2e8f0;
  --grid:#eef3f9; --accent:#2563eb; --left:320px; --axis:52px; --row:34px;
}
*{box-sizing:border-box}
html,body{margin:0}
body{background:var(--bg);color:var(--ink);
  font:14px/1.5 "Segoe UI","Microsoft YaHei","PingFang SC",system-ui,sans-serif;}
.wrap{max-width:1600px;margin:0 auto;padding:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;
  box-shadow:0 1px 3px rgba(15,23,42,.06);overflow:hidden}
header{padding:18px 22px 12px}
.title{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.title h1{font-size:20px;margin:0}
.badge{background:#eff6ff;color:#1d4ed8;border-radius:9px;padding:3px 10px;font-size:13px;font-weight:600}
.meta{color:var(--muted);font-size:13px;margin-top:6px}
.toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;
  padding:10px 22px;border-top:1px solid var(--line);border-bottom:1px solid var(--line);background:#f8fafc}
.toolbar .grp{display:inline-flex;border:1px solid var(--line);border-radius:9px;overflow:hidden;background:#fff}
.toolbar button{border:0;background:#fff;color:#334155;padding:6px 14px;font-size:13px;cursor:pointer}
.toolbar button+button{border-left:1px solid var(--line)}
.toolbar button.on{background:var(--accent);color:#fff}
.toolbar .sp{flex:1}
.toolbar .link{border:1px solid var(--line);border-radius:9px;background:#fff;padding:6px 12px}
.gantt{position:relative;overflow:auto;max-height:78vh}
.inner{display:flex;min-width:100%;width:max-content}
.lp{position:sticky;left:0;z-index:3;flex:0 0 var(--left);width:var(--left);
  background:var(--card);border-right:1px solid var(--line)}
.rp{position:relative}
.axis-l{position:sticky;top:0;z-index:6;height:var(--axis);background:#f8fafc;
  border-bottom:1px solid var(--line);display:flex;align-items:flex-end;
  padding:0 12px 8px;font-weight:600;color:#334155}
.axis-r{position:sticky;top:0;z-index:5;height:var(--axis);background:#eef3f9;
  border-bottom:1px solid var(--line)}
.yrow{position:absolute;top:0;height:24px;display:flex;align-items:center;justify-content:center;
  color:#fff;font-size:12px;font-weight:600;border-left:1px solid rgba(255,255,255,.6)}
.prow{position:absolute;top:24px;height:28px;display:flex;align-items:center;padding-left:6px;
  color:#475569;font-size:12px;border-left:1px solid #dce5ef}
.prow.m{justify-content:center;padding-left:0;font-size:11px;color:#94a3b8}
.lrow{display:flex;align-items:center;gap:8px;height:var(--row);padding:0 10px;
  border-bottom:1px solid var(--grid);white-space:nowrap;overflow:hidden}
.lrow.g{background:#f8fafc;font-weight:600;cursor:pointer}
.lrow .tw{overflow:hidden;text-overflow:ellipsis}
.lrow .owner{margin-left:auto;color:var(--muted);font-size:12px;
  background:#f1f5f9;border-radius:8px;padding:1px 8px}
.chip{width:6px;height:16px;border-radius:3px;flex:0 0 auto}
.tri{width:14px;color:#94a3b8;transition:transform .15s;flex:0 0 auto}
.g.collapsed .tri{transform:rotate(-90deg)}
.rrow{position:relative;height:var(--row);border-bottom:1px solid var(--grid)}
.rrow.g{background:#f8fafc}
.bar{position:absolute;top:7px;height:20px;border-radius:7px;cursor:default;
  box-shadow:0 1px 2px rgba(15,23,42,.18)}
.bar.gbar{top:12px;height:10px;opacity:.5}
.bar .fill{position:absolute;left:0;top:0;bottom:0;border-radius:7px;background:rgba(255,255,255,.35)}
.bar .lab{position:absolute;left:9px;top:2px;color:#fff;font-size:12px;white-space:nowrap;pointer-events:none}
.grid-v{position:absolute;top:var(--axis);bottom:0;width:1px;background:var(--grid)}
.grid-band{position:absolute;top:var(--axis);bottom:0;background:#fafcff}
.today{position:absolute;top:var(--axis);bottom:0;width:2px;background:#ef4444;z-index:2}
.today::after{content:"今天";position:absolute;top:2px;left:3px;color:#ef4444;font-size:11px;white-space:nowrap}
footer{color:var(--muted);font-size:12px;padding:10px 22px;border-top:1px solid var(--line);display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}
#tip{position:fixed;z-index:20;pointer-events:none;display:none;max-width:280px;
  background:#0f172a;color:#f8fafc;border-radius:8px;padding:8px 10px;font-size:12px;line-height:1.6;
  box-shadow:0 6px 20px rgba(15,23,42,.35)}
#tip b{color:#fff}
#tip .k{color:#94a3b8}
</style>
</head>
<body>
<div class="wrap"><div class="card">
  <header>
    <div class="title"><h1>项目甘特图</h1><span class="badge" id="proj"></span></div>
    <div class="meta" id="meta"></div>
  </header>
  <div class="toolbar">
    <span class="grp" id="zoom">
      <button data-z="month" class="on">月</button>
      <button data-z="quarter">季</button>
      <button data-z="year">年</button>
    </span>
    <button class="link" id="toggleAll">全部折叠</button>
    <span class="sp"></span>
    <span class="meta" id="hint">拖动横向滚动查看时间轴 · 悬停任务条查看详情</span>
  </div>
  <div class="gantt" id="gantt"><div class="inner">
    <div class="lp" id="lp"></div>
    <div class="rp" id="rp"></div>
  </div></div>
  <footer><span id="src"></span><span>生成方式：项目 PM 数据处理服务</span></footer>
</div></div>
<div id="tip"></div>
<script>
"use strict";
var DATA = __PAYLOAD__;
// Pixels per day per zoom: month/quarter cells land near ~100px, keeping the
// whole plan on a short horizontal scroll instead of a very wide strip.
var PXD = {month:3.4, quarter:1.15, year:0.78};
var zoom = "month";
var collapsed = {};

var MS = 86400000;
// hasOwnProperty guard: a group literally named "constructor" must not read
// Object.prototype values as its collapse state.
function isCollapsed(n){return Object.prototype.hasOwnProperty.call(collapsed,n)&&!!collapsed[n];}
function d(iso){var p=iso.split("-");return Date.UTC(+p[0],+p[1]-1,+p[2]);}
function days(a,b){return Math.round((b-a)/MS);}
function addMonth(t,n){var x=new Date(t);return Date.UTC(x.getUTCFullYear(),x.getUTCMonth()+n,1);}
function fmt(iso){var p=iso.split("-");return p[0]+"."+p[1]+"."+p[2];}
function fmtRange(a,b){var fa=fmt(a),fb=fmt(b);
  return fa.slice(0,4)===fb.slice(0,4)? fa+" — "+fb.slice(5) : fa+" — "+fb;}

var planStart=d(DATA.planStart), planEnd=d(DATA.planEnd);
// Pad the visible window to whole months around the plan range.
var t0=Date.UTC(new Date(planStart).getUTCFullYear(),new Date(planStart).getUTCMonth(),1);
var tEndM=addMonth(planEnd,1), tEnd=tEndM-MS;
var totalDays=days(t0,tEnd)+1;

function pxday(){return PXD[zoom];}
function width(){return Math.max(totalDays*pxday(), 320);}
function xOf(t){return days(t0,t)*(width()/totalDays);}

function yearSegs(){
  var segs=[], s=t0, endEx=tEnd+MS;
  while(s<endEx){var ny=Date.UTC(new Date(s).getUTCFullYear()+1,0,1);var e=Math.min(ny,endEx);
    segs.push({label:new Date(s).getUTCFullYear(),a:s,b:e});s=e;}
  return segs;
}
function periodSegs(){
  var segs=[], endEx=tEnd+MS;
  if(zoom==="month"){
    var s=t0;while(s<endEx){var e=addMonth(s,1);segs.push({label:(new Date(s).getUTCMonth()+1)+"月",a:s,b:Math.min(e,endEx)});s=e;}
  }else if(zoom==="quarter"){
    var y=new Date(t0).getUTCFullYear(),m=new Date(t0).getUTCMonth();var qm=m-(m%3);var s=Date.UTC(y,qm,1);
    while(s<endEx){var e=addMonth(s,3);segs.push({label:"Q"+(Math.floor(new Date(s).getUTCMonth()/3)+1),a:Math.max(s,t0),b:Math.min(e,endEx)});s=e;}
  }else{
    // Year zoom keeps the year bands on top and marks every month below, so a
    // collapsed group bar still shows when its milestone completes.
    var s=t0;while(s<endEx){var nm=addMonth(s,1);
      segs.push({label:String(new Date(s).getUTCMonth()+1),a:Math.max(s,t0),b:Math.min(nm,endEx)});s=nm;}
  }
  return segs;
}

var YC=["#1e3a8a","#0f766e","#6d28d9","#b45309"];

function build(){
  var lp=document.getElementById("lp"), rp=document.getElementById("rp");
  var w=width();
  lp.innerHTML=""; rp.innerHTML=""; rp.style.width=w+"px";

  // axis (left spacer + right year/period bands)
  var al=document.createElement("div");al.className="axis-l";al.textContent="任务分组 / 任务";lp.appendChild(al);
  var ar=document.createElement("div");ar.className="axis-r";ar.style.width=w+"px";
  var ys=yearSegs();
  ys.forEach(function(seg,i){var el=document.createElement("div");el.className="yrow";
    el.style.left=xOf(seg.a)+"px";el.style.width=(xOf(seg.b)-xOf(seg.a))+"px";
    el.style.background=YC[i%YC.length];el.textContent=seg.label;ar.appendChild(el);});
  var ps=periodSegs();
  ps.forEach(function(seg,i){var el=document.createElement("div");el.className="prow"+(zoom==="year"?" m":"");
    el.style.left=xOf(seg.a)+"px";el.style.width=(xOf(seg.b)-xOf(seg.a))+"px";
    el.textContent=seg.label;ar.appendChild(el);});
  rp.appendChild(ar);

  // grid bands + vertical lines spanning the whole body height
  ps.forEach(function(seg,i){
    if(zoom!=="year" && i%2===1){var b=document.createElement("div");b.className="grid-band";
      b.style.left=xOf(seg.a)+"px";b.style.width=(xOf(seg.b)-xOf(seg.a))+"px";rp.appendChild(b);}
    var v=document.createElement("div");v.className="grid-v";v.style.left=xOf(seg.a)+"px";rp.appendChild(v);
  });
  var today=Date.UTC(new Date().getUTCFullYear(),new Date().getUTCMonth(),new Date().getUTCDate());
  if(today>=t0&&today<=tEnd){var tl=document.createElement("div");tl.className="today";tl.style.left=xOf(today)+"px";rp.appendChild(tl);}

  DATA.groups.forEach(function(g,gi){
    var isC=isCollapsed(g.name);
    // group header rows (left + right)
    var lg=document.createElement("div");lg.className="lrow g"+(isC?" collapsed":"");lg.dataset.g=gi;
    lg.title=g.name;
    lg.innerHTML='<span class="tri">▾</span><span class="chip" style="background:'+g.color+'"></span><span class="tw">'+esc(g.name)+'</span><span class="owner">'+g.tasks.length+' 项</span>';
    lg.onclick=function(){collapsed[g.name]=!collapsed[g.name];build();};
    lp.appendChild(lg);
    var rg=document.createElement("div");rg.className="rrow g";
    var gs=Math.min.apply(null,g.tasks.map(function(t){return d(t.start);}));
    var ge=Math.max.apply(null,g.tasks.map(function(t){return d(t.end);}));
    var gb=document.createElement("div");gb.className="bar gbar";gb.style.background=g.color;
    gb.style.left=xOf(gs)+"px";gb.style.width=Math.max(6,xOf(ge+MS)-xOf(gs))+"px";
    rg.appendChild(gb);rp.appendChild(rg);

    if(isC)return;
    g.tasks.forEach(function(t){
      var lr=document.createElement("div");lr.className="lrow";lr.title=t.name;
      lr.innerHTML='<span class="chip" style="background:'+g.color+';opacity:.55"></span><span class="tw">'+esc(t.name)+'</span>'+(t.owner?'<span class="owner">'+esc(t.owner)+'</span>':'');
      lp.appendChild(lr);
      var rr=document.createElement("div");rr.className="rrow";
      var bs=d(t.start), be=d(t.end);
      var bar=document.createElement("div");bar.className="bar";bar.style.background=g.color;
      bar.style.left=xOf(bs)+"px";bar.style.width=Math.max(6,xOf(be+MS)-xOf(bs))+"px";
      var pct=parseInt((t.completion||"").replace(/[^0-9]/g,""),10);
      if(pct>0){var f=document.createElement("div");f.className="fill";f.style.width=Math.min(100,pct)+"%";bar.appendChild(f);}
      if((xOf(be+MS)-xOf(bs))>=115){var lab=document.createElement("div");lab.className="lab";lab.textContent=fmtRange(t.start,t.end);bar.appendChild(lab);}
      bar.onmousemove=function(e){showTip(e,g.name,t);};
      bar.onmouseleave=hideTip;
      rr.appendChild(bar);rp.appendChild(rr);
    });
  });
}

function esc(s){return String(s==null?"":s).replace(/[&<>]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;"}[c];});}
var tip=document.getElementById("tip");
function showTip(e,group,t){
  var rows=['<b>'+esc(t.name)+'</b>',
    '<span class="k">分组</span> '+esc(group),
    '<span class="k">计划</span> '+fmt(t.start)+' — '+fmt(t.end)];
  if(t.owner)rows.push('<span class="k">负责人</span> '+esc(t.owner));
  if(t.completion)rows.push('<span class="k">完成</span> '+esc(t.completion));
  if(t.note)rows.push('<span class="k">备注</span> '+esc(t.note));
  tip.innerHTML=rows.join("<br>");tip.style.display="block";
  var x=e.clientX+14,y=e.clientY+14;
  if(x+290>innerWidth)x=e.clientX-tip.offsetWidth-14;
  if(y+tip.offsetHeight+10>innerHeight)y=e.clientY-tip.offsetHeight-14;
  tip.style.left=x+"px";tip.style.top=y+"px";
}
function hideTip(){tip.style.display="none";}

document.getElementById("proj").textContent=DATA.projectName;
document.getElementById("meta").textContent="计划周期："+fmt(DATA.planStart)+" — "+fmt(DATA.planEnd)+"　·　共 "+DATA.taskCount+" 项任务　·　"+DATA.groups.length+" 个分组";
document.getElementById("src").textContent="数据来源："+DATA.source;
document.getElementById("zoom").addEventListener("click",function(e){
  var b=e.target.closest("button");if(!b)return;zoom=b.dataset.z;
  [].forEach.call(this.children,function(c){c.classList.toggle("on",c===b);});build();});
document.getElementById("toggleAll").addEventListener("click",function(){
  var anyOpen=DATA.groups.some(function(g){return !isCollapsed(g.name);});
  DATA.groups.forEach(function(g){collapsed[g.name]=anyOpen;});
  this.textContent=anyOpen?"全部展开":"全部折叠";build();});
build();
</script>
</body>
</html>
"""
