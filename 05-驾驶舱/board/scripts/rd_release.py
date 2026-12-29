"""导入已确认的 2027 批次。默认预检，写入和回退都要匹配指纹。"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from data.rd import ITEMS, budget_total, check, digest
from data.staff_efficiency import DEPARTMENTS, STAGES
from db import engine, rd, years

BATCH="2027-v13"


def inventory(cur):
    cur.execute("SELECT dataset,row_key,version,payload,deleted_at FROM board_dataset_rows "
                "WHERE dataset NOT IN ('rd_release_backup','rd_backup') ORDER BY id FOR UPDATE")
    return {(r["dataset"],r["row_key"]):(r["version"],engine._decode(r["payload"]),str(r["deleted_at"] or ""))
            for r in cur.fetchall()}


def signature(existing):
    return digest(list(existing.items()))


def prepare(data,existing):
    check(data["year"]==2027 and len(data["projects"])==25 and len(data["goals"])==127
          and len(data["apps"])==87 and len(data["issues"])==40 and len(data["base"])==73,
          "不是已核对的 2027 导入包")
    codes={v["code"] for (ds,k),(_,v,deleted) in existing.items() if ds=="projects" and not deleted}
    check(len(codes)==79,"当前项目数与核验底稿不一致，须重新核对")
    check(not any(v.get("year")==2027 for (ds,k),(_,v,_) in existing.items()
                  if ds in ("goals","rd_budget","rd_finance","rd_staff","rd_staff_base","rd_actual","rd_ledger")),
          "已有 2027 记录，禁止覆盖",409)
    rows={}
    def add(ds,k,v):
        check((ds,k) not in rows and (ds,k) not in existing,"行键已存在，请先核对 "+ds+" "+k,409)
        rows[ds,k]=v
    for p in data["projects"]:
        c=p["code"]
        check(c and c not in codes and not p["owner"] and set(p)<={"code","name","dept","owner","team","big","sub","stage"},
              "项目重复或包含未授权字段")
        codes.add(c)
        add("projects",c,dict(p,rdStartYear=2027))
    counts=Counter((g["code"],g["goal"]) for g in data["goals"])
    check(Counter(counts.values())=={1:119,2:4},"同名目标组不符")
    for i,g in enumerate(data["goals"],1):
        identity=(2027,g["code"],g["goal"])
        check(g["code"] in codes and g["goal"],"目标项目不存在")
        if counts[identity[1:]]>1:
            check(g.get("sourceId")==f"2027-G-{i:04d}","同名目标缺少原始来源编号")
            identity+=(g["sourceId"],)
        else:
            check("sourceId" not in g,"不应变更原目标行键")
        add("goals","y-"+digest(identity),dict(g,year=2027))
    total=0
    for c,a in data["apps"].items():
        amount=budget_total(a["lines"],a["days"],True)
        direct=sum(sum(line["q"]) for k,line in a["lines"].items() if ITEMS[k]["grp"]=="direct" and ITEMS[k]["kind"]=="in")
        check(c in codes and a["status"]=="填报中" and amount==a["amount"] and
              not a["history"] and (a["support"] is None or type(a["support"]) is int and 0<=a["support"]<=direct),"预算金额、状态或来源异常 "+c)
        total+=round(amount*1_000_000)
        add("rd_budget","2027|"+c,dict(year=2027,code=c,status="填报中",lines=a["lines"],
            days=a["days"],amount=amount,support=a["support"],history=[],financeVersion=0))
    check(total==25151016326,"预算总额与核验底稿不一致")
    check(len(data["offices"])==4 and {o["dept"] for o in data["offices"]}==set(DEPARTMENTS),"科室不符")
    check(len({r["key"] for r in data["base"]})==73 and all(
        r["dept"] in DEPARTMENTS and r["stageCategory"] in STAGES and set(r["codes"])<=codes
        for r in data["base"]),"人效底稿重复或项目异常")
    for o in data["offices"]:
        room=o["dept"]
        add("rd_staff_base","2027|"+room,dict(year=2027,code=room,office=o,
            base=[r for r in data["base"] if r["dept"]==room]))
    add("rd_ledger","2027|workbook",dict(year=2027,code="workbook",ledger=data["ledger"]))
    def norm(s):
        return "".join(s.split())
    seen={norm(v.get("desc") or "") for (ds,k),(_,v,_) in existing.items() if ds=="issues"}
    for k,r in data["issues"].items():
        check(k.startswith("meeting-20261224-") and norm(r["desc"]),"会议问题缺少编号或事项")
        if norm(r["desc"]) in seen:
            continue
        seen.add(norm(r["desc"]))
        add("issues",k,r)
    return rows,total


def run(data,actor,confirm=None,rollback=False):
    check(actor.strip(),"请填写操作人")
    with engine.get_conn() as conn, conn.cursor() as cur:
        engine._lock_finance(cur)
        check(years.active(cur)==2026,"请先核对 2026 年初始化结果")
        cur.execute("SELECT COUNT(*) n FROM board_row_edits")
        check(not cur.fetchone()["n"],"请先处理遗留编辑覆盖层")
        old=inventory(cur)
        before=signature(old)
        saved,_=rd.get(cur,"rd_release_backup",BATCH)
        if rollback:
            check(saved and saved["after"]==before,"尚未导入或已经发生新的业务修改，禁止回退",409)
            if confirm is None:
                return dict(status="rollback_preview",token=before,count=len(saved["keys"]))
            check(confirm==before,"回退指纹已失效",409)
            for ds,key in reversed(saved["keys"]):
                engine._finance_history(cur,ds,key,old[ds,key][1],None,actor)
                cur.execute("DELETE FROM board_dataset_rows WHERE dataset=%s AND row_key=%s",(ds,key))
                check(cur.rowcount==1,"批次记录不符",409)
            check(signature(inventory(cur))==saved["before"],"回退前后核对失败",409)
            cur.execute("DELETE FROM board_dataset_rows WHERE dataset='rd_release_backup' AND row_key=%s",(BATCH,))
            engine._finance_log(cur,"回退年度批次",BATCH,actor)
            conn.commit()
            return dict(status="restored",removed=len(saved["keys"]))
        if saved:
            check(saved["package"]==digest(data),"同名批次已导入，禁止重复导入其他内容",409)
            return dict(status="already_imported",unchanged=before==saved["after"])
        rows,total=prepare(data,old)
        token=digest([before,data,actor])
        result=dict(counts=dict(Counter(ds for ds,_ in rows)),draftYuan=f"{total/100:.2f}",
                    skippedIssues=40-sum(ds=="issues" for ds,_ in rows))
        if confirm is None:
            return dict(result,status="preview",token=token)
        check(confirm==token,"预检已失效，请重新核对",409)
        for (ds,key),v in rows.items():
            rd.put(cur,ds,key,v,actor,0)
        after=signature(inventory(cur))
        rd.put(cur,"rd_release_backup",BATCH,dict(keys=list(rows),package=digest(data),
               before=before,after=after),actor,0)
        engine._finance_log(cur,"导入年度批次",BATCH,actor)
        conn.commit()
        return dict(result,status="imported",fingerprint=after)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file",type=Path)
    parser.add_argument("--actor",required=True)
    parser.add_argument("--confirm")
    parser.add_argument("--rollback",action="store_true")
    args=parser.parse_args()
    if not args.rollback and not args.file:
        parser.error("导入须提供 --file")
    data=None if args.rollback else json.loads(args.file.read_text("utf-8-sig"))
    print(json.dumps(run(data,args.actor,args.confirm,args.rollback),ensure_ascii=False,indent=2))
