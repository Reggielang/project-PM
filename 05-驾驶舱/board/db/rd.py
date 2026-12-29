"""年度记录仅通过专属接口读写，复用原底单行锁、财务锁、版本和历史。"""
from datetime import datetime
from decimal import Decimal
import json

from auth.permissions import grant_from_row
from data import staff_efficiency as staff
from data.rd import (SUBJECTS, ITEMS, DAYS, ROLES, apply_budget, check, check_year,
                     money, rights, digest)
from db import engine


def records(dataset, year):
    rows = engine.fetch_dataset_rows_with_versions([dataset]).get(dataset, [])
    return {v["code"]:dict(v,version=version) for _,v,version in rows if v.get("year")==year}


def get(cur, dataset, key):
    cur.execute("SELECT payload,version FROM board_dataset_rows WHERE dataset=%s AND row_key=%s "
                "AND deleted_at IS NULL FOR UPDATE", (dataset,key))
    row = cur.fetchone()
    return (engine._decode(row["payload"]),row["version"]) if row else ({},0)


def put(cur,dataset,key,value,user,expected=None):
    before, version = get(cur,dataset,key)
    check(expected is None or version == expected, "记录已更新，请刷新后重试",409)
    data = json.dumps(value,ensure_ascii=False,allow_nan=False)
    if version:
        cur.execute("UPDATE board_dataset_rows SET payload=%s,updated_by=%s,version=version+1 "
                    "WHERE dataset=%s AND row_key=%s",(data,user,dataset,key))
    else:
        cur.execute("INSERT INTO board_dataset_rows(dataset,row_key,payload,row_index,updated_by) "
                    "VALUES (%s,%s,%s,0,%s)",(dataset,key,data,user))
    engine._finance_history(cur,dataset,key,before or None,value,user)
    return version+1


def verified(cur,user):
    cur.execute("SELECT g.user_id,g.board_person_name,g.role,p.permissions,p.allowed_pages,p.issue_categories "
                "FROM board_access_grants g JOIN board_role_policies p ON g.role=p.role "
                "WHERE g.user_id=%s FOR UPDATE",(user,))
    row=cur.fetchone()
    check(row,"授权已撤销",403)
    return grant_from_row(row)


def financial_patch(cur,year,code,fields,version,user):
    check_year(year)
    key=f"{year}|{code}"
    old,actual=get(cur,"rd_finance",key)
    check(type(version) is int and actual==version,"年度财务已变化",409)
    value = dict(old,code=code,year=year)
    for field,target in (("yrB","amount"),("yrBelong","belong"),("yrS","manual")):
        if field in fields:
            value[target]=fields[field]
    if "yrB" in fields and old.get("amount")!=fields["yrB"]:
        value["source"]="财务维护"
        value.pop("approved",None)
    if value != old:
        put(cur,"rd_finance",key,value,user,version)


def save_staff(cur,dept,grant,body,user,year):
    office=body.get("office")
    check(office in staff.DEPARTMENTS and
          (grant.scope=="all" or staff.DEPARTMENT_NAMES.get(dept)==office),"无该科室填报权限",403)
    key=f"{year}|{office}"
    check(type(body.get("version")) is int and body["version"]>=0,"请提供记录版本")
    current,_=get(cur,"rd_staff",key)
    changes=body.get("values")
    check(isinstance(changes,dict))
    allowed={"director","deputy","headcount","actualHeadcount","items"}
    check(set(changes)<=allowed)
    for field in ("headcount","actualHeadcount"):
        if changes.get(field) is not None:
            money(changes[field],0)
    for field in ("director","deputy"):
        check(isinstance(changes.get(field,""),str) and len(changes.get(field,""))<=100)
    cur.execute("SELECT dataset,row_key,payload FROM board_dataset_rows WHERE deleted_at IS NULL "
                "AND dataset IN ('projects','staff_efficiency_projects','goals') FOR UPDATE")
    master,base,goals = {},{},set()
    for rec in cur.fetchall():
        row=engine._decode(rec["payload"])
        if rec["dataset"]=="projects":
            master[row["code"]]=row
        elif rec["dataset"]==staff.PROJECTS and row["dept"]==office:
            base[rec["row_key"]]=row
        elif rec["dataset"]=="goals" and row.get("year")==year and row.get("inKpi")=="是" and row.get("status")!="已取消":
            goals.add(row.get("code"))
    annual,_=get(cur,"rd_staff_base",key)
    if annual:
        base={r["key"]:r for r in annual["base"]}
    seen=set()
    for row in base.values():
        seen.update(row.get("codes",[]))
        seen.add(row.get("sourceCode"))
        seen.update(staff.resolve_codes(row.get("sourceCode"),set(master)))
    items=changes.get("items",{})
    check(isinstance(items,dict))
    for ref,item in items.items():
        check(isinstance(item,dict) and set(item)<=
              {"code","stageCategory","workloadFactor","managerN","otherN","manager","position","removed","projectName"})
        check(type(item.get("removed",False)) is bool)
        if ref not in base:
            code=item.get("code")
            check(isinstance(code,str) and code.strip() and code==code.strip() and len(code)<=180 and ref=="extra:"+code)
            check(isinstance(item.get("projectName",""),str) and len(item.get("projectName",""))<=300)
            if code in master:
                check(staff.DEPARTMENT_NAMES.get(master[code].get("dept"))==office and
                      master[code].get("rdStartYear",2000)<=year,"补录项目超出本科室范围",403)
            else:
                check(item.get("projectName","").strip(),"主数据外的项目须填名称")
            check(code not in seen and (code not in goals or ref in current.get("items",{})), "项目已在底稿或年度 KPI 中")
            seen.add(code)
        else:
            check("code" not in item and "projectName" not in item,"不能更换底稿项目")
        check(item.get("stageCategory") in (None,*staff.STAGES) and item.get("position") in (None,"",*ROLES))
        check(isinstance(item.get("manager",""),str) and len(item.get("manager",""))<=100)
        for field in ("managerN","otherN","workloadFactor"):
            if item.get(field) is not None:
                money(item[field],4 if field=="workloadFactor" else 2)
    return put(cur,"rd_staff",key,dict(changes,year=year,code=office),user,body["version"])


