"""年度初始化及单年导入。旧行保持主键，恢复采用同一把财务锁。"""
import json
from data.rd import check,check_year,digest
from db import engine,rd


def active(cur):
    return rd.get(cur,"meta","meta")[0].get("rdFirstYear")


def snapshot(cur):
    cur.execute("SELECT dataset,row_key,payload,version,deleted_at FROM board_dataset_rows "
                "WHERE dataset IN ('meta','goals','projects','monthly','rd_finance','rd_budget','rd_staff','rd_actual') "
                "ORDER BY id FOR UPDATE")
    return [dict(row,payload=engine._decode(row["payload"]),deleted_at=str(row["deleted_at"] or ""))
            for row in cur.fetchall()]


def initialize(year, assignments, actor, token=None):
    """不传预检指纹只读。混年批次必须提供逐行确认的归属。"""
    check_year(year)
    with engine.get_conn() as conn, conn.cursor() as cur:
        engine._lock_finance(cur)
        if active(cur):
            return {"status":"already_initialized"}
        before=snapshot(cur)
        cur.execute("SELECT count(*) n FROM board_row_edits WHERE dataset IN ('goals','projects','monthly','meta')")
        check(not cur.fetchone()["n"],"请先处理遗留编辑覆盖层")
        check(not any(r["dataset"].startswith("rd_") for r in before),"发现已有年度记录，请先核对")
        meta=rd.get(cur,"meta","meta")[0]
        check(meta,"缺少财务元数据")
        seen=set()
        goals,finance,errors=[],[],[]
        for r in before:
            p,k=r["payload"],r["row_key"]
            if r["dataset"]=="goals":
                chosen=check_year(assignments.get(k,p.get("year") or year))
                planned=str(p.get("planFirst") or p.get("planLast") or "")[:4]
                if not p.get("year") and k not in assignments and planned!=str(year):
                    errors.append(k+" 请确认归属，计划年 "+planned)
                logical=(chosen,p.get("code"),p.get("goal"))
                if logical in seen or not all(logical):
                    errors.append(k+" 目标身份缺失或冲突")
                seen.add(logical)
                goals.append((k,chosen))
            if r["dataset"]=="projects" and not r["deleted_at"]:
                finance.append(dict(year=year,code=p["code"],amount=p.get("yrB"),belong=p.get("yrBelong"),
                                    manual=p.get("yrS"),source="原财务底单"))
        from data import spend
        state=engine._finance_data(cur)
        baseline=meta.get("financeBaseline")
        cutoff=(baseline or {}).get("asOf","")
        check(not set(assignments)-{k for k,_ in goals},"归属文件包含未知目标行键")
        projects=state["projects"]
        computed=spend.recompute(list(projects.values()), list(state["monthly"].values()), str(year),baseline)
        differences=[dict(code=k,stored={f:projects[k].get(f) for f in spend.SPEND_FIELDS},calculated=vals)
                     for k,vals in computed["updates"].items()]
        named=round(sum(float(v["amount"] or 0) for v in finance),6)
        if meta.get("namedBudget") is not None and named!=round(float(meta["namedBudget"]),6):
            differences.append(dict(field="namedBudget",stored=meta["namedBudget"],calculated=named))
        if cutoff and cutoff[:4]!=str(year):
            errors.append("财务基数与所选初始年度不一致")
        result=dict(token=digest([before,assignments,year]),goals=goals,finance=finance,
                    total=meta.get("yearBudget"),named=named,differences=differences,cutoff=cutoff,errors=errors)
        if token is None:
            return result
        check(not errors and result["token"]==token,"预检未通过或数据已变化",409)
        cur.execute("SELECT role FROM board_role_policies WHERE role='科室副主任' FOR UPDATE")
        new_role=not cur.fetchone()
        if new_role:
            cur.execute("INSERT INTO board_role_policies(role,permissions,allowed_pages) VALUES ('科室副主任','[]','[]')")
        for key,y in goals:
            cur.execute("UPDATE board_dataset_rows SET payload=JSON_SET(payload,'$.year',%s),version=version+1 "
                        "WHERE dataset='goals' AND row_key=%s",(y,key))
        rd.put(cur,"meta","meta",dict(meta,rdFirstYear=year),actor)
        finance.append(dict(year=year,code="",amount=meta.get("yearBudget"),source="原全所预算"))
        for value in finance:
            rd.put(cur,"rd_finance",str(year)+"|"+value["code"],value,actor,0)
        backup=dict(before=before,after=digest(snapshot(cur)),newRole=new_role)
        rd.put(cur,"rd_backup","initial",backup,actor)
        engine._finance_log(cur,"年度初始化",str(year),actor)
        conn.commit()
        return dict(status="initialized",fingerprint=backup["after"])


def rollback(token,actor):
    with engine.get_conn() as conn, conn.cursor() as cur:
        engine._lock_finance(cur)
        backup,_=rd.get(cur,"rd_backup","initial")
        check(backup and token==backup["after"]==digest(snapshot(cur)),"已发生变动，禁止自动回退",409)
        if backup["newRole"]:
            cur.execute("SELECT user_id FROM board_access_grants WHERE role='科室副主任' FOR UPDATE")
            check(not cur.fetchall(),"已授权副主任，禁止自动回退",409)
            cur.execute("DELETE FROM board_role_policies WHERE role='科室副主任' AND version=1")
            check(cur.rowcount==1,"角色政策已变动",409)
        for r in backup["before"]:
            if r["dataset"] in ("meta","goals"):
                cur.execute("UPDATE board_dataset_rows SET payload=%s,version=version+1 WHERE dataset=%s AND row_key=%s",
                            (json.dumps(r["payload"],ensure_ascii=False),r["dataset"],r["row_key"]))
        cur.execute("DELETE FROM board_dataset_rows WHERE dataset='rd_finance'")
        engine._finance_log(cur,"回退年度初始化",token,actor)
        conn.commit()
        return {"status":"restored"}


