# -*- coding: utf-8 -*-
"""人效比底稿、现算汇总与权限关联。"""

import pytest

from data import staff_efficiency as staff
from data.datasets import DATASETS_BY_NAME, EDITABLE_FIELDS, patch_errors, row_key_for


@pytest.fixture
def source():
    return staff.read_workbook(staff.DEFAULT_SOURCE)


def test_real_source_has_only_four_departments_and_66_projects(source):
    assert [r["dept"] for r in source["depts"]] == ["一室", "二室", "三室", "四室", "__all__"]
    assert [sum(r["dept"] == d for r in source["projects"]) for d in staff.DEPARTMENTS] == [25, 18, 12, 11]
    assert len(source["projects"]) == 66
    assert source["source"]["sheet"] == "人效比"
    assert len(source["source"]["sha256"]) == 64


def test_identity_and_exact_eight_fields(source):
    assert EDITABLE_FIELDS[staff.PROJECTS] == frozenset({"sourceStage", "stageFactor", "difficultyFactor", "workloadFactor",
        "formulationPeople", "qualityPeople", "projectTotal", "remark"})
    assert EDITABLE_FIELDS[staff.DEPTS] == frozenset({"capacityNote"})
    ds = DATASETS_BY_NAME[staff.PROJECTS]
    keys = [row_key_for(ds, r, i) for i, r in enumerate(source["projects"])]
    assert len(keys) == len(set(keys)) == 66
    assert row_key_for(ds, source["projects"][0], 999) == keys[0]


def test_source_formula_and_fractional_people_are_preserved(source):
    rows = {r["sourceCode"]: r for r in source["projects"]}
    assert rows["GO086-1-F-2"]["projectTotal"] is None
    assert rows["ET301-1-F-2"]["formulationPeople"] is None
    assert rows["ET301-1-F-2"]["qualityPeople"] == 0
    assert rows["ET301-1-F-2"]["projectTotal"] == 0
    assert rows["GI343"]["projectTotal"] == 0.3
    assert "请确认" in rows["GI343"]["remark"]
    assert rows["OL293-A"]["formulationPeople"] == 2.5
    assert rows["LA114-A"]["formulationPeople"] == 0.2
    assert patch_errors(staff.PROJECTS, {"formulationPeople": None, "qualityPeople": 0.3}) == {}


@pytest.mark.parametrize("field,value", [("stageFactor", 1.1), ("stageFactor", -0.1),
    ("workloadFactor", float("nan")), ("difficultyFactor", float("inf")),
    ("projectTotal", -1), ("qualityPeople", True), ("formulationPeople", "1")])
def test_invalid_numbers_rejected(field, value):
    assert field in patch_errors(staff.PROJECTS, {field: value})


def test_stage_workload_limits_and_confirmed_exceptions():
    assert patch_errors(staff.PROJECTS, {"workloadFactor": 0.6}, previous={"stageCategory": "申报"})
    assert patch_errors(staff.PROJECTS, {"workloadFactor": 1.1}, previous={"stageCategory": "发补"})
    for value in [0, 0.5, 1.7, 2]:
        assert not patch_errors(staff.PROJECTS, {"workloadFactor": value}, previous={"stageCategory": "在研"})


def test_source_summary_matches_excel(source):
    rows = staff.summarize(source["depts"], source["projects"], "all")
    assert [r["weightedProjects"] for r in rows] == [22.8, 17.1, 8.6, 9.3, 57.8]
    assert [r["ratio"] for r in rows] == [2.15, 1.93, 3.26, 3.23, 2.42]
    assert [r["totalN"] for r in rows] == [25, 18, 12, 11, 66]
    assert rows[-1]["actualHeadcount"] == 140
    assert rows[-1]["headcount"] == 144
    assert rows[0]["researchN"] == 13  # IF145工作量0仍计入。


