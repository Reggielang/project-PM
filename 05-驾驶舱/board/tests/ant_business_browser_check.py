# -*- coding: utf-8 -*-
"""业务页真实浏览器检查；API全部由本脚本合成响应接管。"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[3]
FRONTEND = ROOT / "05-驾驶舱" / "frontend"
OUT = ROOT / "output" / "ant-design-frontend" / "business"
BASE = "http://127.0.0.1:5196/static/ui/"


def fixture():
    source = json.loads((FRONTEND / "src/test/board-fixture.json").read_text(encoding="utf-8"))
    source["context"]["bootstrap"]["allowedPages"] = ["overview", "progress", "cost", "staff", "issues", "risk", "km", "it", "engineering", "data", "log"]
    source["data"].update({
        "projects": [{"code": "P1", "name": "合成制剂项目", "big": "制剂", "sub": "复杂制剂", "dept": "化学研究一室", "owner": "张三", "team": ["张三", "李四"], "stage": "实验室研究", "mkt": "中国", "prio": 1, "prioCat": "在研", "pw": 100, "totB": 100, "totS": 20, "yrB": 80, "yrS": 10},
                     {"code": "P2", "name": "合成原料药项目", "big": "原料药", "sub": "原料药", "dept": "化学研究二室", "owner": "李四", "team": ["李四"], "pw": 60, "totB": 0, "totS": 0, "yrB": None, "yrS": 0}],
        "goals": [{"code": "P1", "name": "合成制剂项目", "big": "制剂", "goal": "申报", "dept": "化学研究一室", "owner": "张三", "inKpi": "是", "planLast": "2026-09-30", "fin": "2026-11-01", "ontime": "逾期", "ms": 1},
                  {"code": "P1", "name": "合成制剂项目", "big": "制剂", "goal": "质量研究", "dept": "化学研究一室", "owner": "张三", "inKpi": "是", "planLast": "2026-10-31", "fin": "", "ms": 4}],
        "achieve": [{"goal": "申报", "big": "制剂", "group": "申报", "planN": 1}, {"goal": "质量研究", "big": "制剂", "group": "质量", "planN": 1}],
        "tasks": [{"code": "P1", "ms": 1, "work": "合成任务", "owner": "张三", "plan": "2026-09-30", "status": "进行中"}],
        "nodes": [{"code": "P1", "seq": 1, "node": "合成关键节点", "st": "2026-08-01", "en": "2026-11-30", "status": "进行中"}],
        "deviation": [{"code": "P1", "reason": "合成延期原因", "cause": "研发", "actPct": 20}],
        "issues": [{"cat": "IT", "prio": "高", "code": "P1", "desc": "合成IT问题", "respDept": "化学研究一室", "resp": "张三、李四", "raiseYm": "2026-09", "targetYm": "2026-09", "prog": 20, "status": "进行中", "inPerf": "是"}],
        "risks": [{"code": "P1", "type": "进度", "desc": "合成进度风险", "owner": "张三", "level": "高", "prob": 50, "impact": 3, "status": "未处置"}],
        "depts": [{"dept": "化学研究一室", "director": "合成主任", "n": 3, "inEff": True}, {"dept": "化学研究二室", "n": 2, "inEff": True}],
        "people": [{"no": "S1", "name": "张三", "dept": "化学研究一室"}, {"no": "S2", "name": "李四", "dept": "化学研究二室"}],
        "monthly": [{"code": "P1", "ym": "2026-10", "amt": 20}],
        "it_projects": [{"id": "IT1", "site": "成都", "projectName": "成都合成IT项目", "requestDept": "研发", "priority": "高", "currentStage": "系统开发", "projectStatus": "正常", "progressPct": 20, "dueText": "2026-10-01", "reportYm": "2026-12", "currentDone": "当月完整原文\n" + "长" * 600, "nextPlan": "跨年次月计划"},
                        {"id": "IT2", "site": "内江", "projectName": "内江合成暂停项目", "projectStatus": "项目暂停", "progressPct": 65, "reportYm": "2026-12", "dueText": "2026-10-01"}],
        "engineering_worklist": [{"id": "E1", "importance": "高", "workItem": "合成独立工程", "responsibleDept": "工程部", "owner": "合成工程负责人", "dueText": "11月底", "progressPct": 0, "progressNote": "保留自由文本"}],
        "staff_efficiency_depts": [{"dept": "一室", "capacityNote": "手工承接说明"}],
        "staff_efficiency_projects": [{"dept": "一室", "stageCategory": "在研", "sourceCode": "P1", "projectName": "合成人效项目", "sourceStage": "在研原文", "stageFactor": .8, "difficultyFactor": 1, "workloadFactor": 1.2, "formulationPeople": 1, "qualityPeople": 1, "projectTotal": 3, "remark": "合成备注"}],
    })
    summary = [{"dept": "一室", "headcount": 5, "actualHeadcount": 3, "researchN": 1, "declarationN": 0, "supplementN": 0, "changeN": 0, "evaluationN": 0, "totalN": 1, "weightedProjects": 1.2, "ratio": 2.5, "capacityNote": "手工承接说明", "missingWorkload": 0},
               {"dept": "__all__", "headcount": 5, "actualHeadcount": 3, "researchN": 1, "totalN": 1, "weightedProjects": 1.2, "ratio": 2.5}]
    source["data"]["staff_efficiency_summary"] = summary
    source["data"]["staff_efficiency_owner_views"] = [{"owner": "张三", "rowKeys": ["F1"], "summary": copy.deepcopy(summary)}]
    source["data"]["meta"].update({"yearBudget": 500, "namedBudget": 80, "otherBudget": 420, "spendAll": 100, "nonProj": 90, "spendProj": 10,
        "subtypes": {"制剂": ["复杂制剂"], "原料药": ["原料药"]}, "issueCats": ["IT"], "msName": {"1": "里程碑一", "2": "里程碑二"}})
    keys = {"projects": ["P1", "P2"], "goals": ["P1|申报", "P1|质量研究"], "achieve": ["申报|制剂", "质量研究|制剂"], "tasks": ["T1"], "nodes": ["P1|1"], "deviation": ["P1"], "issues": ["I1"], "risks": ["R1"], "depts": ["D1", "D2"], "people": ["S1", "S2"], "monthly": ["P1|2026-10"], "it_projects": ["IT1", "IT2"], "engineering_worklist": ["E1"], "staff_efficiency_depts": ["F0"], "staff_efficiency_projects": ["F1"]}
    context = source["context"]
    context["allowedDatasets"] = list(keys)
    context["writableDatasets"] = list(keys)
    context["rowKeys"] = keys
    context["rowVersions"] = {dataset: [4] * len(values) for dataset, values in keys.items()}
    context["datasetTokens"] = {dataset: "initial-token" for dataset in keys}
    context["editableFields"].update({"goals": ["fin", "ontime", "status"], "tasks": ["status", "fin"], "issues": ["prog", "detail", "resp", "respDept", "status", "cat"], "risks": ["level", "prob", "impact", "status"],
        "it_projects": ["progressPct", "currentDone", "nextPlan", "projectStatus", "reportYm", "currentStage"], "engineering_worklist": ["progressPct", "progressNote"],
        "staff_efficiency_projects": ["sourceStage", "stageFactor", "difficultyFactor", "workloadFactor", "formulationPeople", "qualityPeople", "projectTotal", "remark"], "staff_efficiency_depts": ["capacityNote"]})
    context["fieldRules"].update({"fin": {"kind": "date"}, "prog": {"kind": "num", "min": 0, "max": 100}, "prob": {"kind": "num", "min": 0, "max": 100}, "impact": {"kind": "num", "min": 0, "max": 5},
        "projectTotal": {"kind": "num", "min": 0}, "progressPct": {"kind": "num", "min": 0, "max": 100}, "issues.cat": {"kind": "enum", "values": ["IT", "研发"]},
        "it_projects.projectStatus": {"kind": "enum", "values": ["正常", "项目暂停", "项目终止"]}})
    for dataset in ("goals", "tasks"):
        context["fieldRules"][f"{dataset}.status"] = {"kind": "enum", "values": ["进行中", "已完成", "滞后", "滞后完成", "已取消"]}
    for field in ("it_projects.currentDone", "it_projects.nextPlan", "it_projects.remarks", "engineering_worklist.progressNote", "sourceStage", "remark", "capacityNote"):
        context["fieldRules"][field] = {"kind": "text", "max": 2000}
    context["spendSources"] = {"P1": {"baseline": 0}}
    context["deletableDatasets"] = ["issues", "risks", "it_projects", "engineering_worklist", "nodes"]
    context["state"] = {"page": "overview", "f": {"gran": "quarter"}}
    return source



def issue_fixture():
    sample = fixture()
    template = sample["data"]["issues"][0]
    issues = [dict(template, desc=desc, respDept=dept, status=status) for desc, dept, status in [
        ("国内旧问题", "质量部、国内注册", "进行中"),
        ("国内新问题", "项目管理部、国内注册部", "已闭环"),
        ("相似名称", "国内注册部一组", "进行中"),
        ("共同负责", "国际注册、国际注册部、国内注册", "进行中"),
        ("国际新问题", "国际注册部、其他科室", "已闭环"),
        ("国际分组", "国际注册部一组、历史人名、生产基地总经理", "进行中"),
    ]]
    for issue in issues[2:]:
        issue["cat"] = "研发"
    sample["data"]["meta"]["issueCats"] = ["IT", "研发"]
    sample["data"]["issues"] = issues
    ctx = sample["context"]
    paths = [["汇宇制药"], ["汇宇制药", "注册体系"], ["汇宇制药", "生产体系"],
             ["汇宇制药", "生产体系", "制剂生产中心"]]
    paths.extend(["汇宇制药", name] for name in ("质量部", "项目管理部", "其他科室"))
    paths.extend(["汇宇制药", "注册体系", name] for name in ("国内注册部", "国际注册部", "国内注册部一组", "国际注册部一组"))
    aliases = {parts[-1]: "-".join(parts) for parts in paths}
    aliases.update({short: aliases[short + "部"] for short in ("国内注册", "国际注册")})
    ctx["issueDepartments"] = {"paths": paths, "aliases": aliases}
    ctx["rowKeys"]["issues"] = [f"I{i+1}" for i in range(len(issues))]
    ctx["rowVersions"]["issues"] = [4] * len(issues)
    ctx["state"] = {"page": "issues", "f": {}}
    ctx["createFields"]["issues"] = ["cat", "desc", "respDept", "resp"]
    ctx["requiredFields"]["issues"] = ["cat", "desc"]
    return sample


def issue_department_checks(page, current, writes, state_writes):
    before = len(writes)
    current.clear()
    current.update(issue_fixture())
    page.goto(BASE + "#/issues", wait_until="networkidle")
    page.reload(wait_until="networkidle")
    options = page.locator(".ant-select-dropdown:visible .ant-select-item-option-content")
    count = page.locator(".filter-summary b")
    dialog = page.get_by_role("dialog")
    department = page.get_by_role("combobox", name="责任部门", exact=True)

    def choose(label):
        page.locator(".ant-select-dropdown:visible .ant-select-item-option").filter(
            has_text=re.compile(f"^{re.escape(label)}$")).click()

    titles = page.locator(".ant-select-dropdown:visible .ant-select-tree-title")

    def title(name):
        return titles.filter(has_text=re.compile(f"^{re.escape(name)}$"))

    def expand(name):
        title(name).locator("xpath=ancestor::*[contains(@class,'ant-select-tree-treenode')][1]").locator(
            ".ant-select-tree-switcher_close").click()

    def assert_names():
        expand("注册体系")
        expect(title("国际注册部一组")).to_be_visible()
        names = titles.all_text_contents()
        assert not {"历史人名", "生产基地总经理"}.intersection(names), names
        for name in ["国内注册", "国际注册"]:
            assert name not in names and names.count(name + "部") == 1, names
            assert name + "部一组" in names

    # 历史详情保留原文，业务快捷编辑仍然只能改进度等原有字段。
    page.get_by_text("国内旧问题", exact=True).click()
    expect(dialog.get_by_text("质量部、国内注册", exact=True)).to_be_visible()
    dialog.get_by_text("编辑反馈进度", exact=True).click()
    expect(dialog.get_by_role("textbox", name="进度 I1", exact=True)).to_be_visible()
    expect(dialog.get_by_text("责任部门", exact=True)).to_have_count(0)
    dialog.locator(".ant-modal-close").click()
    expect(dialog).to_have_count(0)

    page.get_by_role("button", name="+ 新增问题").click()
    dialog.get_by_role("combobox", name="类别 新增").click()
    expect(options).to_have_text(["IT", "研发"])
    choose("IT")
    expect(dialog.locator(".ant-select-single")).to_have_text("IT", use_inner_text=True)
    dialog.get_by_role("textbox", name="问题描述 新增").fill("新增注册问题")
    editor = dialog.get_by_role("combobox", name="责任部门 新增")
    editor.click()
    assert_names()
    expand("生产体系")
    expect(title("制剂生产中心")).to_be_visible()
    page.screenshot(path=str(OUT / "issue-department-create.png"), animations="disabled")
    title("制剂生产中心").click()
    expect(dialog.get_by_text("汇宇制药-生产体系-制剂生产中心", exact=True)).to_be_visible()
    page.screenshot(path=str(OUT / "issue-department-paths.png"), animations="disabled")
    title("制剂生产中心").click()
    editor.fill("国际注册")
    expect(title("国内注册部")).to_have_count(0)
    expect(title("国际注册部")).to_be_visible()
    title("国际注册部").click()
    editor.fill("国内注册")
    title("国内注册部").click()
    dialog.get_by_role("textbox", name="问题描述 新增").click()
    assert len(writes) == before
    dialog.get_by_role("button", name=re.compile(r"^新\s*增$")).click()
    expect(dialog).to_have_count(0)
    expect(count).to_have_text("7")
    assert writes[before:] == [{"dataset": "issues", "payload": {
        "cat": "IT", "desc": "新增注册问题", "respDept": "汇宇制药-注册体系-国际注册部、汇宇制药-注册体系-国内注册部"}}]

    department.click()
    assert_names()
    assert "其他科室" in titles.all_text_contents()
    expect(title("生产体系")).to_have_count(0)
    page.screenshot(path=str(OUT / "issue-department-filter.png"), animations="disabled")
    title("国内注册部").click()
    expect(count).to_have_text("4")
    expect(page.get_by_text("国内旧问题", exact=True)).to_be_visible()
    expect(page.get_by_text("相似名称", exact=True)).to_have_count(0)
    title("国际注册部").click()
    expect(count).to_have_text("5")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="清除筛选").click()
    expect(count).to_have_text("7")
    page.wait_for_load_state("networkidle")

    current["context"]["state"] = {"page": "issues", "f": {"idept": ["国际注册", "国际注册部"]}}
    saved = len(state_writes)
    page.reload(wait_until="networkidle")
    expect(count).to_have_text("3")
    expect(page.locator(".filter-field").filter(has=department).locator(".ant-select")).to_have_text("汇宇制药-注册体系-国际注册部", use_inner_text=True)
    assert len(state_writes) == saved
    page.get_by_role("combobox", name="状态", exact=True).click()
    choose("进行中")
    page.keyboard.press("Escape")
    expect(count).to_have_text("1")
    page.wait_for_load_state("networkidle")
    assert state_writes[-1]["f"]["idept"] == ["汇宇制药-注册体系-国际注册部"]

    # 服务端按 IT 类别裁剪的同一批问题，不能补出研发问题中的国际注册选项。
    sample = issue_fixture()
    sample["data"]["meta"]["issueCats"] = ["IT"]
    sample["data"]["issues"] = [row for row in sample["data"]["issues"] if row["cat"] == "IT"]
    ctx = sample["context"]
    ctx["rowKeys"]["issues"] = ctx["rowKeys"]["issues"][:2]
    ctx["rowVersions"]["issues"] = ctx["rowVersions"]["issues"][:2]
    ctx["bootstrap"].update({"role": "IT部", "configuredRole": "IT部", "canManagePermissions": False})
    current.update(sample)
    page.reload(wait_until="networkidle")
    expect(count).to_have_text("2")
    department.click()
    expand("注册体系")
    expect(title("国内注册部")).to_be_visible()
    expect(titles.filter(has_text="国际注册")).to_have_count(0)
    page.keyboard.press("Escape")
    page.get_by_role("button", name="+ 新增问题").click()
    dialog.get_by_role("combobox", name="类别 新增").click()
    expect(options).to_have_text(["IT"])
    choose("IT")
    editor.click()
    # 维护人员可跨部门指派，问题类别与筛选仍受限。
    assert_names()
    expect(title("生产体系")).to_be_visible()
    dialog.locator(".ant-modal-close").click()
    expect(dialog).to_have_count(0)
    assert len(writes) == before + 1


def achievement_checks(page, current, writes):
    start_writes = len(writes)

    def status_option(label, value):
        combo = page.get_by_role("combobox", name=label, exact=True)
        combo.click()
        combo.fill(value)
        page.locator(".ant-select-dropdown:visible .ant-select-item-option").filter(has_text=re.compile(f"^{value}$")).click()
        expect(page.locator(".ant-select-dropdown:visible")).to_have_count(0)

    def grid_edit(dataset, label, value, patch):
        page.goto(BASE + f"#/data/{dataset}", wait_until="networkidle")
        if label.startswith("状态 "):
            status_option(label, value)
        else:
            page.get_by_role("textbox", name=label, exact=True).fill(value)
        page.get_by_role("button", name=re.compile(r"^保\s*存（1处）$")).click()
        expect(page.get_by_text("改动会先攒着，点保存才写入数据库", exact=True)).to_be_visible()
        assert writes[-1]["changes"][0]["patch"] == patch

    def check_progress(running):
        page.goto(BASE + "#/progress", wait_until="networkidle")
        count = 2
        expect(page.get_by_text(f"滞后清单（{count}项）", exact=True)).to_be_visible()
        lag = page.locator(".ant-card").filter(has=page.get_by_text(f"滞后清单（{count}项）", exact=True))
        expect(lag.locator("tbody tr.ant-table-row")).to_have_count(count)
        expect(lag.get_by_text("质量研究", exact=True)).to_have_count(1)
        quality = lag.locator("tbody tr.ant-table-row").filter(has=page.get_by_text("质量研究", exact=True))
        expect(quality.get_by_text("进行中 · 已逾期" if running else "滞后", exact=True)).to_be_visible()
        expect(quality.get_by_text("23", exact=True)).to_be_visible()
        gantt = page.locator('svg[data-chart="gantt"] g[aria-label="P1 质量研究"]')
        expect(gantt.locator('rect[fill-opacity="0.85"]')).to_have_attribute("fill", "#d9534f")
        metric = page.locator(".business-kpis").get_by_role("button", name=re.compile("^滞后"))
        expect(metric.locator(".ant-statistic-content")).to_have_text(re.compile(rf"^{count}\s*项$"))

    def check_overview(overdue, completed="1/2"):
        page.goto(BASE + "#/overview", wait_until="networkidle")
        metric = page.locator(".business-kpis").get_by_role("button", name=re.compile("^滞后"))
        expect(metric.locator(".ant-statistic-content")).to_have_text(re.compile(rf"^{overdue}\s*项$"))
        expect(page.get_by_role("button", name=re.compile("年度KPI完成"))).to_contain_text(completed)

    check_progress(True)
    check_overview(1)
    grid_edit("tasks", "状态 T1", "滞后", {"status": "滞后"})
    check_progress(False)
    check_overview(1)
    page.get_by_role("menuitem", name="项目进度", exact=True).click()
    lag = page.locator(".ant-card").filter(has=page.get_by_text("滞后清单（2项）", exact=True))
    lag.get_by_role("columnheader", name="达成情况", exact=True).click()
    lag.locator("tbody tr.ant-table-row").filter(has=page.get_by_text("质量研究", exact=True)).dblclick()
    form = page.get_by_role("dialog", name="编辑年度目标进度", exact=True)
    expect(form.get_by_text(re.compile("必须填写实际完成日期"))).to_be_visible()
    before_invalid = len(writes)
    for status in ("已完成", "滞后完成"):
        status_option("状态 P1|质量研究", status)
        form.get_by_role("button", name=re.compile(r"保\s*存")).click()
        expect(form.get_by_text("选择已完成或滞后完成时，必须填写有效的实际完成日期。", exact=True)).to_be_visible()
        assert len(writes) == before_invalid, "缺少完成日期不得发送请求"
    status_option("状态 P1|质量研究", "进行中")
    form.get_by_role("button", name=re.compile(r"保\s*存")).click()
    expect(form).not_to_be_visible()
    assert writes[-1]["changes"][0] == {"dataset": "goals", "rowKey": "P1|质量研究", "version": 4, "patch": {"status": "进行中"}}
    check_progress(True)
    page.screenshot(path=str(OUT / "goal-own-running.png"), full_page=True, animations="disabled")
    page.locator('svg[data-chart="gantt"] g[aria-label="P1 质量研究"]').click()
    detail = page.get_by_role("dialog", name="项目详情 · P1", exact=True)
    table = detail.locator("table").filter(has=page.get_by_role("columnheader", name="情况", exact=True))
    table.get_by_role("columnheader", name="情况", exact=True).click()
    expect(table.locator("tbody tr.ant-table-row .business-tag")).to_have_text(["滞后完成", "进行中 · 已逾期"])
    table.get_by_role("columnheader", name="情况", exact=True).click()
    expect(table.locator("tbody tr.ant-table-row .business-tag")).to_have_text(["进行中 · 已逾期", "滞后完成"])
    table.locator("tbody tr.ant-table-row").first.dblclick()
    expect(detail).not_to_be_visible()  # 等详情弹窗退场，避免焦点切换关闭新表单的下拉框。
    form = page.get_by_role("dialog", name="编辑年度目标进度", exact=True)
    expect(form.get_by_role("combobox", name="状态 P1|质量研究", exact=True)).to_be_visible()
    status_option("状态 P1|质量研究", "滞后")
    form.get_by_role("button", name=re.compile(r"保\s*存")).click()
    expect(form).not_to_be_visible()
    assert writes[-1]["changes"][0] == {"dataset": "goals", "rowKey": "P1|质量研究", "version": 5, "patch": {"status": "滞后"}}
    page.get_by_role("dialog").last.locator(".ant-modal-close").click()
    check_progress(False)
    grid_edit("tasks", "状态 T1", "进行中", {"status": "进行中"})
    check_progress(True)
    check_overview(1)
    assert current["data"]["goals"][1]["status"] == "滞后", "派生状态不得回写底单"
    page.get_by_role("menuitem", name="项目进度", exact=True).click()
    page.reload(wait_until="networkidle")
    expect(page.get_by_text("滞后清单（2项）", exact=True)).to_be_visible()
    achievement = page.locator(".ant-card").filter(has=page.get_by_text("年度目标达成明细", exact=True))
    achievement.get_by_text("质量研究", exact=True).click()
    drill = page.get_by_role("dialog").last
    expect(drill.locator(".drill-summary")).to_contain_text("进行中 1")
    expect(drill.locator(".drill-summary")).to_contain_text("已逾期 1")
    expect(drill.locator("tbody tr.ant-table-row .business-tag")).to_have_text(["进行中 · 已逾期"])
    drill.locator(".ant-modal-close").click()
    page.screenshot(path=str(OUT / "task-running-refreshed.png"), full_page=True, animations="disabled")
    grid_edit("tasks", "完成时间/完成情况 T1", "2026-11-02", {"fin": "2026-11-02"})
    check_progress(False)
    check_overview(1)
    grid_edit("tasks", "完成时间/完成情况 T1", "", {"fin": ""})
    check_progress(True)
    page.locator('svg[data-chart="gantt"] g[aria-label="P1 质量研究"]').click()
    detail = page.get_by_role("dialog", name="项目详情 · P1", exact=True)
    detail.locator("tbody tr.ant-table-row").filter(has=page.get_by_text("质量研究", exact=True)).dblclick()
    form = page.get_by_role("dialog", name="编辑年度目标进度", exact=True)
    form.get_by_role("textbox", name="实际完成 P1|质量研究", exact=True).fill("2026-11-03")
    form.get_by_role("button", name=re.compile(r"保\s*存")).click()
    expect(form).not_to_be_visible()
    assert writes[-1]["changes"][0] == {"dataset": "goals", "rowKey": "P1|质量研究", "version": 6,
                                      "patch": {"fin": "2026-11-03", "ontime": "逾期"}}
    page.get_by_role("dialog").last.locator(".ant-modal-close").click()
    check_overview(0, "2/2")
    page.get_by_role("menuitem", name="项目进度", exact=True).click()
    expect(page.get_by_text("滞后清单（2项）", exact=True)).to_be_visible()
    lag = page.locator(".ant-card").filter(has=page.get_by_text("滞后清单（2项）", exact=True))
    expect(lag.locator("tbody tr.ant-table-row .business-tag-warn").filter(has_text="滞后完成")).to_have_count(2)
    assert current["data"]["tasks"][0]["status"] == "进行中"
    page.screenshot(path=str(OUT / "completed-with-running-task.png"), full_page=True, animations="disabled")
    # 从用户报告的总览 M4 进入详情，取消已完成目标并保留原完成日。
    page.goto(BASE + "#/overview", wait_until="networkidle")
    page.get_by_role("img", name="里程碑分布", exact=True).get_by_role("button", name="M4：1", exact=True).click()
    drill = page.get_by_role("dialog", name="里程碑 4", exact=True)
    drill.get_by_text("质量研究", exact=True).click()
    detail = page.get_by_role("dialog", name="项目详情 · P1", exact=True)
    detail.locator("tbody tr.ant-table-row").filter(has=page.get_by_text("质量研究", exact=True)).dblclick()
    form = page.get_by_role("dialog", name="编辑年度目标进度", exact=True)
    status_option("状态 P1|质量研究", "已取消")
    form.get_by_role("button", name=re.compile(r"保\s*存")).click()
    expect(form).not_to_be_visible()
    assert writes[-1]["changes"][0] == {"dataset": "goals", "rowKey": "P1|质量研究", "version": 7, "patch": {"status": "已取消"}}
    cancelled = detail.locator("tbody tr.ant-table-row").filter(has=page.get_by_text("质量研究", exact=True))
    expect(cancelled.locator(".business-tag")).to_have_text("已取消")
    expect(cancelled).to_contain_text("2026-11-03")
    page.screenshot(path=str(OUT / "m4-cancelled-detail.png"), full_page=True, animations="disabled")
    detail.locator(".ant-modal-close").click()
    check_overview(0, "1/1")
    page.get_by_role("img", name="里程碑分布", exact=True).get_by_role("button", name="M4：1", exact=True).click()
    drill = page.get_by_role("dialog", name="里程碑 4", exact=True)
    expect(drill.locator(".drill-summary")).to_contain_text("已取消 1")
    expect(drill.locator(".drill-summary")).to_contain_text("未完成 0")
    drill.locator(".ant-modal-close").click()
    grid_edit("goals", "状态 P1|申报", "已取消", {"status": "已取消"})
    check_overview(0, "0/0")
    expect(page.get_by_role("button", name=re.compile("年度绩效得分"))).to_contain_text("满分基准 60")
    page.get_by_role("menuitem", name="项目进度", exact=True).click()
    expect(page.get_by_text("滞后清单（0项）", exact=True)).to_be_visible()
    expect(page.locator('svg[data-chart="gantt"] g[aria-label="P1 质量研究"] rect[fill-opacity="0.85"]')).to_have_attribute("fill", "#9bb0c4")
    page.screenshot(path=str(OUT / "all-goals-cancelled.png"), full_page=True, animations="disabled")
    # 同批恢复执行并清空完成日，保留任务进行中及旧逾期字段，验证刷新后的双维度。
    page.goto(BASE + "#/data/goals", wait_until="networkidle")
    status_option("状态 P1|质量研究", "进行中")
    page.get_by_role("textbox", name="实际完成 P1|质量研究", exact=True).fill("")
    page.get_by_role("button", name=re.compile(r"^保\s*存（2处）$")).click()
    expect(page.get_by_text("改动会先攒着，点保存才写入数据库", exact=True)).to_be_visible()
    assert writes[-1]["changes"][0] == {"dataset": "goals", "rowKey": "P1|质量研究", "version": 8, "patch": {"status": "进行中", "fin": ""}}
    check_overview(1, "0/1")
    page.reload(wait_until="networkidle")
    page.get_by_role("img", name="里程碑分布", exact=True).get_by_role("button", name="M4：1", exact=True).click()
    drill = page.get_by_role("dialog", name="里程碑 4", exact=True)
    expect(drill.locator("tbody tr.ant-table-row .business-tag")).to_have_text(["进行中 · 已逾期"])
    expect(drill.locator(".drill-summary")).to_contain_text("进行中 1；已逾期 1")
    page.screenshot(path=str(OUT / "m4-running-overdue.png"), full_page=True, animations="disabled")
    assert len(writes) - start_writes == 10, "只允许十次用户显式编辑，无派生状态回写"


def current_date_checks(page, current, writes):
    before_writes = len(writes)
    goal = current["data"]["goals"][1]
    for finance in ("2026-09", "2026-12"):
        current["context"]["defaultMonth"] = finance
        current["context"]["financeAsOf"] = finance
        page.goto(BASE + "#/overview", wait_until="networkidle")
        page.get_by_role("img", name="里程碑分布", exact=True).get_by_role("button", name="M4：1", exact=True).click()
        modal = page.get_by_role("dialog", name="里程碑 4", exact=True)
        expect(modal.get_by_text("进行中 · 已逾期", exact=True)).to_be_visible()
        expect(modal.locator(".drill-summary")).to_contain_text("进行中 1；已逾期 1")
        page.wait_for_function("""() => { const el = document.querySelector('.ant-modal');
            return el && getComputedStyle(el).opacity === '1' && getComputedStyle(el).transform === 'none'; }""")
        page.screenshot(path=str(OUT / f"current-date-m4-{finance}.png"), full_page=True, animations="disabled")
        modal.locator("tbody tr.ant-table-row").first.click()
        detail = page.get_by_role("dialog", name="项目详情 · P1", exact=True)
        expect(detail.get_by_text("进行中 · 已逾期", exact=True)).to_be_visible()
        page.goto(BASE + "#/progress", wait_until="networkidle")
        page.evaluate("window.scrollTo(0, 0)")
        expect(page.get_by_text("滞后清单（2项）", exact=True)).to_be_visible()
        lag = page.locator(".ant-card").filter(has=page.get_by_text("滞后清单（2项）", exact=True))
        quality = lag.locator("tbody tr.ant-table-row").filter(has=page.get_by_text("质量研究", exact=True))
        expect(quality.get_by_text("23", exact=True)).to_be_visible()
        page.screenshot(path=str(OUT / f"current-date-progress-{finance}.png"), full_page=True, animations="disabled")
    goal["planLast"] = "2026-11-23"
    page.reload(wait_until="networkidle")
    expect(page.get_by_text("滞后清单（1项）", exact=True)).to_be_visible()
    gantt = page.locator('svg[data-chart="gantt"] g[aria-label="P1 质量研究"]')
    expect(gantt.locator('rect[fill-opacity="0.85"]')).not_to_have_attribute("fill", "#d9534f")
    page.clock.set_fixed_time(datetime(2026, 11, 23, 16, tzinfo=timezone.utc))
    page.reload(wait_until="networkidle")
    expect(page.get_by_text("滞后清单（2项）", exact=True)).to_be_visible()
    expect(gantt.locator('rect[fill-opacity="0.85"]')).to_have_attribute("fill", "#d9534f")
    assert len(writes) == before_writes, "日期或财务月变化不得写回业务数据"
    goal["planLast"] = "2026-10-31"
    current["context"]["defaultMonth"] = current["context"]["financeAsOf"] = "2026-09"
    page.clock.set_fixed_time(datetime(2026, 11, 23, 4, tzinfo=timezone.utc))
    page.goto(BASE + "#/overview", wait_until="networkidle")


def main():
    console_errors = []
    OUT.mkdir(parents=True, exist_ok=True)
    current, writes, logs, state_writes, errors, unexpected = fixture(), [], [], [], [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, timezone_id="America/Los_Angeles")
        page.clock.set_fixed_time(datetime(2026, 11, 23, 4, tzinfo=timezone.utc))
        page.set_default_timeout(20000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)

        def api(route):
            request = route.request
            path = request.url.split("/api/", 1)[1].split("?", 1)[0]
            if path == "bootstrap":
                route.fulfill(json=current["context"]["bootstrap"])
            elif path == "ui-context":
                for row in current["data"]["achieve"]:
                    row["planN"] = sum(goal.get("inKpi") == "是" and goal.get("status") != "已取消"
                                       and goal.get("goal") == row["goal"] and goal.get("big") == row["big"]
                                       for goal in current["data"]["goals"])
                route.fulfill(json=current)
            elif path == "ai/analysis":
                route.fulfill(json={})
            elif path == "alerts":
                route.fulfill(json={"alerts": [], "counts": {}})
            elif path == "user-state":
                state_writes.append(request.post_data_json["state"])
                current["context"]["state"] = request.post_data_json["state"]
                route.fulfill(json={"status": "saved"})
            elif path == "log":
                logs.extend(request.post_data_json["entries"])
                route.fulfill(json={"saved": len(request.post_data_json["entries"])})
            elif path == "rows" and request.method == "POST":
                body = request.post_data_json
                writes.append(body)
                current["data"]["issues"].append(body["payload"])
                current["context"]["rowKeys"]["issues"].append("I7")
                current["context"]["rowVersions"]["issues"].append(1)
                route.fulfill(json={"rowKey": "I7"})
            elif path == "edits":
                body = request.post_data_json
                writes.append(body)
                for change in body["changes"]:
                    dataset = change["dataset"]
                    at = current["context"]["rowKeys"][dataset].index(change["rowKey"])
                    assert change["version"] == current["context"]["rowVersions"][dataset][at]
                    current["data"][dataset][at].update(change["patch"])
                    current["context"]["rowVersions"][dataset][at] += 1
                    current["context"]["datasetTokens"][dataset] = "changed"
                route.fulfill(json={"ok": True})
            elif path.endswith("/history"):
                route.fulfill(json={"items": [{"id": 1, "actor": "合成历史操作人", "createdAt": "2026-11-06T09:00:00", "before": {"progressPct": 0}, "after": {"progressPct": 20}}], "page": 1, "total": 1, "pageSize": 50})
            else:
                unexpected.append((request.method, path))
                route.fulfill(status=500, json={"detail": "合成测试未配置此接口"})

        page.route("http://127.0.0.1:5196/api/**", api)
        try:
            page.goto(BASE + "#/overview", wait_until="networkidle", timeout=90000)
            expect(page.get_by_role("button", name=re.compile("年度KPI完成"))).to_contain_text("1/2")
            assert writes == [] and logs == [] and state_writes == []
            current_date_checks(page, current, writes)
            page.get_by_role("button", name=re.compile("年度KPI完成")).click()
            dialog = page.get_by_role("dialog").last
            dialog.locator("tbody tr.ant-table-row").first.dblclick()
            form = page.get_by_role("dialog").last
            form.get_by_role("textbox", name="实际完成 P1|申报", exact=True).fill("2026-11-02")
            form.get_by_role("button", name=re.compile("保\\s*存")).click()
            expect(page.get_by_text("2026-11-02", exact=True)).to_be_visible()
            assert writes[-1]["changes"][0] == {"dataset": "goals", "rowKey": "P1|申报", "version": 4, "patch": {"fin": "2026-11-02"}}
            dialog = page.get_by_role("dialog").last
            dialog.locator("tbody tr.ant-table-row").first.dblclick()
            form = page.get_by_role("dialog").last
            expect(form.get_by_role("textbox", name="实际完成 P1|申报", exact=True)).to_have_value("2026-11-02")
            form.locator(".ant-modal-close").click()
            page.get_by_role("dialog").last.locator(".ant-modal-close").click()
            for route_name, title in [("progress", "项目进度"), ("cost", "成本分析"), ("issues", "问题闭环"), ("risk", "风险预警"), ("staff", "人员效率"), ("engineering", "工程部")]:
                page.get_by_role("menuitem", name=title, exact=True).click()
                expect(page.locator(".board-header").get_by_text(title, exact=True)).to_be_visible()
                for width in (1440, 1280, 768):
                    page.set_viewport_size({"width": width, "height": 1000})
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), f"{route_name}页面整体横向溢出，宽度{width}"
                    page.screenshot(path=str(OUT / f"{route_name}-{width}.png"), full_page=True, animations="disabled")
                page.set_viewport_size({"width": 1440, "height": 1000})
            page.get_by_role("menuitem", name="人员效率", exact=True).click()
            ratio_card = page.locator(".ant-card").filter(has=page.get_by_text("各室项目工作量明细", exact=True))
            ratio_card.get_by_role("button", name=re.compile("^编\\s*辑$")).click()
            form = page.get_by_role("dialog").last
            form.get_by_role("textbox", name="项目总人数 F1", exact=True).fill("4")
            form.get_by_role("button", name=re.compile("保\\s*存")).click()
            expect(form).not_to_be_visible()
            assert writes[-1]["changes"][0]["patch"] == {"projectTotal": 4}, "不得自动相加覆盖手填总人数"
            page.get_by_role("menuitem", name=re.compile("IT项目$")).click()
            page.get_by_role("menuitem", name="IT项目总览", exact=True).click()
            page.get_by_role("combobox", name="总览区域").click()
            page.get_by_text("内江", exact=True).last.click()
            expect(page.get_by_text("当前区域全部 1 个项目：正常 0、暂停 1、终止 0。主指标与图表仅统计正常状态项目。", exact=True)).to_be_visible()
            assert "成都合成IT项目" not in page.locator("main").inner_text()
            page.get_by_role("menuitem", name="IT工程", exact=True).click()
            page.get_by_role("combobox", name="工程基地").click()
            page.get_by_text("成都", exact=True).last.click()
            expect(page.get_by_role("textbox", name="当月完成 IT1", exact=True)).to_be_visible()
            expect(page.get_by_role("textbox", name="整体进度(%) IT2", exact=True)).to_have_count(0)
            page.get_by_role("button", name="修改历史", exact=True).click()
            expect(page.get_by_text(re.compile("合成历史操作人"))).to_be_visible()
            page.get_by_role("dialog").last.locator(".ant-modal-close").click()
            page.get_by_role("menuitem", name="IT项目总览", exact=True).click()
            expect(page.get_by_text("当前区域全部 1 个项目：正常 0、暂停 1、终止 0。主指标与图表仅统计正常状态项目。", exact=True)).to_be_visible()
            page.wait_for_load_state("networkidle")
            assert errors == [], errors
            assert unexpected == [], unexpected
            assert all(entry["who"] == "合成用户" for entry in logs)
            assert current["context"]["state"]["f"]["itView"] == "overview"
            achievement_checks(page, current, writes)
            issue_department_checks(page, current, writes, state_writes)
            assert errors == [] and unexpected == [], (errors, unexpected)
            report = {"checks": ["核心六页与工程页三种宽度", "完成目标下钻", "弹窗显式保存", "稳定版本", "下钻刷新后继续编辑", "手填项目总人数", "IT区域与工程筛选独立", "IT只读历史", "个人状态映射", "年度目标状态单独修改", "进度任务状态单独修改", "目标与详情按派生状态排序后编辑", "任务完成后恢复滞后", "刷新重进和下钻统计", "完成日期优先于进行中任务", "无派生状态回写", "进行中与逾期并列", "完成缺日期不保存", "M4详情取消及统计退出", "取消恢复与全取消边界", "财务月前后独立于逾期", "M4详情与进度逾期23天一致", "北京时间今天及次日边界", "日期变化不写业务数据", "钉钉部门逐级展开、搜索及多选", "完整路径保存及可见问题筛选", "历史人名与岗位不进入候选", "简称筛选及个人条件", "历史详情及快捷编辑权限"],
                      "business_writes_to_synthetic_handler": len(writes), "state_writes": len(state_writes), "unexpected_requests": unexpected, "page_errors": errors}
            (OUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Ant Design business browser checks: PASS")
            print(json.dumps(report, ensure_ascii=False))
        except Exception:
            page.screenshot(path=str(OUT / "failure.png"), full_page=True, animations="disabled")
            print(page.get_by_role("menu", name="业务导航").aria_snapshot())
            print(json.dumps({"page_errors": errors, "console_errors": console_errors, "unexpected": unexpected}, ensure_ascii=False))
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main()