def token_for(year,rows):
    return digest([year,sorted((k,v) for k,row,v in rows if row.get("year")==year)])


def goal_keys(cur):
    cur.execute("SELECT row_key,payload FROM board_dataset_rows WHERE dataset='goals' FOR UPDATE")
    keys={}
    for existing in cur.fetchall():
        p=engine._decode(existing["payload"])
        key=(p.get("year"),p.get("code"),p.get("goal"))
        if p.get("sourceId"):
            key+= (p["sourceId"],)
        keys[key]=existing["row_key"]
    return keys


def goal_key(cur,row,keys=None):
    key=(row["year"],row["code"],row["goal"])
    if keys is None:
        keys=goal_keys(cur)
    if row.get("sourceId"):
        key+=(row["sourceId"],)
    else:
        check(not any(len(k)==4 and k[:3]==key for k in keys),"同名目标须保留来源编号")
    return keys.get(key,"y-"+digest(key))


def import_goals(year,rows,token,user):
    check_year(year)
    with engine.get_conn() as conn, conn.cursor() as cur:
        engine._lock_finance(cur)
        check(active(cur),"尚未初始化年度管理")
        cur.execute("SELECT row_key,payload,version FROM board_dataset_rows "
                    "WHERE dataset='goals' AND deleted_at IS NULL FOR UPDATE")
        existing=[(r["row_key"],engine._decode(r["payload"]),r["version"]) for r in cur.fetchall()]
        check(token and token==token_for(year,existing),"年度不符或底单已变化，请刷新",409)
        old={k:r for k,r,_ in existing if r.get("year")==year}
        cur.execute("SELECT row_key FROM board_dataset_rows WHERE dataset='projects' AND deleted_at IS NULL")
        codes={r["row_key"] for r in cur.fetchall()}
        chosen={}
        keys=goal_keys(cur)
        for row in rows:
            check(row.get("code") in codes and row.get("goal") and str(row.get("year",year))==str(year),
                  "项目、目标或所属年度无效")
            row=dict(row,year=year)
            if "sourceId" in row:
                check(isinstance(row["sourceId"],str) and (year,row["code"],row["goal"],row["sourceId"]) in keys,
                      "来源编号与原目标不匹配")
            key=goal_key(cur,row,keys)
            for field in ("ms","stage"):
                check(field not in row or key in old and old[key].get(field)==row[field],
                      "导入不能更改目标里程碑或项目阶段")
                if field in old.get(key,{}):
                    row[field]=old[key][field]
            check(key not in chosen,"同年目标重复")
            chosen[key]=row
        backup=rd.put(cur,"rd_goal_backup",str(year),dict(year=year,rows=list(old.values())),user)
        for k,p in old.items():
            if k not in chosen:
                cur.execute("UPDATE board_dataset_rows SET deleted_at=NOW(),version=version+1 "
                            "WHERE dataset='goals' AND row_key=%s",(k,))
                engine._finance_history(cur,"goals",k,p,None,user)
        for i,(k,p) in enumerate(chosen.items()):
            cur.execute("INSERT INTO board_dataset_rows(dataset,row_key,row_index,payload,updated_by) "
                        "VALUES ('goals',%s,%s,%s,%s) ON DUPLICATE KEY UPDATE deleted_at=NULL,version=version+1,"
                        "payload=VALUES(payload),row_index=VALUES(row_index),updated_by=VALUES(updated_by)",
                        (k,i,json.dumps(p,ensure_ascii=False),user))
            engine._finance_history(cur,"goals",k,old.get(k),p,user)
            cur.execute("DELETE FROM board_row_edits WHERE dataset='goals' AND row_key=%s",(k,))
        engine._finance_log(cur,"年度目标导入",f"{year}，{len(rows)} 行",user)
        cur.execute("SELECT row_key,payload,version FROM board_dataset_rows "
                    "WHERE dataset='goals' AND deleted_at IS NULL")
        after=[(r["row_key"],engine._decode(r["payload"]),r["version"]) for r in cur.fetchall()]
        conn.commit()
        return dict(written=len(rows),snapshotVersion=backup,token=token_for(year,after))


def project_rows(cur,rows,year,actor):
    """整表替换项目档案时，分离选定年财务和由月度投入计算的支出。"""
    from data import spend
    check_year(year)
    state=engine._finance_data(cur)
    stored=state["projects"]
    baseline=state["meta"]["meta"].get("financeBaseline")
    monthly=list(state["monthly"].values())
    protected=spend.sources(list(stored.values()),monthly,baseline)
    result=[]
    seen=set()
    for key,row in rows:
        check(key==row.get("code") and key not in seen,"项目代码缺失或重复")
        seen.add(key)
        row=dict(row)
        version=row.pop("financeVersion",None)
        row.pop("financeSource",None)
        old=stored.get(key,{})
        if "rdStartYear" in old:
            row["rdStartYear"]=old["rdStartYear"]
        if key in protected:
            for k in spend.SPEND_FIELDS:
                if k in old:
                    row[k]=old[k]
                else:
                    row.pop(k,None)
        fields={k:row.pop(k) for k in ("yrB","yrBelong","yrS") if k in row and not (k=="yrS" and key in protected)}
        if fields:
            rd.financial_patch(cur,year,key,fields,version if key in stored else 0,actor)
        for k in ("yrB","yrBelong","yrS"):
            if k in old:
                row[k]=old[k]
        result.append((key,row))
    result.extend((k,p) for k,p in stored.items() if p.get("rdStartYear",2000)>year and k not in seen)
    return result