def test_saved_workload_changes_summary_but_reference_factors_do_not(source):
    original = staff.summarize(source["depts"], source["projects"], "all")
    row = source["projects"][0]
    row.update(sourceStage="在研（临床阶段，待补充资料）", stageFactor=0.5, difficultyFactor=99, formulationPeople=8, projectTotal=4)
    assert staff.summarize(source["depts"], source["projects"], "all") == original
    row["workloadFactor"] = 1.2
    changed = staff.summarize(source["depts"], source["projects"], "all")
    assert (changed[0]["weightedProjects"], changed[0]["ratio"]) == (23, 2.13)
    assert (changed[-1]["weightedProjects"], changed[-1]["ratio"]) == (58, 2.41)


def test_rounding_total_uses_rounded_department_values_and_not_average():
    depts = [{"dept": d, "headcount": 1, "actualHeadcount": 1} for d in ["一室", "二室"]]
    projects = [{"dept": d, "stageCategory": "在研", "workloadFactor": 0.15} for d in ["一室", "二室"]]
    rows = staff.summarize(depts, projects, "all")
    assert [r["weightedProjects"] for r in rows] == [0.2, 0.2, 0.4]
    assert rows[-1]["ratio"] == 5


def test_zero_and_missing_workload_are_different(source):
    projects = [dict(source["projects"][0], workloadFactor=0)]
    depts = [source["depts"][0]]
    rows = staff.summarize(depts, projects, "own")
    assert rows[0]["weightedProjects"] == 0 and rows[0]["ratio"] is None
    projects[0]["workloadFactor"] = None
    rows = staff.summarize(depts, projects, "own")
    assert rows[0]["weightedProjects"] is None and rows[-1]["weightedProjects"] is None
    assert rows[0]["missingWorkload"] == 1 and rows[0]["totalN"] == 1
    assert rows[-1]["capacityNote"] == ""


def test_code_links_use_exact_codes_existing_splits_and_all_parts():
    master = {"CR287/CA288", "BU275", "BU275-A", "PA023", "PA023-1"}
    assert staff.resolve_codes("CA288", master) == {"CR287/CA288"}
    assert staff.resolve_codes("CR287", master) == {"CR287/CA288"}
    assert staff.resolve_codes("BU275（3.12中美欧）", master) == {"BU275"}
    assert staff.resolve_codes("PA023/PA023-1（美国）", master) == {"PA023", "PA023-1"}
    assert not staff.resolve_codes("BU27", master)
    assert not staff.resolve_codes("PA023/UNKNOWN", master)
    assert staff.resolve_codes("PA023/PA023-1（美国）", master | {"PA023/PA023-1"}) == {"PA023/PA023-1"}


def test_lock_file_rejected():
    with pytest.raises(ValueError, match="锁文件"):
        staff.read_workbook(staff.DEFAULT_SOURCE.with_name("~$" + staff.DEFAULT_SOURCE.name))


@pytest.fixture
def scoped_payload(monkeypatch, source):
    from data import payload
    rows = {staff.DEPTS: [(r["dept"], r, 2) for r in source["depts"]],
            staff.PROJECTS: [(r["dept"] + "|" + r["sourceCode"], r, 2) for r in source["projects"]],
            "projects": [("AB300", {"code": "AB300", "owner": "负责人甲", "dept": "化学研究一室"}, 1),
                         ("CR287/CA288", {"code": "CR287/CA288", "owner": "乙", "dept": "化学研究一室"}, 1)]}
    monkeypatch.setattr(payload.engine, "fetch_dataset_rows_with_versions", lambda names: {n: rows.get(n, []) for n in names})
    monkeypatch.setattr(payload.engine, "fetch_row_edits", lambda: {})
    monkeypatch.setattr(payload.engine, "dataset_tokens", lambda names: {n: "fingerprint" for n in names})
    return payload.build_board_payload


