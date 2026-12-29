"""研发年度口径。费用输入以分计，正式财务仍用万元。"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

from fastapi import HTTPException
from data import spend, staff_efficiency as staff
from data.projects import people_of
from data.visibility import project_predicate

SUBJECTS = json.loads(Path(__file__).with_name("rd_subjects.json").read_text("utf-8"))
ITEMS = {row["k"]: row for row in SUBJECTS}
DAYS = ["化学研究" + d for d in staff.DEPARTMENTS] + [
    "药理室", "一所院办", "临床部", "国内注册部", "国际注册部", "知识产权部", "立项管理部", "质量管理中心-合规", "综合部"]
MANAGERS = {"Admin", "PMO"}
DIRECTORS = {"科室主任", "科室副主任"}
ROLES = ("高级项目经理", "项目经理", "助理项目经理")


def now():
    return datetime.now(timezone(timedelta(hours=8)))


def check(ok, message="请检查填写内容", status=422):
    if not ok:
        raise HTTPException(status_code=status, detail=message)


def check_year(year):
    check(type(year) is int and 2000 <= year <= 2100, "年度无效")
    return year


def money(value, digits=2, minimum=0):
    try:
        n = Decimal(str(value))
        check(n.is_finite() and minimum <= n <= 10**13 and n == round(n, digits), "金额或数量超出范围或精度")
        return n
    except (InvalidOperation, ValueError):
        raise HTTPException(422, "金额或数量无效")


def digest(data):
    content = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(content.encode()).hexdigest()


def rights(grant, dept, page, project=None):
    check(page in grant.effective_pages and grant.role not in {"工程部", "IT部"}
          and (grant.scope != "dept" or dept), "没有该项权限或未确认科室", 403)
    if project is not None:
        check(project_predicate(grant.scope, dept, grant.display_name)(project), "项目不在授权范围", 403)
    manage = grant.can_edit and grant.role in MANAGERS
    director = grant.can_edit and grant.role in DIRECTORS and grant.scope == "dept"
    owner = (grant.can_edit and grant.role == "项目负责人" and project is not None
             and grant.display_name in people_of(project.get("owner")))
    return dict(fill=manage or owner, allocate=manage, review=manage or director,
                staff=manage or director, finance=manage and grant.scope == "all")


def budget_total(lines, days, strict):
    check(isinstance(lines, dict) and isinstance(days, dict))
    check(set(lines) <= ITEMS.keys() and set(days) <= set(DAYS), "科目或人天部门无效")
    for n in days.values():
        money(n)
    total = 0
    for key, item in lines.items():
        subject = ITEMS[key]
        check(isinstance(item, dict) and set(item) == {"q", "s"})
        q, stages = item["q"], item["s"]
        check(isinstance(q, list) and isinstance(stages, list) and len(q)==4 and len(stages)==7)
        check(all(type(v) is int and 0 <= v <= 10**13 for v in q + stages), "按分填写非负金额")
        if subject["kind"] == "sum":
            children = [v for k,v in lines.items() if ITEMS[k].get("pa")==key]
            if any(sum(v["q"] + v["s"]) for v in children):
                continue
            check(not strict or not sum(q + stages), subject["t"] + "待拆分")
        diff = sum(q) - sum(stages)
        check(not strict or not diff, f'{subject["t"]} 季度与阶段相差 {diff/100:.2f} 元')
        total += sum(q)
    check(total <= 10**13, "年度金额超过上限")
    return total / 1_000_000


def apply_budget(old, finance, body, access, user, name):
    action = body.get("action")
    state = old.get("status", "未填报")
    check(action in ("save","submit","return","approve","adjust"), "操作无效")
    decision = action in ("return", "approve")
    check(access["review" if decision else "fill"], "该操作未获授权", 403)
    check((decision and state=="已提交") or (action=="adjust" and state=="已审定")
          or (action in ("save","submit") and state not in ("已提交","已审定")), "申请状态已改变", 409)
    revision = finance.get("version", 0)
    reason = str(body.get("reason") or "").strip()
    check(action!="return" or 0 < len(reason) <= 1000, "请填写退回原因")
    if action!="return":
        check(body.get("financeVersion")==revision and (action!="approve" or old.get("financeVersion")==revision),
              "正式预算已变化，请刷新并重新提交", 409)
    support = old.get("support")
    lines, days = old.get("lines", {}), old.get("days", {})
    if not decision and action!="adjust":
        support = body.get("support",support)
        check(support is None or type(support) is int and support>=0, "药理支持费用按分填写")
        new_lines = body.get("lines")
        check(isinstance(new_lines, dict))
        for k in set(lines) | set(new_lines):
            check(k in ITEMS)
            if ITEMS[k]["grp"]=="alloc" and not access["allocate"] or ITEMS[k]["kind"]=="sum":
                check(lines.get(k)==new_lines.get(k), "不允许修改分摊或导入小计", 403)
        lines, days = new_lines, body.get("days")
    else:
        check(not {"lines","days","support"}.intersection(body), "不能同时改动提交内容")
    amount = budget_total(lines, days, action in ("submit","approve"))
    direct=sum(sum(v["q"]) for k,v in lines.items() if ITEMS[k]["grp"]=="direct" and ITEMS[k]["kind"]=="in")
    check(support is None or support<=direct,"药理支持费用不能超过已包含它的直接费用")
    status = dict(save="填报中",submit="已提交",approve="已审定",adjust="填报中",**{"return":"已退回"})[action]
    event = dict(status=status,actor=user,name=name,at=now().isoformat(timespec="seconds"),reason=reason,
                 revision=body["version"]+1,amount=amount)
    if action in ("submit","approve"):
        event.update(lines=lines, days=days, support=support)
    return dict(lines=lines,days=days,support=support,status=status,amount=amount,financeVersion=revision,
                history=old.get("history",[]) + [event])


def projection(data, records, year, scope, month=None):
    projects = data["projects"]
    meta = data["meta"]
    baseline = meta.pop("financeBaseline", None)
    all_goals = data["goals"]
    if month:
        all_goals = [dict(g,fin=None,ontime=None,status="进行中") if str(g.get("fin") or "")[:7]>month
                     else g for g in all_goals]
    rows = [i for i,g in enumerate(all_goals) if g.get("year")==year]
    previous = [g for g in all_goals if g.get("year",year)<year and
                g.get("status") not in ("已完成","滞后完成","已取消") and not g.get("fin")]
    data["goals"] = [all_goals[i] for i in rows]
    monthly = data.get("monthly",[])
    cutoff = (baseline or {}).get("asOf","")
    months = sorted({str(r.get("ym")) for r in monthly if r.get("ym")} | ({cutoff} if cutoff else set()))
    limit = month or f"{year}-12"
    actual = [r for r in monthly if str(r.get("ym"))<=limit]
    period = [m for m in months if m.startswith(str(year)) and m <= limit]
    active = baseline if cutoff <= limit else None
    # 先去掉旧投影，使 recompute 在数值相同的年份也返回可归集项目。
    raw = [dict(p,yrS=None,totS=None) for p in projects]
    annual = spend.recompute(raw, actual, str(year), active)
    cumulative = spend.recompute(raw, monthly, str(year), baseline)
    known = {str(p["code"]) for p in projects}
    incoming = {spend.owner_of(str(r.get("code")),known) for r in actual if str(r.get("ym","")).startswith(str(year))}
    if cutoff in period:
        incoming.update(spend.owner_of(x,known) for x in baseline.get("amounts",{}))
    for project in projects:
        code = str(project["code"])
        source = records.get((year,code),{})
        project.update(yrB=source.get("amount"),yrBelong=source.get("belong"),yrS=source.get("manual"),
                       financeVersion=source.get("version",0),financeSource=source.get("source",""))
        if code in cumulative["updates"]:
            project["totS"] = cumulative["updates"][code]["totS"]
            project["yrS"] = annual["updates"][code]["yrS"] if code in incoming else None
    meta.update(annual["meta"])
    if not period and not any(p.get("yrS") is not None for p in projects):
        meta.update(spendAll=None,spendProj=None,nonProj=None)
    pool = records.get((year,""),{})
    meta.update(yearBudget=pool.get("amount"),otherBudget=None,asOf=period[-1] if period else "")
    years = set(range(now().year-1,now().year+2)) | {year} | {g.get("year",year) for g in all_goals}
    years.update(y for y,k in records if k in known or (not k and scope=="all"))
    years.update(int(m[:4]) for m in months)
    summary = dict(year=year,years=sorted(years),previous=previous,annualAsOf=meta["asOf"],
                   cumulativeAsOf=months[-1] if months else "",poolVersion=pool.get("version",0) if scope=="all" else 0,
                   neighbours=[])
    if month:
        summary["reportGoals"] = all_goals
    for y in (year-1,year+1):
        fy = spend.recompute(raw,monthly,str(y),baseline)
        booked={spend.owner_of(str(r.get("code")),known) for r in monthly if str(r.get("ym","")).startswith(str(y))}
        if cutoff.startswith(str(y)):
            booked.update(spend.owner_of(x,known) for x in baseline.get("amounts",{}))
        summary["neighbours"].append(dict(year=y, goals=[g for g in all_goals if g.get("year")==y],
            asOf=max([m for m in months if m.startswith(str(y))],default=""),
            finance={k:dict(yrB=records.get((y,k),{}).get("amount"),yrS=fy["updates"].get(k,{}).get("yrS") if k in booked else records.get((y,k),{}).get("manual"))
                     for k in known if (y,k) in records or any(g.get("code")==k and g.get("year")==y for g in all_goals)}))
    return rows, summary
