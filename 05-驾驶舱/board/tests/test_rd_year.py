"""年度写入反例。只在本机隔离 MySQL 中运行。"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import pytest
from fastapi import HTTPException
from db import engine
from tests.test_staff_efficiency_mysql import connect, seed


@pytest.fixture
def db(monkeypatch):
    if not os.getenv("PM_ACCESS_TEST_PORT"):
        pytest.skip("未指定隔离库")
    monkeypatch.setattr(engine, "get_conn", connect)
    seed()
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET allowed_pages='[\"staff\",\"budget\",\"overview\",\"cost\"]'")
        cur.execute("UPDATE board_dataset_rows SET payload=JSON_SET(payload,'$.yrB',100)")
        cur.execute("UPDATE board_dataset_rows SET payload=JSON_SET(payload,'$.dept','化学研究二室') "
                    "WHERE row_key='CR287/CA288'")
        cur.execute("INSERT INTO board_dataset_rows(dataset,row_key,payload,row_index) VALUES ('goals','legacy',%s,0)",
                    (json.dumps(dict(code="AB300",goal="申报",planLast="2026-12-31")),))
        conn.commit()
    from db import rd
    return rd


def send(db, action="submit", version=0, actor="Admin", **changes):
    body = dict(year=2027, code="AB300", action=action, version=version, financeVersion=0)
    if action in ("save", "submit"):
        body.update(lines={"s100":{"q":[120000000,0,0,0],"s":[120000000]+[0]*6}}, days={})
    return db.change(actor, "化学研究一室", "budget", dict(body, **changes))


def evidence():
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT dataset,row_key,payload,version FROM board_dataset_rows ORDER BY id")
        values = cur.fetchall()
        cur.execute("SELECT COUNT(*) AS n FROM board_row_history")
        return values, cur.fetchone()["n"]


def test_reject_and_race(db,monkeypatch):
    initialize()
    before = evidence()
    for args in [dict(actor="项目负责人",action="approve"),dict(actor="科室主任",code="CR287/CA288"),
                 dict(version=8),dict(actor="项目负责人",lines={"s2310":{"q":[1]*4,"s":[4]+[0]*6}}),
                 dict(lines={"s100":{"q":[1]*4,"s":[3]+[0]*6},"s200":{"q":[2]*4,"s":[9]+[0]*6}})]:
        with pytest.raises(HTTPException):
            send(db,**args)
        assert evidence()==before
    send(db)
    before=evidence()
    with pytest.raises(HTTPException):
        send(db,"approve",1,year=2028)
    with monkeypatch.context() as m:
        def fail(*_args):
            raise RuntimeError("模拟审计失败")
        m.setattr(engine,"_finance_log",fail)
        with pytest.raises(RuntimeError):
            send(db,"approve",1)
    assert evidence()==before
    def attempt(_):
        try:
            send(db,"approve",1)
            return True
        except HTTPException as error:
            assert error.status_code==409
            return False
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(attempt,range(2)))==1
    assert db.records("rd_finance",2027)["AB300"]["amount"]==120
    assert db.records("rd_finance",2026)["AB300"]["amount"]==100


def test_revoke_or_revise(db):
    initialize()
    send(db)
    db.change("Admin",None,"finance",dict(year=2027,code="AB300",version=0,amount=130))
    before=evidence()
    with pytest.raises(HTTPException):
        send(db,"approve",1)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET allowed_pages='[]'")
        conn.commit()
    with pytest.raises(HTTPException) as exc:
        send(db,"return",1,reason="补充明细")
    assert exc.value.status_code==403
    assert evidence()==before

def initialize():
    from db import years
    with connect() as conn,conn.cursor() as cur:
        cur.execute("INSERT INTO board_dataset_rows(dataset,row_key,payload,row_index) VALUES ('meta','meta',%s,0)",
                    (json.dumps({"yearBudget":350}),))
        conn.commit()
    preview=years.initialize(2026,{},"Admin")
    assert not preview["errors"]
    return years.initialize(2026,{},"Admin",preview["token"])


def test_cross_year(db):
    from db import years
    from data.payload import build_board_payload
    initialize()
    assert years.initialize(2026,{},"Admin")["status"]=="already_initialized"
    def read(year):
        return build_board_payload("all",None,None,year=year)
    before=read(2026)
    data=dict(code="AB300",goal="申报",year=2027,planLast="2027-01-20",inKpi="是")
    key=engine.create_dataset_row("goals","AB300|申报",data,"Admin")
    send(db)
    assert next(p for p in read(2027)["data"]["projects"] if p["code"]=="AB300")["yrB"] is None
    send(db,"approve",1)
    a,b=read(2026),read(2027)
    assert [next(p for p in x["data"]["projects"] if p["code"]=="AB300")["yrB"] for x in (a,b)]==[100,120]
    assert a["rowKeys"]["goals"]==["legacy"] and b["rowKeys"]["goals"]==[key]
    assert b["annual"]["previous"][0]["year"]==2026
    with pytest.raises(HTTPException):
        years.import_goals(2027,[data],a["datasetTokens"]["goals"],"Admin")
    with pytest.raises(engine.RowVersionConflict):
        engine.apply_row_edits([dict(dataset="goals",rowKey=key,version=1,year=2026,patch={"planLast":"2026-01-01"})],"Admin")
    years.import_goals(2027,[dict(data,planLast="2027-12-31")],b["datasetTokens"]["goals"],"Admin")
    assert read(2026)["rowVersions"]["goals"]==before["rowVersions"]["goals"]
    assert read(2027)["rowKeys"]["goals"]==[key]
    report=build_board_payload("all",None,None,year=2026,report_month="2026-12")
    assert len(report["annual"]["reportGoals"])==2
    assert "rd_budget" not in json.dumps(report)


def test_rollback(db):
    from db import years
    result=initialize()
    assert years.rollback(result["fingerprint"],"Admin")["status"]=="restored"
    assert not db.records("rd_finance",2026)
    assert "year" not in engine.fetch_dataset_rows_with_versions(["goals"])["goals"][0][1]

def test_http_scope_and_report(db,monkeypatch):
    from api import deps
    from auth.permissions import PermissionDirectory
    from auth.identity import DepartmentResolver
    from tests.test_staff_efficiency_mysql import client
    monkeypatch.setattr(deps,"PERMISSIONS",PermissionDirectory(connect))
    monkeypatch.setattr(deps,"DEPARTMENTS",DepartmentResolver(resolver=lambda people:[
        {"department_name":"化学研究一室","lookup_status":"OK"}]))
    initialize()
    c=client()
    send(db,year=2026,financeVersion=1)
    for role in ["项目负责人","科室主任"]:
        result=client(role).get("/api/rd/budget?year=2026")
        assert result.status_code==200,result.text[:160]
        assert "CR287" not in result.text
    for query in ["?year=2026","?reportMonth=2026-12"]:
        response=c.get("/api/ui-context"+query)
        assert response.status_code==200,response.text[:180]
        assert "120000000" not in response.text
        assert response.json()["data"]["projects"][0]["yrB"]==100
    send(db,"return",1,year=2026,financeVersion=1,reason="调整")
    send(db,"submit",2,year=2026,financeVersion=1)
    send(db,"approve",3,year=2026,financeVersion=1)
    send(db,"adjust",4,year=2026,financeVersion=2)
    send(db,"save",5,year=2026,financeVersion=2,lines={"s100":{"q":[130000000,0,0,0],"s":[130000000]+[0]*6}})
    for query in ["?year=2026","?reportMonth=2026-12"]:
        response=c.get("/api/ui-context"+query)
        assert response.json()["data"]["projects"][0]["yrB"]==120
        assert "130000000" not in response.text and "rd_budget" not in response.text
    assert len(c.get("/api/rd/budget?year=2026").json()["applications"]["AB300"]["history"])==6
    assert c.get("/api/rd/capacity?year=2026").status_code==403
    with connect() as conn,conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET allowed_pages='[\"cost\"]'")
        conn.commit()
    assert c.get("/api/rd/budget?year=2026").status_code==403
    with connect() as conn,conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET allowed_pages=%s",(json.dumps(["capacity"]),))
        conn.commit()
    assert c.get("/api/rd/capacity?year=2027").status_code==403
    with connect() as conn,conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET allowed_pages=%s",(json.dumps(["staff","capacity"]),))
        conn.commit()
    assert c.get("/api/ui-context?year=2027").json()["context"]["annual"]["year"]==2027
    assert c.get("/api/rd/capacity?year=2027").status_code==200
    assert c.get("/api/rd/budget?year=2027").status_code==403


def test_staff_and_actual(db):
    initialize()
    body=dict(year=2027,version=0,office="一室",values={"actualHeadcount":5,"items":{
        "extra:AB300":{"stageCategory":"在研","workloadFactor":0,"code":"AB300"}}})
    db.change("科室主任","化学研究一室","staff",body)
    before=evidence()
    for role,dept in [("项目负责人",None),("科室主任","化学研究二室"),("科室主任","化学研究一室")]:
        with pytest.raises(HTTPException):
            db.change(role,dept,"staff",body)
        assert evidence()==before
    assert not db.records("rd_staff",2026)
    with connect() as conn,conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET allowed_pages='[\"data\",\"cost\"]'")
        cur.execute("INSERT INTO board_dataset_rows(dataset,row_key,payload,row_index) VALUES ('monthly','AB300|2027-01',%s,0)",
                    (json.dumps(dict(code="AB300",ym="2027-01",amt=1)),))
        conn.commit()
    row=dict(code="AB300",ym="2027-01",subject="s100",yuan=10000)
    def preview(rows):
        return db.change("Admin",None,"actual",dict(action="preview",year=2027,rows=rows))
    for rows in [[dict(row,yuan=9999.99)],[row,row],[dict(row,ym="2027-02")]]:
        with pytest.raises(HTTPException):
            preview(rows)
    body=dict(action="import",year=2027,rows=[row],token=preview([row])["token"])
    db.change("Admin",None,"actual",body)
    with pytest.raises(HTTPException):
        db.change("Admin",None,"actual",body)
    from data.payload import build_board_payload
    assert build_board_payload("all",None,None,year=2027)["data"]["projects"][0]["yrS"]==1


def test_preview_rollback_and_retry(db,monkeypatch):
    from db import years
    with pytest.raises(HTTPException):
        send(db)
    with connect() as conn,conn.cursor() as cur:
        cur.execute("INSERT INTO board_dataset_rows(dataset,row_key,payload,row_index) VALUES ('meta','meta',%s,0)",
                    (json.dumps({"yearBudget":350}),))
        conn.commit()
    preview=years.initialize(2026,{},"Admin")
    before=evidence()
    with monkeypatch.context() as m:
        def fail(*args):
            raise RuntimeError("模拟初始化审计失败")
        m.setattr(engine,"_finance_log",fail)
        with pytest.raises(RuntimeError):
            years.initialize(2026,{},"Admin",preview["token"])
    assert evidence()==before
    result=years.initialize(2026,{},"Admin",preview["token"])
    years.rollback(result["fingerprint"],"Admin")
    preview=years.initialize(2026,{},"Admin")
    result=years.initialize(2026,{},"Admin",preview["token"])
    send(db)
    with pytest.raises(HTTPException):
        years.rollback(result["fingerprint"],"Admin")


def test_approve_or_return(db):
    initialize()
    with pytest.raises(HTTPException):
        send(db,support=120000001)
    send(db,support=500000)
    def act(action):
        try:
            return send(db,action,1,reason="复核")["status"]
        except HTTPException as exc:
            assert exc.status_code==409
            return "conflict"
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(act,["approve","return"]))
    assert results.count("conflict")==1
    app=db.records("rd_budget",2027)["AB300"]
    assert len(app["history"])==2
    if "已审定" in results:
        posted=db.records("rd_finance",2027)["AB300"]
        assert posted["amount"]==120 and posted["approved"]["support"]==500000
    else:
        assert not db.records("rd_finance",2027)


def test_selected_year_import(db):
    from data.payload import build_board_payload
    from db import years
    initialize()
    def data(y=2026,month=None):
        return build_board_payload("all",None,None,year=y,report_month=month)
    a=data()
    rows=[dict(a["data"]["goals"][0],fin="2027-01-10",status="已完成")]
    imported=years.import_goals(2026,rows,a["datasetTokens"]["goals"],"Admin")
    assert imported["token"]==data()["datasetTokens"]["goals"]
    assert not data(2026,"2026-12")["data"]["goals"][0]["fin"]
    assert data(2027,"2027-01")["annual"]["reportGoals"][0]["fin"]=="2027-01-10"
    allrows=[(p["code"],dict(p,yrB=150)) for p in a["data"]["projects"]]
    with pytest.raises(engine.FinanceInputError):
        engine.replace_dataset("projects",allrows,"Admin",a["datasetTokens"]["projects"])
    engine.replace_dataset("projects",allrows,"Admin",a["datasetTokens"]["projects"],year=2026)
    assert data()["data"]["projects"][0]["yrB"]==150
    assert data(2027)["data"]["projects"][0]["yrB"] is None
    before=evidence()
    with pytest.raises(HTTPException):
        engine.replace_dataset("projects",allrows,"Admin",data()["datasetTokens"]["projects"],year=2026)
    assert evidence()==before


def test_approved_cent_and_remaining_pool(db):
    from data.payload import build_board_payload
    initialize()
    def amounts():
        data=build_board_payload("all",None,None,year=2026)["data"]
        return (data["meta"]["yearBudget"], data["meta"]["namedBudget"],data["meta"]["otherBudget"])
    old=amounts()
    send(db,year=2026,financeVersion=1,lines={"s100":{"q":[100000001,0,0,0],"s":[100000001]+[0]*6}})
    assert amounts()==old
    send(db,"approve",1,year=2026,financeVersion=1)
    assert amounts()==(350,round(old[1]+.000001,6),round(old[2]-.000001,6))


def test_staff_batch_conflict_and_scope(db):
    initialize()
    first=dict(office="一室",version=0,values=dict(items={"extra:AB300":{
        "code":"AB300","stageCategory":"在研","managerN":1.25,"otherN":2.5,"removed":False}}))
    second=dict(office="二室",version=0,values=dict(items={},actualHeadcount=33))
    def save(actor,*items):
        return db.change(actor,"化学研究一室","staff",dict(year=2027,changes=list(items)))
    with pytest.raises(HTTPException):
        save("科室主任",first,second)
    with pytest.raises(HTTPException):
        save("Admin",first,first)
    assert not db.records("rd_staff",2027)
    save("Admin",first,second)
    with pytest.raises(HTTPException):
        save("Admin",dict(first,version=1),second)
    def compete():
        try:
            save("Admin",dict(first,version=1))
            return 200
        except HTTPException as exc:
            return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _:compete(),range(2)))==[200,409]
    result=db.records("rd_staff",2027)
    assert result["一室"]["version"]==2
    assert result["一室"]["items"]["extra:AB300"]["managerN"]==1.25
    assert not db.records("rd_staff",2026)


def test_goal_source_id_controls_matching(db):
    from data.payload import build_board_payload
    from db import years
    initialize()
    with connect() as conn, conn.cursor() as cur:
        for i in (1,2):
            goal=dict(year=2027,code="AB300",goal="申报",sourceId="src-"+str(i),ms=5,stage="申报")
            db.put(cur,"goals","goal-"+str(i),goal,"Admin")
        conn.commit()
    def snapshot():
        return build_board_payload("all",None,None,year=2027)
    view=snapshot()
    rows=view["data"]["goals"]
    token=view["datasetTokens"]["goals"]
    for invalid in ("","unknown",None):
        bad=[dict(row,sourceId=invalid) for row in rows]
        if invalid is None:
            for row in bad:row.pop("sourceId")
        with pytest.raises(HTTPException):
            years.import_goals(2027,bad,token,"Admin")
    rows[0]["planLast"]="2027-07-01"
    years.import_goals(2027,rows[::-1],token,"Admin")
    latest=snapshot()
    assert set(latest["rowKeys"]["goals"])=={"goal-1","goal-2"}
    assert {g["sourceId"]:g.get("planLast") for g in latest["data"]["goals"]}=={
        rows[0]["sourceId"]:"2027-07-01",rows[1]["sourceId"]:None}