def test_payload_crops_rows_keys_versions_and_summary(scoped_payload):
    from auth.page_access import datasets_for_pages
    allowed = datasets_for_pages(("staff",))
    assert staff.DATASETS <= allowed
    assert not staff.DATASETS.intersection(datasets_for_pages(("data",)))
    own = scoped_payload("own", None, "负责人甲", allowed)
    assert len(own["data"][staff.PROJECTS]) == 1
    assert own["rowKeys"][staff.PROJECTS] == ["一室|AB300"]
    assert own["rowVersions"][staff.PROJECTS] == [2]
    assert [r["dept"] for r in own["data"][staff.DEPTS]] == ["一室"]
    assert own["data"]["staff_efficiency_summary"][0]["totalN"] == 1
    assert own["data"]["staff_efficiency_summary"][0]["weightedProjects"] == 1
    dept = scoped_payload("dept", "化学研究一室", None, allowed)
    assert len(dept["data"][staff.PROJECTS]) == 25
    assert all(k.startswith("一室|") for k in dept["rowKeys"][staff.PROJECTS])
    assert len(scoped_payload("all", None, None, allowed)["data"][staff.PROJECTS]) == 66
    for scope, department, person in [("dept", None, None), ("own", None, None), ("none", None, None)]:
        assert scoped_payload(scope, department, person, allowed)["data"][staff.PROJECTS] == []
    hidden = scoped_payload("all", None, None, datasets_for_pages(("data",)))
    assert hidden["data"][staff.PROJECTS] == []
    assert not hidden["data"].get("staff_efficiency_summary")
    for key in ["rowKeys", "rowVersions", "datasetTokens", "edits"]:
        assert staff.PROJECTS not in hidden[key]


def test_composite_rows_require_every_visible_project():
    rows = {staff.DEPTS: [("二室", {"dept": "二室"})], staff.PROJECTS: [
        ("二室|PA023", {"dept": "二室", "sourceCode": "PA023/PA023-1（美国）"}),
        ("二室|unknown", {"dept": "二室", "sourceCode": "UNKNOWN"})]}
    master = [{"code": "PA023"}, {"code": "PA023-1"}]
    assert not staff.restrict_pairs(rows, "own", None, master, {"PA023"})[staff.PROJECTS]
    assert len(staff.restrict_pairs(rows, "own", None, master, {"PA023", "PA023-1"})[staff.PROJECTS]) == 1
    assert len(staff.restrict_pairs(rows, "dept", "化学研究二室", master, set())[staff.PROJECTS]) == 2


def grant(role="Admin", edit=True, pages=("staff", "data")):
    from auth.permissions import BoardGrant, ROLE_TO_BOARD_ROLE
    view = {"科室主任": "查看本科室项目", "项目负责人": "查看本人项目"}.get(role, "查看全部项目")
    return BoardGrant("staff-user", "负责人甲", role, ROLE_TO_BOARD_ROLE[role],
                      frozenset({view, *(["编辑/导出"] if edit else [])}), frozenset(pages))


@pytest.fixture
def staff_api(monkeypatch, scoped_payload):
    from fastapi.testclient import TestClient
    from api import deps, routes_state
    from api.main import app
    from auth.identity import DepartmentResolver
    from auth.session import SESSION_COOKIE_NAME, Principal, encode_session
    from tests.conftest import TEST_SECRET
    from tests.test_api import FakeDirectory
    from tests.test_state_routes import RecordingEngine
    directory = FakeDirectory({"staff-user": grant()})
    monkeypatch.setattr(deps, "PERMISSIONS", directory)
    monkeypatch.setattr(deps, "DEPARTMENTS", DepartmentResolver(resolver=lambda people: [
        {"department_name": "化学研究一室", "lookup_status": "OK"}]))
    recorder = RecordingEngine()
    monkeypatch.setattr(routes_state, "engine", recorder)
    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE_NAME, encode_session(Principal("staff-user", "负责人甲"), secret=TEST_SECRET, max_age=3600))
    return client, recorder, directory