def actual_details(cur,year,body,user):
    rows=body.get("rows")
    check(isinstance(rows,list) and rows, "没有科目明细")
    cur.execute("SELECT dataset,payload FROM board_dataset_rows WHERE dataset IN ('monthly','projects') "
                "AND deleted_at IS NULL FOR UPDATE")
    monthly,known={},set()
    for r in cur.fetchall():
        v=engine._decode(r["payload"])
        if r["dataset"]=="projects":
            known.add(v["code"])
        elif str(v.get("ym","")).startswith(str(year)):
            monthly[(v.get("code"),v["ym"])]=v.get("amt")
    grouped={}
    for row in rows:
        check(isinstance(row,dict))
        k=(row.get("code"),row.get("ym"))
        item=row.get("subject")
        check(k in monthly and k[0] in known and monthly[k] is not None, "找不到该项目当月的已确认投入")
        check(item in ITEMS and ITEMS[item]["kind"]=="in" and item not in grouped.setdefault(k,{}),"科目重复或无效")
        grouped[k][item]=int(money(row.get("yuan"),2,-10**13)*100)
    versions={}
    for (code,ym),amounts in grouped.items():
        check(Decimal(sum(amounts.values())) == Decimal(str(monthly[(code,ym)]))*1000000,
              f"{code} {ym} 科目金额与月度投入不平")
        key=ym+"|"+code
        versions[key]=get(cur,"rd_actual",key)[1]
    token=digest([rows,versions,year])
    if body.get("action")=="preview":
        return dict(token=token,count=len(grouped))
    check(body.get("action")=="import" and body.get("token")==token,"预检已失效",409)
    for (code,ym),amounts in grouped.items():
        key=ym+"|"+code
        old,_=get(cur,"rd_actual",key)
        check(old.get("amounts")!=amounts,"重复导入",409)
        put(cur,"rd_actual",key,dict(code=code,year=year,ym=ym,amounts=amounts,token=token),user,versions[key])
    return dict(count=len(grouped))


def change(user,department,kind,body):
    year=check_year(body.get("year"))
    code=body.get("code","")
    check(isinstance(code,str) and len(code)<=180)
    key=f"{year}|{code}"
    with engine.get_conn() as conn, conn.cursor() as cur:
        engine._lock_finance(cur)
        check(get(cur,"meta","meta")[0].get("rdFirstYear"),"尚未初始化年度管理",409)
        grant=verified(cur,user)
        page={"budget":"budget","finance":"cost","staff":"staff","actual":"cost"}.get(kind)
        check(page,"无该操作",404)
        project=get(cur,"projects",code)[0] if code else None
        check(not code or project,"项目不存在或已被删除",409)
        access=rights(grant,department,page,project)
        if kind not in ("actual","staff"):
            check(type(body.get("version")) is int and body["version"]>=0,"请提供记录版本")
        if kind=="budget":
            check(code,"请选择项目")
            old,version=get(cur,"rd_budget",key)
            check(version==body["version"],"申请已发生变化",409)
            finance,fv=get(cur,"rd_finance",key)
            value=apply_budget(old,dict(finance,version=fv),body,access,user,grant.display_name)
            if body["action"]=="approve":
                finance.update(year=year,code=code,amount=value["amount"],source="项目预算审定",
                               approved=dict(lines=value["lines"],support=value["support"],revision=version+1))
                put(cur,"rd_finance",key,finance,user,fv)
                value["financeVersion"]=fv+1
            version=put(cur,"rd_budget",key,dict(value,year=year,code=code),user,version)
            result=dict(status=value["status"],version=version)
        elif kind=="staff":
            check(access["staff"],"不能填报年度人效",403)
            changes=body.get("changes",[body])
            check(isinstance(changes,list) and 0<len(changes)<=len(staff.DEPARTMENTS))
            versions={}
            for part in changes:
                check(isinstance(part,dict) and isinstance(part.get("office"),str) and
                      part["office"] not in versions,"科室无效或重复")
                versions[part["office"]]=save_staff(cur,department,grant,part,user,year)
            result=dict(versions=versions) if "changes" in body else dict(version=versions[body["office"]])
        elif kind=="actual":
            check(access["finance"] and "data" in grant.effective_pages,"无费用导入权限",403)
            result=actual_details(cur,year,body,user)
            if body.get("action")=="preview":
                return result
        else:
            check(access["finance"],"无权修改正式财务",403)
            financial_patch(cur,year,code,dict(yrB=float(money(body.get("amount"),6))),body["version"],user)
            result=dict(status="saved")
        action=body["action"] if kind=="budget" else "save"
        engine._finance_log(cur,"年度"+page, f"{year} {code} {action}",user)
        conn.commit()
        return result
