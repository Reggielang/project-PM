"""年度初始化、回退、恢复上一次目标导入。未提供 --confirm 时仅读取。"""
from pathlib import Path
import sys,json,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from db import engine,years

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year",type=int)
    parser.add_argument("--actor",required=True)
    parser.add_argument("--assignments",type=Path)
    parser.add_argument("--confirm")
    parser.add_argument("--mode",choices=["init","rollback","goals"],default="init")
    a=parser.parse_args()
    if a.mode=="rollback":
        result=years.rollback(a.confirm,a.actor) if a.confirm else {"status":"需提供初始化后的指纹"}
    elif a.mode=="goals":
        records=engine.fetch_dataset_rows_with_versions(["goals","rd_goal_backup"])
        stock=next(v for _,v,_ in records.get("rd_goal_backup",[]) if v["year"]==a.year)
        token=years.token_for(a.year,records.get("goals",[]))
        result=years.import_goals(a.year,stock["rows"],a.confirm,a.actor) if a.confirm else dict(token=token,rows=stock["rows"])
    else:
        mapping=json.loads(a.assignments.read_text("utf-8-sig")) if a.assignments else {}
        result=years.initialize(a.year,mapping,a.actor,a.confirm)
    print(json.dumps(result,ensure_ascii=False,indent=2))