def test_api_requires_version_rejects_locked_fields_and_limits(staff_api):
    client, recorder, _ = staff_api
    change = {"dataset": staff.PROJECTS, "rowKey": "一室|AB300", "patch": {"workloadFactor": 1.2}}
    assert client.post("/api/edits", json={"changes": [change]}).status_code == 422
    assert client.post("/api/edits", json={"changes": [{**change, "version": 1}]}).status_code == 409
    for patch in [{"dept": "二室"}, {"sourceCode": "伪造"}, {"stageCategory": "发补"}, {}, None]:
        assert client.post("/api/edits", json={"changes": [{**change, "version": 2, "patch": patch}]}).status_code == 422
    assert client.post("/api/edits", json={"changes": [{**change, "rowKey": "一室|FC181", "version": 2, "patch": {"workloadFactor": 0.6}}]}).status_code == 422
    assert client.post("/api/edits", json={"changes": [{**change, "version": 2}]}).status_code == 200


@pytest.mark.parametrize("role,key,status", [("Admin", "__all__", 200), ("Admin", "二室", 200),
    ("科室主任", "一室", 200), ("科室主任", "二室", 403), ("科室主任", "__all__", 403),
    ("项目负责人", "一室", 403), ("PMO", "一室", 403)])
def test_capacity_write_is_role_and_row_scoped(staff_api, role, key, status):
    client, _, directory = staff_api
    directory.grants["staff-user"] = grant(role)
    change = {"dataset": staff.DEPTS, "rowKey": key, "version": 2, "patch": {"capacityNote": "可承接1个项目"}}
    assert client.post("/api/edits", json={"changes": [change]}).status_code == status


def test_no_edit_no_page_and_out_of_scope_writes_denied(staff_api):
    client, _, directory = staff_api
    change = {"dataset": staff.PROJECTS, "rowKey": "一室|AB300", "version": 2, "patch": {"remark": "修改"}}
    for g in [grant(edit=False), grant(pages=("data",))]:
        directory.grants["staff-user"] = g
        assert client.post("/api/edits", json={"changes": [change]}).status_code == 403
    directory.grants["staff-user"] = grant("项目负责人")
    assert client.post("/api/edits", json={"changes": [{**change, "rowKey": "一室|CA288"}]}).status_code == 403


def test_fixed_baseline_cannot_be_created_replaced_deleted_or_archived(staff_api):
    client, _, _ = staff_api
    for ds, key in [(staff.PROJECTS, "一室|AB300"), (staff.DEPTS, "一室")]:
        assert client.post("/api/rows", json={"dataset": ds, "payload": {}}).status_code == 422
        assert client.put("/api/datasets/" + ds, json={"rows": []}).status_code == 422
        assert client.delete("/api/rows/" + ds + "/" + key).status_code == 422
        assert client.post("/api/files", json={"dataset": ds, "filename": "baseline.csv", "content": "anything"}).status_code == 422


def test_bridge_edit_metadata_matches_capacity_role(staff_api, monkeypatch):
    from api import routes_board
    from auth.session import Principal
    monkeypatch.setattr(routes_board.engine, "fetch_user_state", lambda uid: {})
    monkeypatch.setattr(routes_board.engine, "fetch_shared_state", lambda key: None)
    for role, editable in [("Admin", True), ("科室主任", True), ("项目负责人", False), ("PMO", False)]:
        data, bridge = routes_board._bridge_payload(Principal("staff-user", "负责人甲"), grant(role))
        assert bool(bridge["editableFields"][staff.DEPTS]) == editable
        assert (staff.DEPTS in bridge["writableDatasets"]) == editable
        assert not bridge["createFields"].get(staff.PROJECTS)


def test_owner_views_match_exact_links_multiple_owners_and_recompute(source):
    pairs = [(r['dept'] + '|' + r['sourceCode'], r) for r in source['projects']]
    master = [{'code':'AB300','owner':'甲、乙'}, {'code':'CR287/CA288','owner':['乙','丙']},
              {'code':'BU275','owner':'丁'}, {'code':'BU275-A','owner':'不能按前缀匹配'}]
    views = {v['owner']:v for v in staff.owner_views(source['depts'],pairs,master)}
    assert set(views) == {'甲','乙','丙','丁'}
    assert views['甲']['rowKeys'] == ['一室|AB300']
    assert views['乙']['rowKeys'] == ['一室|AB300','一室|CA288','一室|CR287']
    assert views['乙']['summary'][0]['totalN'] == 3
    assert views['乙']['summary'][0]['weightedProjects'] == 5
    assert views['乙']['summary'][0]['ratio'] == 9.8
    assert views['甲']['summary'][0]['actualHeadcount'] == 49
    assert views['甲']['summary'][-1]['capacityNote'] == ''
    assert views['丁']['rowKeys'] == ['二室|BU275（3.12中美欧）']
    source['projects'][0]['workloadFactor'] = 1.2
    updated = staff.owner_views(source['depts'],pairs,master)
    assert next(v for v in updated if v['owner']=='甲')['summary'][0]['weightedProjects'] == 1.2


