# -*- coding: utf-8 -*-
"""驾驶舱「编辑 → 保存 → 回读」端到端测试。

打真实 FastAPI 路由 + 真实 MySQL，但整轮跑在**一个不提交的事务**里，
结束时 ROLLBACK：库里不留任何痕迹（末尾会用一条全新连接复核）。

跑法：python e2e_edit.py
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

# scripts/ 的上一级就是 board/
BOARD = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, BOARD)

import config

# 关掉鉴权 → 本地开发身份（全权限、scope=all），不打钉钉/宜搭。
config.BOARD_AUTH_ENABLED = False

from db import engine                                   # noqa: E402
from data.payload import build_board_payload            # noqa: E402


# ---------------------------------------------------------------- 事务沙箱
class _ConnProxy:
    """同一条连接反复借出；commit/close/rollback 全部吞掉，最后统一回滚。"""

    def __init__(self, real):
        self._real = real

    def cursor(self, *a, **k):
        return self._real.cursor(*a, **k)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


import pymysql                                          # noqa: E402
from pymysql.cursors import DictCursor                  # noqa: E402

REAL = pymysql.connect(
    host=config.MYSQL["host"], port=config.MYSQL["port"], user=config.MYSQL["user"],
    password=config.MYSQL["password"], database=config.MYSQL["db"],
    charset="utf8mb4", cursorclass=DictCursor, autocommit=False,
)
PROXY = _ConnProxy(REAL)
engine.get_conn = lambda: PROXY

from fastapi.testclient import TestClient                # noqa: E402
from api.main import app                                 # noqa: E402

CLIENT = TestClient(app)


# ---------------------------------------------------------------- 断言框架
RESULTS: list[dict] = []


def check(case: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append({"case": case, "ok": bool(ok), "detail": detail})
    print(("  PASS  " if ok else "  FAIL  ") + case + (("  | " + detail) if detail else ""))
    return bool(ok)


def payload_all() -> dict:
    """页面加载时服务端算出的那份 payload（同一个函数，同一条路径）。"""
    return build_board_payload("all", None, None)


def row_of(pl: dict, dataset: str, row_key: str) -> dict | None:
    keys = pl["rowKeys"].get(dataset) or []
    if row_key not in keys:
        return None
    return (pl["data"].get(dataset) or [])[keys.index(row_key)]


def post_edit(dataset: str, row_key: str, patch, version=None):
    body = {"dataset": dataset, "rowKey": row_key, "patch": patch}
    if version is not None:
        body["version"] = version
    return CLIENT.post("/api/edits", json={"changes": [body]})


def roundtrip(case: str, dataset: str, row_key: str, patch: dict, version=None) -> None:
    """写一次 → 用页面的取数路径回读 → 逐字段比对。"""
    resp = post_edit(dataset, row_key, patch, version)
    if resp.status_code != 200:
        check(case, False, f"HTTP {resp.status_code} {resp.text[:160]}")
        return
    row = row_of(payload_all(), dataset, row_key)
    if row is None:
        check(case, False, "回读时这一行不在 payload 里")
        return
    bad = {k: (v, row.get(k)) for k, v in patch.items() if row.get(k) != v}
    check(case, not bad, "" if not bad else "写入≠回读 " + json.dumps(bad, ensure_ascii=False))


def snapshot(dataset: str, row_key: str) -> dict:
    row = row_of(payload_all(), dataset, row_key)
    return dict(row) if row else {}


def restore(dataset: str, row_key: str, before: dict, fields) -> None:
    """把测试改过的字段按原值写回（本轮整体还要 ROLLBACK，这里只是让后续用例干净）。"""
    patch = {f: before.get(f) for f in fields}
    post_edit(dataset, row_key, patch)


def section(title: str) -> None:
    print("\n" + "=" * 78 + "\n" + title + "\n" + "=" * 78)


# ---------------------------------------------------------------- 用例
def main() -> None:
    pl0 = payload_all()
    print(f"可见行数：projects={len(pl0['data']['projects'])} goals={len(pl0['data']['goals'])} "
          f"issues={len(pl0['data']['issues'])} risks={len(pl0['data']['risks'])}")

    # ---- 1. 年度目标（用户报的那一条） ----
    section("1. goals 年度目标进度")
    GK = "HY-2003-A|完成工艺验证(原料药)"
    g0 = snapshot("goals", GK)
    check("1.0 目标行可见", bool(g0), f"row_key={GK}")

    roundtrip("1.1 改 实际完成日 + 状态 + 按期（用户的原始操作）", "goals", GK,
              {"fin": "2026-09-13", "status": "滞后完成", "ontime": "逾期"})
    roundtrip("1.2 改 计划完成日（基线）", "goals", GK, {"planLast": "2026-07-31"})
    roundtrip("1.3 清空实际完成日 → null", "goals", GK, {"fin": None, "ontime": "", "status": "进行中"})
    roundtrip("1.4 再填回实际完成日", "goals", GK,
              {"fin": "2026-09-13", "ontime": "逾期", "status": "滞后完成"})
    roundtrip("1.5 同一行连改两次（第二次不带 version）", "goals", GK, {"status": "已完成"})

    # 表单里四个字段一次性提交（saveGoal 的真实形状）
    roundtrip("1.6 saveGoal 的完整 patch 一次提交", "goals", GK,
              {"planLast": "2026-06-30", "fin": "2026-08-20", "status": "滞后完成", "ontime": "逾期"})

    r = post_edit("goals", GK, {"goal": "换个目标名"})
    check("1.7 写主键 goal 被拒（建成之后不可改）", r.status_code == 422, f"HTTP {r.status_code} {r.text[:90]}")
    r = post_edit("goals", GK, {"code": "XX-001"})
    check("1.8 写主键 code 被拒", r.status_code == 422, f"HTTP {r.status_code} {r.text[:90]}")

    # 混合批次：一条合法 + 一条非法 → 整批必须都不落库
    before = snapshot("goals", GK)
    r = CLIENT.post("/api/edits", json={"changes": [
        {"dataset": "goals", "rowKey": GK, "patch": {"status": "滞后完成"}},   # 这条本身合法
        {"dataset": "goals", "rowKey": GK, "patch": {"nonsense": "非法字段"}},
    ]})
    after = snapshot("goals", GK)
    check("1.9 一批里有非法字段 → 整批回滚，合法那条也不写入",
          r.status_code == 422 and after.get("status") == before.get("status"),
          f"HTTP {r.status_code} status={after.get('status')!r}")

    restore("goals", GK, g0, ("planLast", "fin", "status", "ontime"))
    check("1.10 还原成功", snapshot("goals", GK).get("fin") == g0.get("fin"))

    # ---- 2. 项目信息 ----
    section("2. projects 项目信息")
    PK = pl0["rowKeys"]["projects"][0]
    p0 = snapshot("projects", PK)
    print(f"  取样项目：{PK} / {p0.get('name')}")

    # saveProject() 会一次性提交 PROJ_FIELDS 22 项 + 4 个重算字段
    proj_patch = {
        "name": p0.get("name"), "big": "原料药", "sub": "原料药", "dept": p0.get("dept"),
        # 枚举列锁了值域，用例得用真的选项——编一个「小试阶段」出来，测的就不是写入链路了。
        "owner": p0.get("owner"), "stage": "实验室研究", "mkt": "中国、欧洲", "spec": "10mg",
        "batch": "100kg", "shop": "301车间", "start": "2026-03-01", "dur": 18,
        "totB": 1234.5, "totS": 567.8, "yrB": 88.8, "yrS": 22.2, "pw": 1.25,
        "cat": "抗肿瘤及肿瘤相关", "src": "汇宇",
        "tech": ["甲", "乙"], "qa": ["丙"], "pharm": [],
        "team": ["甲", "乙", "丙"], "teamN": 3, "totR": 46.0, "yrBelong": "项目年度预算",
    }
    roundtrip("2.1 saveProject 全字段一次提交（26 项）", "projects", PK, proj_patch)

    roundtrip("2.2 数字字段清空 → null", "projects", PK,
              {"dur": None, "totB": None, "yrB": None, "pw": None})
    roundtrip("2.3 列表字段清空 → []", "projects", PK, {"tech": [], "qa": [], "pharm": [], "team": [], "teamN": 0})
    roundtrip("2.4 文本字段清空 → 空串", "projects", PK, {"mkt": "", "spec": "", "batch": "", "shop": ""})

    r = post_edit("projects", PK, {"code": "HACK-1"})
    check("2.5 改项目 code（主键）被拒", r.status_code == 422, f"HTTP {r.status_code}")
    r = post_edit("projects", PK, {"cr": 99})
    check("2.6 写系统计算字段 cr 被拒", r.status_code == 422, f"HTTP {r.status_code}")

    restore("projects", PK, p0, tuple(proj_patch.keys()))
    check("2.7 还原成功", snapshot("projects", PK).get("totB") == p0.get("totB"))

    # ---- 3. 问题台账 ----
    section("3. issues 问题闭环")
    IK = pl0["rowKeys"]["issues"][0]
    i0 = snapshot("issues", IK)
    roundtrip("3.1 saveIssue 五项一次提交", "issues", IK,
              {"prog": 70, "status": "进行中", "targetYm": "2026-11", "prio": "高", "detail": "本月反馈内容"})
    roundtrip("3.2 进度清空 → null", "issues", IK, {"prog": None})
    roundtrip("3.3 闭环", "issues", IK, {"status": "已闭环", "prog": 100})
    roundtrip("3.4 改挂靠项目 code 为可见项目", "issues", IK, {"code": pl0["data"]["projects"][1]["code"]})
    roundtrip("3.5 挂靠清空（全所级问题）", "issues", IK, {"code": ""})
    r = post_edit("issues", IK, {"code": "NOT-A-PROJECT"})
    check("3.6 挂到不存在的项目被拒", r.status_code == 403, f"HTTP {r.status_code} {r.text[:90]}")
    restore("issues", IK, i0, ("prog", "status", "targetYm", "prio", "detail", "code"))

    # 新增 → 回读 → 再编辑 → 删除
    new_issue = {"cat": "批示事项", "prio": "中", "code": "", "desc": "E2E 测试新增问题",
                 "respDept": "化学药物研究所", "resp": "测试", "raiseYm": "2026-09",
                 "targetYm": "2026-10", "prog": 0, "status": "进行中", "detail": ""}
    r = CLIENT.post("/api/rows", json={"dataset": "issues", "payload": new_issue})
    ok = r.status_code == 200
    nk = r.json().get("rowKey") if ok else None
    check("3.7 新增问题返回 rowKey", ok and bool(nk), f"HTTP {r.status_code} rowKey={nk}")
    if nk:
        pl = payload_all()
        row = row_of(pl, "issues", nk)
        check("3.8 新增行立即可回读", row is not None and row.get("desc") == new_issue["desc"])
        idx = (pl["rowKeys"]["issues"] or []).index(nk) if nk in (pl["rowKeys"]["issues"] or []) else -1
        check("3.9 新增行排在末尾（前端用下标当 key，位置必须对得上）",
              idx == len(pl["rowKeys"]["issues"]) - 1, f"下标 {idx} / 共 {len(pl['rowKeys']['issues'])}")
        roundtrip("3.10 编辑刚新增的行", "issues", nk, {"prog": 50, "detail": "改一次"})
        r = CLIENT.delete(f"/api/rows/issues/{nk}")
        check("3.11 删除新增的问题", r.status_code == 200, f"HTTP {r.status_code} {r.text[:90]}")
        check("3.12 删除后回读不到", row_of(payload_all(), "issues", nk) is None)

    r = CLIENT.delete(f"/api/rows/goals/{GK}")
    check("3.13 年度目标不允许删除", r.status_code == 422, f"HTTP {r.status_code}")

    # ---- 4. 风险 ----
    section("4. risks 风险评估")
    RK = pl0["rowKeys"]["risks"][0]
    k0 = snapshot("risks", RK)
    roundtrip("4.1 saveRisk 八项一次提交", "risks", RK,
              {"type": "进度滞后", "code": pl0["data"]["projects"][0]["code"], "owner": "测试",
               "level": "高", "prob": 80, "impact": 70, "status": "处置中", "desc": "E2E 风险描述"})
    roundtrip("4.2 概率/影响清空 → null", "risks", RK, {"prob": None, "impact": None})
    roundtrip("4.3 等级清空", "risks", RK, {"level": ""})
    restore("risks", RK, k0, ("type", "code", "owner", "level", "prob", "impact", "status", "desc"))

    # ---- 5. 并发保护 ----
    section("5. 行版本号 / 并发覆盖保护")
    pl = payload_all()
    gi = pl["rowKeys"]["goals"].index(GK)
    ver = pl["rowVersions"]["goals"][gi]
    r = post_edit("goals", GK, {"status": "进行中"}, version=ver)
    check("5.1 带正确 version 可写", r.status_code == 200, f"HTTP {r.status_code}")
    r = post_edit("goals", GK, {"status": "滞后"}, version=ver)
    check("5.2 带过期 version 被 409 挡下", r.status_code == 409, f"HTTP {r.status_code}")
    r = post_edit("goals", GK, {"status": "已完成"})
    check("5.3 不带 version 直接覆盖（后写者赢）", r.status_code == 200, f"HTTP {r.status_code}")
    restore("goals", GK, g0, ("planLast", "fin", "status", "ontime"))

    # 页面真的把 rowVersions 发给浏览器了吗
    from api.routes_board import _bridge_payload
    from api.deps import grant_for_principal, principal_from_request

    class _FakeReq:
        headers: dict = {}
        cookies: dict = {}

    principal = principal_from_request(_FakeReq())
    grant = grant_for_principal(principal)
    _data, bridge = _bridge_payload(principal, grant)
    check("5.4 页面下发的 __BRIDGE__ 含 rowVersions（否则并发保护形同虚设）",
          "rowVersions" in bridge, "bridge 键：" + ",".join(sorted(bridge)))

    # ---- 6. 批示 / 日志 / 个人状态 ----
    section("6. 批示 / 操作日志 / 个人状态")
    stored = engine.fetch_shared_state("directives") or []
    base = list(stored) if isinstance(stored, list) else []
    d = {"code": "全部", "txt": "E2E 批示", "by": "测试", "date": "2026-09-18",
         "to": "测试", "fb": "", "fbBy": "", "st": "待落实"}
    r = CLIENT.put("/api/shared/directives", json={"payload": base + [d]})
    check("6.1 下达批示", r.status_code == 200, f"HTTP {r.status_code} {r.text[:90]}")
    got = engine.fetch_shared_state("directives") or []
    check("6.2 批示回读", len(got) == len(base) + 1 and got[-1]["txt"] == "E2E 批示")
    got[-1]["fb"] = "已落实反馈"
    got[-1]["st"] = "已落实"
    r = CLIENT.put("/api/shared/directives", json={"payload": got})
    back = engine.fetch_shared_state("directives") or []
    check("6.3 回填反馈", r.status_code == 200 and back[-1]["fb"] == "已落实反馈", f"HTTP {r.status_code}")
    r = CLIENT.put("/api/shared/directives", json={"payload": base})
    check("6.4 删除已有批示被拒（只许新增/回填）", r.status_code == 409, f"HTTP {r.status_code}")

    r = CLIENT.post("/api/log", json={"entries": [
        {"t": "2026-09-18 12:00:00", "who": "本地开发", "act": "E2E", "det": "日志回写"}]})
    check("6.5 写操作日志", r.status_code == 200, f"HTTP {r.status_code}")
    logs = engine.fetch_action_log("local-development", everyone=True)
    check("6.6 日志回读", any(x.get("act") == "E2E" for x in logs), f"共 {len(logs)} 条")

    r = CLIENT.put("/api/user-state", json={"state": {"page": "issues", "asOf": "2026-09", "f": {"dept": "化学研究四室"}}})
    st = engine.fetch_user_state("local-development") or {}
    check("6.7 个人状态回写", r.status_code == 200 and st.get("page") == "issues", f"{st}")

    # ---- 7. 编辑 → 再渲染时会不会被别的逻辑顶掉 ----
    section("7. 保存后被其它逻辑覆盖的字段")
    # applyMonthly() 会用月度累计支出底单顶掉 projects 的 yrS/totS
    monthly = pl0["data"].get("monthly") or []
    latest = max((str(m.get("ym") or "") for m in monthly), default="")
    victim = next((m for m in monthly if str(m.get("ym")) == latest and m.get("cum") is not None), None)
    if victim:
        vk = str(victim["code"])
        if vk in pl0["rowKeys"]["projects"]:
            v0 = snapshot("projects", vk)
            post_edit("projects", vk, {"yrS": 99999.0})
            saved = snapshot("projects", vk).get("yrS")
            check("7.1 projects.yrS 存进库了", saved == 99999.0, f"库里={saved}")
            check("7.2 但页面 applyMonthly() 会用月度底单顶掉它（仅提示，非失败）",
                  True, f"月度 {latest} cum={victim.get('cum')} 将覆盖 99999.0")
            restore("projects", vk, v0, ("yrS",))

    # ---- 8. 整表导入覆盖 ----
    section("8. 整表导入（replace_dataset）")
    rows = [dict(x) for x in pl0["data"]["risks"]]
    if rows:
        rows[0] = dict(rows[0], desc="E2E 导入覆盖")
        r = CLIENT.put("/api/datasets/risks", json={"rows": rows})
        check("8.1 整表导入 risks", r.status_code == 200, f"HTTP {r.status_code} {r.text[:120]}")
        pl = payload_all()
        check("8.2 导入后行数一致", len(pl["data"]["risks"]) == len(rows),
              f"{len(pl['data']['risks'])} vs {len(rows)}")
        check("8.3 导入内容生效", (pl["data"]["risks"] or [{}])[0].get("desc") == "E2E 导入覆盖")

    # ---- 9. 关键指标台账（KM，14 个专项） ----
    section("9. 关键指标台账 create / update / delete")
    from data import km as kmdef

    code = pl0["data"]["projects"][0]["code"]

    def sample(field, second=False):
        """按字段类型造一个合法取值。"""
        if field.kind == "enum":
            opts = [o for o in field.options if o]
            if not opts:
                return ""
            return opts[-1] if second and len(opts) > 1 else opts[0]
        if field.kind == "date":
            return "2026-10-15" if second else "2026-09-20"
        if field.kind == "month":
            return "2026-11" if second else "2026-10"
        if field.kind == "num":
            return "456" if second else "123"
        if field.kind == "attach":
            return []
        if field.kind == "chain":
            return []
        return ("E2E改后" if second else "E2E值") + field.key

    for module in kmdef.MODULES:
        if not module.enabled:
            continue
        # 卡点字段由服务端从进度链算出来，前端也是 readonly 且不提交，不参与比对。
        fields = [f for f in module.fields
                  if f.key != "code" and f.key != module.chain_gate_field]
        values = {f.key: sample(f) for f in fields}
        r = CLIENT.post(f"/api/km/{module.key}", json={"code": code, "values": values})
        if r.status_code != 200:
            check(f"9.{module.key} 新增", False, f"HTTP {r.status_code} {r.text[:120]}")
            continue
        rk = r.json()["rowKey"]
        got = CLIENT.get(f"/api/km/{module.key}?code={code}").json()
        row = next((x for x in got.get("rows", []) if x.get("rowKey") == rk), None)
        bad = [f.key for f in fields
               if f.kind not in ("attach", "chain") and row is not None
               and str(row.get(f.key) or "") != str(values[f.key] or "")]
        check(f"9.{module.key} 新增→回读（{len(fields)} 字段）", row is not None and not bad,
              "" if not bad else "对不上：" + "、".join(bad))

        upd = {f.key: sample(f, True) for f in fields}
        r = CLIENT.patch(f"/api/km/{module.key}/{rk}", json={"code": code, "values": upd})
        got = CLIENT.get(f"/api/km/{module.key}?code={code}").json()
        row = next((x for x in got.get("rows", []) if x.get("rowKey") == rk), None)
        bad = [f.key for f in fields
               if f.kind not in ("attach", "chain") and row is not None
               and str(row.get(f.key) or "") != str(upd[f.key] or "")]
        check(f"9.{module.key} 修改→回读", r.status_code == 200 and row is not None and not bad,
              f"HTTP {r.status_code} " + ("" if not bad else "对不上：" + "、".join(bad)))

        r = CLIENT.delete(f"/api/km/{module.key}/{rk}")
        got = CLIENT.get(f"/api/km/{module.key}?code={code}").json()
        gone = all(x.get("rowKey") != rk for x in got.get("rows", []))
        check(f"9.{module.key} 删除→消失", r.status_code == 200 and gone, f"HTTP {r.status_code}")

    # ---- 10. 底单详情页新开的四张表 ----
    section("10. 底单详情页：tasks / monthly / people / depts")
    pl = payload_all()

    DK = (pl["rowKeys"].get("depts") or [None])[0]
    d0 = snapshot("depts", DK) if DK else {}
    check("10.1 科室编制行可见且带 rowKey", bool(d0), f"row_key={DK}")
    if DK:
        roundtrip("10.2 depts 改 主任 + 总人数", "depts", DK, {"director": "E2E主任", "n": 99})
        r = post_edit("depts", DK, {"dept": "E2E改主键"})
        check("10.3 depts 改主键 dept 被拒", r.status_code == 422, f"HTTP {r.status_code} {r.text[:90]}")
        restore("depts", DK, d0, ("director", "n"))

    PPK = (pl["rowKeys"].get("people") or [None])[0]
    pp0 = snapshot("people", PPK) if PPK else {}
    if PPK:
        roundtrip("10.4 people 改 岗位 + 工号", "people", PPK, {"pos": "E2E岗位", "no": "E2E9999"})
        restore("people", PPK, pp0, ("pos", "no"))

    TK = (pl["rowKeys"].get("tasks") or [None])[0]
    t0 = snapshot("tasks", TK) if TK else {}
    if TK:
        roundtrip("10.5 tasks 改 工作内容 + 状态 + 推迟原因", "tasks", TK,
                  {"work": "E2E工作内容", "status": "进行中", "reason": "E2E原因"})
        r = post_edit("tasks", TK, {"ms": 3, "notAField": 1})
        check("10.6 tasks 写非白名单字段被拒", r.status_code == 422, f"HTTP {r.status_code} {r.text[:90]}")
        restore("tasks", TK, t0, ("work", "status", "reason"))

    r = post_edit("achieve", "#0", {"planN": 1})
    check("10.7 achieve 仍然整表不可写（全部现算）", r.status_code == 422,
          f"HTTP {r.status_code} {r.text[:90]}")

    # 月度投入是钱：改一格必须带着项目的年度支出一起动，否则成本页和月度明细对不上。
    MK = (pl["rowKeys"].get("monthly") or [None])[0]
    m0 = snapshot("monthly", MK) if MK else {}
    if MK:
        code = str(m0.get("code") or "")
        before_amt = float(m0.get("amt") or 0)
        proj_before = next((p for p in pl["data"]["projects"] if p.get("code") == code), None)
        yr_before = None if proj_before is None else proj_before.get("yrS")

        roundtrip("10.8 monthly 改 本月投入", "monthly", MK, {"amt": round(before_amt + 100, 2)})
        r = post_edit("monthly", MK, {"ym": "2099-01"})
        check("10.9 monthly 改主键 ym 被拒", r.status_code == 422, f"HTTP {r.status_code} {r.text[:90]}")

        pl2 = payload_all()
        proj_after = next((p for p in pl2["data"]["projects"] if p.get("code") == code), None)
        yr_after = None if proj_after is None else proj_after.get("yrS")
        if yr_before is None or yr_after is None:
            check("10.10 改月度投入 → 项目年度支出跟着重算", False,
                  f"项目 {code} 不在可见集合里，比不了")
        else:
            moved = round(float(yr_after) - float(yr_before), 2)
            check("10.10 改月度投入 → 项目年度支出跟着重算 +100", abs(moved - 100) < 0.05,
                  f"{code} 年度支出 {yr_before} → {yr_after}（差 {moved}）")
        restore("monthly", MK, m0, ("amt",))

    # 写侧的可见范围：rowKeys 是 _check_row_visible 唯一的依据，
    # depts / people 上没有项目号，漏裁一刀就是「看不见却改得动」。
    scoped_dept = next((str(p.get("dept") or "").split("、")[0]
                        for p in pl["data"]["projects"] if p.get("dept")), "")
    if scoped_dept:
        narrow = build_board_payload("dept", scoped_dept, None)
        all_people = set(pl["rowKeys"].get("people") or [])
        my_people = set(narrow["rowKeys"].get("people") or [])
        all_depts = set(pl["rowKeys"].get("depts") or [])
        my_depts = set(narrow["rowKeys"].get("depts") or [])
        check("10.11 科室主任的 rowKeys.people 是全所的真子集",
              my_people < all_people,
              f"{scoped_dept}：{len(my_people)} / 全所 {len(all_people)}")
        check("10.12 科室主任的 rowKeys.depts 是全所的真子集",
              my_depts < all_depts,
              f"{scoped_dept}：{len(my_depts)} / 全所 {len(all_depts)}")
        # rowKeys 与 data 必须同序同长，否则回读时行和主键会错位。
        check("10.13 裁剪后 rowKeys 与 data 仍然对齐",
              len(narrow["rowKeys"]["people"]) == len(narrow["data"]["people"])
              and len(narrow["rowKeys"]["depts"]) == len(narrow["data"]["depts"])
              and len(narrow["rowVersions"]["people"]) == len(narrow["rowKeys"]["people"]),
              f"people {len(narrow['rowKeys']['people'])}/{len(narrow['data']['people'])}　"
              f"depts {len(narrow['rowKeys']['depts'])}/{len(narrow['data']['depts'])}")

    # ---- 11. 字段级校验（值的格式） ----
    section("11. 字段级校验：白名单管字段名，这里管值")
    pl = payload_all()
    DK2 = (pl["rowKeys"].get("depts") or [None])[0]
    IK2 = (pl["rowKeys"].get("issues") or [None])[0]
    GK2 = (pl["rowKeys"].get("goals") or [None])[0]
    MK2 = (pl["rowKeys"].get("monthly") or [None])[0]

    bad_cases = [
        ("11.1 本月投入写成一句话", "monthly", MK2, {"amt": "abc"}, "要填数字"),
        ("11.2 本月投入写成布尔", "monthly", MK2, {"amt": True}, "要填数字"),
        ("11.3 完成进度 9999", "issues", IK2, {"prog": 9999}, "不能大于"),
        ("11.4 完成进度 -50", "issues", IK2, {"prog": -50}, "不能小于"),
        ("11.5 科室人数写成字典", "depts", DK2, {"n": {"a": 1}}, "要填数字"),
        ("11.6 科室人数写成小数", "depts", DK2, {"n": 3.5}, "要填整数"),
        ("11.7 实际完成日写成中文", "goals", GK2, {"fin": "随便填"}, "YYYY-MM-DD"),
        ("11.8 实际完成日 2026-13-45", "goals", GK2, {"fin": "2026-13-45"}, "真实存在"),
        ("11.9 目标闭环月写成 2026年9月", "issues", IK2, {"targetYm": "2026年9月"}, "YYYY-MM"),
        ("11.10 问题描述超长", "issues", IK2, {"desc": "x" * 5000}, "不能超过"),
    ]
    for case, dataset, key, patch, hint in bad_cases:
        if not key:
            continue
        before = snapshot(dataset, key)
        r = post_edit(dataset, key, patch)
        after = snapshot(dataset, key)
        field = next(iter(patch))
        untouched = before.get(field) == after.get(field)
        detail = r.json().get("detail", "") if r.status_code != 200 else ""
        check(case, r.status_code == 422 and hint in detail and untouched,
              f"HTTP {r.status_code} {detail[:70]}")

    # 空值必须放行：清空一个格子（撤销完成日、删掉备注）是正常操作。
    if GK2:
        g_before = snapshot("goals", GK2)
        r = post_edit("goals", GK2, {"fin": None})
        check("11.11 清空实际完成日仍然放行", r.status_code == 200, f"HTTP {r.status_code}")
        restore("goals", GK2, g_before, ("fin",))

    # ---- 12. 保存后整份数据一起刷新 ----
    section("12. withPayload：保存后其它页面跟着变")
    if MK2:
        m_before = snapshot("monthly", MK2)
        code = str(m_before.get("code") or "")
        pl_before = payload_all()
        proj_before = next((p for p in pl_before["data"]["projects"] if p.get("code") == code), None)
        yr_before = None if proj_before is None else proj_before.get("yrS")

        r = CLIENT.post("/api/edits", json={
            "changes": [{"dataset": "monthly", "rowKey": MK2,
                         "patch": {"amt": round(float(m_before.get("amt") or 0) + 50, 2)}}],
            "withPayload": True,
        })
        body = r.json() if r.status_code == 200 else {}
        returned = body.get("payload") or {}
        proj_after = next((p for p in (returned.get("data", {}).get("projects") or [])
                           if p.get("code") == code), None)
        yr_after = None if proj_after is None else proj_after.get("yrS")
        check("12.1 保存的响应里直接带回整份重算后的数据",
              bool(returned.get("data") and returned.get("rowKeys") and returned.get("rowVersions")),
              f"HTTP {r.status_code} keys={sorted(returned)}")
        if yr_before is None or yr_after is None:
            check("12.2 响应里的项目年度支出已经是重算后的值", False,
                  f"项目 {code} 不在返回的数据里")
        else:
            moved = round(float(yr_after) - float(yr_before), 2)
            check("12.2 响应里的项目年度支出已经是重算后的值 +50", abs(moved - 50) < 0.05,
                  f"{code} {yr_before} → {yr_after}（差 {moved}）；页面拿这份直接换掉内存即可")
        check("12.3 不要 payload 时就不算，响应里也不带",
              "payload" not in (post_edit("monthly", MK2, {"amt": m_before.get("amt")}).json()))
        restore("monthly", MK2, m_before, ("amt",))

    # ---- 13. 枚举值域：锁上之后存量还得改得动 ----
    section("13. 枚举值域 vs 库里的存量取值")
    from data.datasets import ENUM_RULES, field_error          # noqa: PLC0415

    raw = engine.fetch_dataset_rows_with_keys(
        tuple({key.split(".")[0] for key in ENUM_RULES}))
    offenders = []
    cells = 0
    for key in sorted(ENUM_RULES):
        dataset, field = key.split(".", 1)
        for row_key, row in raw.get(dataset, []):
            cells += 1
            why = field_error(dataset, field, row.get(field))
            if why:
                offenders.append((dataset, field, row_key, row.get(field)))
    # 值域必须罩住全部存量：罩不住的那几行，这一列会被锁死——人去改同一行别的字段
    # 不受影响（patch 只带改动的字段），但这一列自己再也存不回去。
    check(f"13.1 {cells} 个枚举格子全部落在值域内（锁上之后存量都还能存回去）",
          not offenders,
          "" if not offenders else
          f"{len(offenders)} 处在值域外，先跑 scripts/normalize_enums.py --commit："
          + "；".join(f"{d}.{f}[{k}]={v!r}" for d, f, k, v in offenders[:5]))

    # 存量值原样提交必须放行（挑几行真的走一遍 HTTP，证明不是只有纯函数对）
    sample = []
    for key in ("goals.status", "issues.prio", "projects.big", "projects.stage"):
        dataset, field = key.split(".", 1)
        keys_in_scope = set(pl["rowKeys"].get(dataset) or [])
        for row_key, row in raw.get(dataset, []):
            if row_key in keys_in_scope and row.get(field):
                sample.append((dataset, field, row_key, row.get(field)))
                break
    for dataset, field, row_key, value in sample:
        r = post_edit(dataset, field and row_key, {field: value})
        check(f"13.2 {dataset}.{field} 原样回写放行（{value!r}）",
              r.status_code == 200, f"HTTP {r.status_code} {r.text[:80]}")

    r = post_edit("projects", pl["rowKeys"]["projects"][0], {"stage": "发补阶段、随便一个阶段"})
    check("13.3 多选里混进值域外的一项 → 整格拒绝",
          r.status_code == 422 and "不在可选范围内" in r.text,
          f"HTTP {r.status_code} {r.json().get('detail','')[:80]}")

    # ---- 汇总 ----
    section("汇总")
    ok = sum(1 for x in RESULTS if x["ok"])
    print(f"通过 {ok} / {len(RESULTS)}；失败 {len(RESULTS) - ok}")
    for x in RESULTS:
        if not x["ok"]:
            print("  FAIL  " + x["case"] + "  | " + x["detail"])
    with open(Path(__file__).with_name("e2e_results.json"), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)


try:
    main()
except Exception:
    traceback.print_exc()
finally:
    REAL.rollback()
    # 复核：用一条全新连接确认库里没留下任何测试痕迹
    v = pymysql.connect(host=config.MYSQL["host"], port=config.MYSQL["port"], user=config.MYSQL["user"],
                        password=config.MYSQL["password"], database=config.MYSQL["db"],
                        charset="utf8mb4", cursorclass=DictCursor)
    with v.cursor() as cur:
        cur.execute("SELECT COUNT(*) c FROM `board_dataset_rows` WHERE `payload` LIKE %s", ("%E2E%",))
        leak_rows = cur.fetchone()["c"]
        cur.execute("SELECT COUNT(*) c FROM `board_action_log` WHERE `action` = %s", ("E2E",))
        leak_log = cur.fetchone()["c"]
        cur.execute("SELECT COUNT(*) c FROM `board_row_history` WHERE `patch_after` LIKE %s", ("%E2E%",))
        leak_hist = cur.fetchone()["c"]
    v.close()
    REAL.close()
    print(f"\n[回滚复核] 残留：dataset_rows={leak_rows} action_log={leak_log} row_history={leak_hist}"
          f"  {'✔ 干净' if leak_rows == leak_log == leak_hist == 0 else '✘ 有残留，需人工清理'}")
