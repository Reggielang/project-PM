"""年度专属数据按页读取。未审金额不进驾驶舱通用快照。"""
from fastapi import APIRouter, Request, Response
from api.deps import require_grant, board_identity
from data import staff_efficiency as staff
from data.payload import build_board_payload
from data.projects import people_of
from data.rd import (SUBJECTS, DAYS, check, check_year, rights)
from db import engine, rd

router=APIRouter(prefix="/api/rd")


@router.get("/{page}")
def read_annual(request: Request, response: Response, page: str, year: int):
    response.headers["Cache-Control"]="no-store"
    check_year(year)
    principal,grant=require_grant(request)
    check(page in {"budget","capacity","staff","cost"},"未知页面",404)
    identity=board_identity(principal,grant)
    department=identity.department
    access=rights(grant,department,page)
    allowed={"projects","goals"}
    if page in ("staff","capacity"):
        allowed.update(staff.DATASETS | {"people"})
    if page=="cost":
        allowed.add("monthly")
    payload=build_board_payload(identity.scope,department,identity.person,frozenset(allowed),year=year)
    check(payload.get("annual"),"尚未初始化年度管理",409)
    data=payload["data"]
    projects=data["projects"]
    own_annual = grant.role == "项目负责人" and page in ("budget", "capacity")
    if own_annual:
        # 总览还含仅参与的项目。新增两页仅可读取本人负责的项目。
        projects = [p for p in projects if grant.display_name in people_of(p.get("owner"))]
    known={p["code"] for p in projects}
    goals = [g for g in data["goals"] if g.get("code") in known] if own_annual else data["goals"]
    info=dict(year=year,projects=projects,goals=goals,access=access)
    if page=="budget":
        if grant.scope=="all" and access["allocate"]:
            info["ledger"]=rd.records("rd_ledger",year).get("workbook",{}).get("ledger")
        apps=rd.records("rd_budget",year)
        info.update(subjects=SUBJECTS,departments=DAYS,
                    applications={code:apps[code] for code in known & apps.keys()},
                    permissions={p["code"]:rights(grant,department,page,p) for p in projects})
    if page=="cost":
        posted=rd.records("rd_finance",year)
        details=engine.fetch_dataset_rows_with_versions(["rd_actual"]).get("rd_actual",[])
        info.update(subjects=SUBJECTS,monthly=[r for r in data["monthly"]
                    if r.get("code") in known and str(r.get("ym","")).startswith(str(year))],
                    actual=[r for _,r,_ in details if r["year"]==year and r["code"] in known],
                    approved={k:v["approved"] for k,v in posted.items() if k in known and "approved" in v})
    if page in ("staff","capacity"):
        if page=="staff":
            posted=rd.records("rd_finance",year)
            for p in projects:
                p["support"]=posted.get(p["code"],{}).get("approved",{}).get("support")
        offices=[r for r in data[staff.DEPTS] if r["dept"] in staff.DEPARTMENTS]
        visible={r["dept"] for r in offices}
        pairs=list(zip(payload["rowKeys"][staff.PROJECTS],data[staff.PROJECTS]))
        annual=rd.records("rd_staff_base",year)
        if annual:
            allowed=set(annual) if grant.scope in ("all","own") else visible
            pairs=[(r["key"],r) for room,record in annual.items() if room in allowed
                   for r in record["base"] if grant.scope=="all" or
                   ((r["codes"] or grant.scope=="dept") and set(r["codes"])<=known)]
            if grant.scope=="own":
                allowed={r["dept"] for _,r in pairs}
            offices=[annual[k]["office"] for k in staff.DEPARTMENTS if k in allowed and k in annual]
            visible={r["dept"] for r in offices}
        if own_annual:
            pairs = [(key, row) for key, row in pairs
                     if (codes := row.get("codes", staff.resolve_codes(row.get("sourceCode"), known)))
                     and set(codes) <= known]
            rooms = {r["dept"] for _, r in pairs} | {
                staff.DEPARTMENT_NAMES.get(p.get("dept")) for p in projects}
            offices = [{"dept": o["dept"]} for o in offices if o["dept"] in rooms]
            visible = {o["dept"] for o in offices}
        stored=rd.records("rd_staff",year)
        edits={}
        members=[]
        for office in visible:
            value=stored.get(office,{})
            keys={k for k,r in pairs if r["dept"]==office} | {"extra:"+p["code"] for p in projects
                if staff.DEPARTMENT_NAMES.get(p.get("dept"))==office}
            items={k:v for k,v in value.get("items",{}).items() if k in keys or
                   (grant.scope!="own" and k.startswith("extra:") and v.get("projectName"))}
            value={k:v for k,v in value.items() if k not in ("year","code")}
            edits[office]=dict(value,items=items) if grant.scope!="own" else dict(items=items)
            for k,update in items.items():
                if k.startswith("extra:"):
                    code=update["code"]
                    members.append(dict(key=k,dept=office,sourceCode=code,codes=[code],extra=True,sourceStage="手工新增"))
        for k,r in pairs:
            members.append(dict(r,key=k,codes=r.get("codes",sorted(staff.resolve_codes(r.get("sourceCode"),known)))))
        people = data["people"]
        if own_annual:
            managers = {name for p in projects for name in people_of(p.get("owner"))}
            people = [p for p in people if p.get("name") in managers]
        info.update(offices=offices,base=members,edits=edits,people=people)
    return info


@router.post("/{kind}")
def change_annual(request: Request, kind: str, body: dict):
    principal,grant=require_grant(request)
    identity=board_identity(principal,grant)
    return rd.change(principal.user_id,identity.department,kind,body)