def test_owner_views_require_complete_composite_links_and_preserve_missing_values():
    depts = [{'dept':'一室','headcount':10,'actualHeadcount':9}]
    pairs = [('composite',{'dept':'一室','sourceCode':'A/B','stageCategory':'在研','workloadFactor':None})]
    assert not staff.owner_views(depts,pairs,[{'code':'A','owner':'甲'}])
    views = staff.owner_views(depts,pairs,[{'code':'A','owner':'甲、甲'},{'code':'B','owner':'甲、乙'}])
    assert [v['owner'] for v in views] == ['乙','甲']
    assert all(v['rowKeys'] == ['composite'] for v in views)
    assert all(v['summary'][0]['ratio'] is None and v['summary'][0]['missingWorkload']==1 for v in views)


def test_owner_views_are_built_after_scope_and_page_authorization(scoped_payload):
    from auth.page_access import datasets_for_pages
    allowed = datasets_for_pages(('staff',))
    own = scoped_payload('own',None,'负责人甲',allowed)['data']['staff_efficiency_owner_views']
    assert len(own)==1 and own[0]['owner']=='负责人甲'
    assert own[0]['rowKeys']==['一室|AB300']
    assert own[0]['summary'][0]['totalN']==1
    assert {v['owner'] for v in scoped_payload('dept','化学研究一室',None,allowed)['data']['staff_efficiency_owner_views']}=={'负责人甲','乙'}
    for scope,department,person in [('dept',None,None),('own',None,None),('none',None,None)]:
        assert scoped_payload(scope,department,person,allowed)['data']['staff_efficiency_owner_views']==[]
    hidden = scoped_payload('all',None,None,datasets_for_pages(('data',)))
    assert 'staff_efficiency_owner_views' not in hidden['data']


def test_source_stage_text_validation():
    from data.datasets import FIELD_RULES
    limit = FIELD_RULES["staff_efficiency_projects.sourceStage"]["max"]
    for value in ["在研（临床阶段）\n补充说明", "", None, "阶" * limit]:
        assert not patch_errors(staff.PROJECTS, {"sourceStage": value})
    for value in [12, True, ["在研"], "阶" * (limit + 1)]:
        assert "sourceStage" in patch_errors(staff.PROJECTS, {"sourceStage": value})


def test_source_stage_edit_uses_existing_scope_and_versions(staff_api):
    client, _, directory = staff_api
    change = {"dataset": staff.PROJECTS, "rowKey": "一室|AB300", "version": 2,
              "patch": {"sourceStage": "在研（临床阶段）\n待补充资料"}}
    for role in ["Admin", "科室主任", "项目负责人"]:
        directory.grants["staff-user"] = grant(role)
        assert client.post("/api/edits", json={"changes": [change]}).status_code == 200
    assert client.post("/api/edits", json={"changes": [{**change,"version":1}]}).status_code == 409
    assert client.post("/api/edits", json={"changes": [{**change,"version":None}]}).status_code == 422
    assert client.post("/api/edits", json={"changes": [{**change,"rowKey":"一室|CA288"}]}).status_code == 403
    for denied in [grant(edit=False), grant(pages=("data",))]:
        directory.grants["staff-user"] = denied
        assert client.post("/api/edits", json={"changes": [change]}).status_code == 403


def test_capacity_prediction_uses_current_year_goals_and_two_project_boundary():
    summary = [{"dept":"一室","capacityNote":"某项目组，几个什么类型的项目，每月更新，手动补充"},
               {"dept":"__all__","capacityNote":"累计可承接新项目几个"}]
    projects, goals = [], []
    for owner, unfinished in [("零",0),("一",1),("二",2),("三",3)]:
        for index in range(max(1,unfinished)):
            code = owner + str(index)
            projects.append({"code":code,"owner":owner,"dept":"化学研究一室","stage":"已获批"})
            goals.append({"code":code,"planFirst":"2026-01-01","fin":"2026-02-01" if unfinished==0 else ""})
    result = staff.capacity_predictions(summary,projects,goals,2026)
    assert result[0]["capacityAuto"] and result[1]["capacityAuto"]
    text = result[0]["capacityPrediction"]
    for owner,count in [("零",0),("一",1),("二",2)]:
        assert f"{owner}（未完成{count}个项目）" in text
    assert "三（" not in text
    assert result[0]["capacityNote"] == summary[0]["capacityNote"]
    assert "capacityPrediction" not in summary[0]


def test_capacity_prediction_counts_unique_projects_all_visible_departments_and_year():
    summary = [{"dept":"一室","capacityNote":""},{"dept":"二室","capacityNote":""},
               {"dept":"__all__","capacityNote":""}]
    projects = [{"code":"A","owner":"甲、乙、乙","dept":"化学研究一室","stage":"在研"},
                {"code":"B","owner":"甲","dept":"化学研究二室"},
                {"code":"C","owner":"甲","dept":"化学研究二室"}]
    goals = [{"code":"A","planFirst":"2026-03-01","planLast":"2027-01-01","fin":"2026-04-01"},
             {"code":"A","planFirst":"2026-05-01","fin":""},
             {"code":"B","planLast":"2025-12-01","fin":"2026-01-01"}]
    result = staff.capacity_predictions(summary,projects+projects,goals,2026)
    assert "甲（" not in result[0]["capacityPrediction"]
    assert "乙（未完成1个项目）" in result[0]["capacityPrediction"]
    assert result[-1]["capacityPrediction"].count("乙（")==1
    selected = staff.capacity_predictions(summary,projects,goals,2026,owner="甲")
    assert "暂无" in selected[0]["capacityPrediction"]
    goals[1]["fin"]="2026-06-01"
    changed = staff.capacity_predictions(summary,projects,goals,2026)
    assert "甲（未完成2个项目）" in changed[0]["capacityPrediction"]
    assert "乙（未完成0个项目）" in changed[0]["capacityPrediction"]


def test_capacity_prediction_preserves_manual_notes_and_resolves_merged_project_goals():
    summary = [{"dept":"一室","capacityNote":"人工确认：暂不接新项目"},{"dept":"__all__","capacityNote":""}]
    projects=[{"code":"CR287/CA288","owner":"甲","dept":"化学研究一室"}]
    goals=[{"code":code,"planFirst":"2026-01-01","fin":"2026-02-01"} for code in ["CR287","CA288"]]
    result=staff.capacity_predictions(summary,projects,goals,2026)
    assert not result[0]["capacityAuto"]
    assert result[0]["capacityNote"]=="人工确认：暂不接新项目"
    assert "甲（未完成0个项目）" in result[0]["capacityPrediction"]


def test_capacity_predictions_and_owner_filter_do_not_expose_other_scope(scoped_payload):
    from auth.page_access import datasets_for_pages
    allowed=datasets_for_pages(("staff",))
    own=scoped_payload("own",None,"负责人甲",allowed)["data"]
    text=own["staff_efficiency_summary"][0]["capacityPrediction"]
    assert "负责人甲（未完成1个项目）" in text and "乙（" not in text
    all_data=scoped_payload("all",None,None,allowed)["data"]
    selected=next(view for view in all_data["staff_efficiency_owner_views"] if view["owner"]=="负责人甲")
    assert "乙（" not in selected["summary"][0]["capacityPrediction"]
    assert own[staff.DEPTS][0]["capacityNote"]=="某项目组，几个什么类型的项目，每月更新，手动补充"
