# -*- coding: utf-8 -*-
"""指标计算层：宜搭规范化数据 → pandas 处理 → 大屏指标表 DataFrame
每张表 = 大屏一个图表的数据（架构设计 3.4 T1 四版块），宜搭大屏数据源直连直接绑定。
口径来源：需求分析 4.2 / 架构设计 7.9（2026-08-19 已确认）
- 成本：使用率 = 累计实际 ÷ 立项总预算；≤120% 无 / 120~150% 低 / >150% 高
- 进度：偏差天数 = 今天 − 目标日期；≤0 无 / ≤30 低 / ≤90 中 / ≤180 高 / >180 阻塞；RAG 无低=绿 中=黄 高阻=红
- 年度：目标数 = 进度目标×7 日期落在该年；完成 = 目标日期已过 且 项目阶段已越过该里程碑
- 人员：人均 = 项目数 ÷ 去重项目成员数；>3 饱和
- 预警：进度≥中 或 成本≥低 → 黄/红；共性滞后（同阶段滞后>30天 ≥3 项目）→ 该阶段全部升级红
"""
from datetime import date, timedelta

import pandas as pd

from db.columns import rename_for_db
from stage_resolution import FORMULATION_STAGE_FIELD, resolve_stage_frame, text as _stage_text

# ---- 阶段顺序（低→高，F1「项目阶段」枚举；变体已含，新增在此追加） ----
STAGE_ORDER = [
    "待启动", "待有客户后启动",
    "处方工艺开发中", "小试处方工艺开发", "小试处方工艺研究", "小试处方工艺开发研究",
    "研发中",
    "完成PV", "已完成PV",
    "申报资料撰写及稳定性考察",
    "注册审评", "专业审评中", "原料药审计",
    "技术转移阶段", "技术转移进行中",
    "已获批",
]
STAGE_IDX = {s: i for i, s in enumerate(STAGE_ORDER)}

# 进度里程碑 → 越过该里程碑所需的最小阶段索引（近似：进入申报资料=前5里程碑完成）
MILESTONE_PASS = {
    "处方工艺": STAGE_IDX["申报资料撰写及稳定性考察"],
    "非临床研究": STAGE_IDX["申报资料撰写及稳定性考察"],
    "临床研究": STAGE_IDX["申报资料撰写及稳定性考察"],
    "工艺验证": STAGE_IDX["申报资料撰写及稳定性考察"],
    "注册申报": STAGE_IDX["申报资料撰写及稳定性考察"],
    "发补回复": STAGE_IDX["注册审评"],
    "产品获批": STAGE_IDX["已获批"],
}
STAGES7 = ["处方工艺", "非临床研究", "临床研究", "工艺验证", "注册申报", "发补回复", "产品获批"]
MILESTONE_SOURCE_SUFFIX = {
    "处方工艺": "处方工艺",
    "非临床研究": "非临床研究",
    "临床研究": "临床研究/BE",
    "工艺验证": "工艺验证",
    "注册申报": "中国注册申报",
    "发补回复": "中国发补回复",
    "产品获批": "中国产品获批",
}
YEARLY_BUDGET = {2026: "年度预算-2026", 2027: "年度预算-2027",
                 2028: "年度预算-2028", 2029: "年度预算-2029"}
# F1 当前以三类专业人员维护项目成员；同一人跨角色仅按一人计算。
PERSONNEL_FIELDS = ("工艺/合成/发酵人员", "质量人员", "其他/药理人员")
# Older offline extracts used shortened labels.  Keep them as read-only
# aliases so historical snapshots/tests remain usable without merging the
# three business roles into one field.
PERSONNEL_FIELD_ALIASES = {
    "工艺/合成/发酵人员": ("工艺/合成/发酵人员", "工艺人员"),
    "质量人员": ("质量人员",),
    "其他/药理人员": ("其他/药理人员", "药理人员"),
}

TODAY = date.today()

_EMPTY = lambda cols: pd.DataFrame(columns=cols)  # noqa: E731


def _valid_project_frame(f1):
    """Keep only F1 rows with a usable project code for derived metrics.

    Project code is the identity of every project-level dashboard row and is
    therefore a database-required value.  YiDa can still contain an
    unfinished F1 row while it is being filled in; that row is retained by
    the source row count/quality diagnostics, but must not become a derived
    metric record with a null primary key.
    """
    if f1 is None:
        return pd.DataFrame()
    if f1.empty or "项目代码" not in f1.columns:
        return f1.copy()
    codes = f1["项目代码"].fillna("").astype(str).str.strip()
    return f1.loc[codes.ne("")].copy()


def _dev_risk(dev_days):
    """偏差天数 → 风险等级（口径 7.9）"""
    if dev_days is None or dev_days <= 0:
        return "无"
    if dev_days <= 30:
        return "低"
    if dev_days <= 90:
        return "中"
    if dev_days <= 180:
        return "高"
    return "阻塞"


def _rag(level):
    return {"无": "绿", "低": "绿", "中": "黄", "高": "红", "阻塞": "红"}.get(level, "绿")


def _person_names(value):
    """单个人员字段转成员名称，兼容空值和 pandas 缺失值。"""
    if value is None:
        return ()
    try:
        if bool(pd.isna(value)):
            return ()
    except (TypeError, ValueError):
        return ()
    return tuple(name.strip() for name in str(value).split("、") if name.strip())


def _project_people(row):
    """按工艺、质量、药理顺序合并项目成员，并保留首次出现顺序。"""
    people = []
    seen = set()
    for field in PERSONNEL_FIELDS:
        for alias in PERSONNEL_FIELD_ALIASES.get(field, (field,)):
            for name in _person_names(row.get(alias)):
                if name not in seen:
                    seen.add(name)
                    people.append(name)
    return tuple(people)


def _department_leaf(department):
    """宜搭部门全路径转末级科室，兼容多选部门的“、”分隔值。"""
    if not isinstance(department, str):
        return None
    leaves = []
    for name in department.split("、"):
        leaf = name.rsplit("-", 1)[-1].strip()
        if leaf:
            leaves.append(leaf)
    return "、".join(leaves) if leaves else None


def _passed_count(stage):
    """项目当前阶段已越过的里程碑数（S 曲线实际点用）"""
    cur = STAGE_IDX.get(str(stage or ""))
    if cur is None:
        return 0
    return sum(1 for s in STAGES7 if cur > MILESTONE_PASS[s])


def _plan_date(r, s):
    """将宜搭里程碑日期统一为 ``date``，供偏差天数计算使用。"""
    v = r.get(f"总体进度目标时间-{MILESTONE_SOURCE_SUFFIX[s]}")
    # Kept only for old offline fixtures. Live F1 uses the "目标时间" labels.
    if v is None:
        v = r.get(f"总体进度目标-{s}")
    if v is None:
        return None
    try:
        parsed = pd.to_datetime(v, errors="coerce")
    except (TypeError, ValueError, OverflowError):
        return None
    if not isinstance(parsed, pd.Timestamp) or pd.isna(parsed):
        return None
    return parsed.date()


def _dev_df(f1, with_done=False):
    """每项目 × 7 里程碑偏差明细（内部用）"""
    rows = []
    for _, r in f1.iterrows():
        cur_idx = STAGE_IDX.get(str(r["项目阶段"] or ""))
        for s in STAGES7:
            plan_d = _plan_date(r, s)
            if plan_d is None:
                continue
            dev = max((TODAY - plan_d).days, 0)
            rows.append({"项目代码": r["项目代码"], "阶段": s, "目标日期": plan_d,
                         "偏差天数": dev,
                         "已完成": cur_idx is not None and cur_idx > MILESTONE_PASS[s]})
    df = pd.DataFrame(rows)
    if df.empty:
        df["已完成"] = pd.Series(dtype=bool)
        return df if with_done else df.drop(columns=["已完成"])
    df["风险等级"] = df["偏差天数"].apply(_dev_risk)
    df["RAG"] = df["风险等级"].apply(_rag)
    if not with_done:
        df = df.drop(columns=["已完成"])
    return df


def _cost_df(f1, f3):
    used = f3.groupby("关联项目", as_index=False)["实际使用金额"].sum()
    used = used.rename(columns={"关联项目": "项目代码"})
    df = f1[["项目代码", "项目阶段", "阶段类型", "立项总预算"]].copy()
    df = df.merge(used, on="项目代码", how="left")
    df["累计实际使用"] = df["实际使用金额"].fillna(0)
    df["预算使用率"] = df["累计实际使用"] / df["立项总预算"]
    df["成本风险"] = df["预算使用率"].apply(
        lambda r: "高" if pd.notna(r) and r > 1.5 else
                  ("低" if pd.notna(r) and r > 1.2 else
                   ("无" if pd.notna(r) else None)))
    # Keep the signed variance: a negative value means the project is still
    # below its planned investment and must not be silently changed to zero.
    df["超支金额"] = df.apply(
        lambda r: r["累计实际使用"] - r["立项总预算"]
        if pd.notna(r["立项总预算"]) else None, axis=1)
    return df.drop(columns=["实际使用金额"])


# ---------------- KPI / 版块表 ----------------

def build_kpi_overview(cost, dev, alerts, formulation):
    total = len(cost)
    formulation_total = len(formulation)
    n_approved = int((formulation["项目阶段"] == "已获批").sum())
    n_over = int(cost["成本风险"].isin(["低", "高"]).sum())
    lag = dev[dev["偏差天数"] > 0] if not dev.empty else dev
    n_lag_proj = lag["项目代码"].nunique() if not lag.empty else 0
    n_plan_proj = dev["项目代码"].nunique() if not dev.empty else 0
    avg_lag = round(float(lag["偏差天数"].mean()), 2) if not lag.empty else 0
    return pd.DataFrame([{
        "id": 1,
        "项目总数": total,
        # 制剂项目阶段与原料药/辅料阶段没有可比的阶段顺序，绝不合并。
        "阶段完成率": round(n_approved / formulation_total, 4) if formulation_total else 0,
        "制剂阶段项目数": formulation_total,
        "制剂阶段已完成项目数": n_approved,
        "超支风险项目数": n_over,
        "预警总数": len(alerts),
        "滞后项目占比": round(n_lag_proj / n_plan_proj, 4) if n_plan_proj else 0,
        "平均滞后天数": avg_lag,
    }])


def build_v1_stage_dist(f1):
    df = f1[["项目阶段"]].copy()
    df["项目阶段"] = df["项目阶段"].fillna("未填写")
    return df.groupby("项目阶段", as_index=False).size().rename(columns={"size": "项目数"})


def build_v1_raw_stage_dist(f1):
    """Count API/excipient stages separately from formulation stages."""
    if f1.empty:
        return _EMPTY(["原料药项目阶段", "项目数"])
    df = f1[f1["阶段类型"] == "原料药/辅料"][["项目阶段"]].copy()
    if df.empty:
        return _EMPTY(["原料药项目阶段", "项目数"])
    df["原料药项目阶段"] = df["项目阶段"].fillna("未填写")
    return df.groupby("原料药项目阶段", as_index=False).size().rename(columns={"size": "项目数"})


def build_v1_type_dist(f1):
    df = f1[["项目类型"]].copy()
    df["项目类型"] = df["项目类型"].fillna("未填写")
    return df.groupby("项目类型", as_index=False).size().rename(columns={"size": "项目数"})


def build_v1_category_top10(f1, top=10):
    df = f1[["产品类别"]].dropna().copy()
    if df.empty:
        return _EMPTY(["产品类别", "项目数"])
    return df.groupby("产品类别", as_index=False).size().rename(
        columns={"size": "项目数"}).nlargest(top, "项目数").reset_index(drop=True)


def build_v2_yearly_target(dev_done):
    if dev_done.empty:
        return _EMPTY(["年度", "阶段", "目标数", "完成数", "完成率"])
    df = dev_done.copy()
    df["年度"] = pd.to_datetime(df["目标日期"]).dt.year
    agg = df.groupby(["年度", "阶段"], as_index=False).agg(
        目标数=("目标日期", "count"), 完成数=("已完成", "sum"))
    agg["完成率"] = agg["完成数"] / agg["目标数"]
    return agg


def build_v2_lag_list(dev):
    if dev.empty:
        return _EMPTY(["项目代码", "阶段", "目标日期", "偏差天数", "风险等级", "RAG"])
    return dev[dev["偏差天数"] > 0].sort_values("偏差天数", ascending=False).reset_index(drop=True)


def build_v2_s_curve(f1, dev):
    """S 曲线：计划 = 目标日期累计里程碑；实际 = 当前阶段已越过里程碑（今日单点）"""
    plan_dates = [d for _, r in f1.iterrows()
                  for s in STAGES7 if (d := _plan_date(r, s)) is not None]
    if not plan_dates and dev.empty:
        return _EMPTY(["日期", "计划累计里程碑数", "实际累计里程碑数"])
    rows = []
    total_plan = len(plan_dates)
    if plan_dates:
        cum = pd.Series(plan_dates).value_counts().sort_index().cumsum()
        for d, c in cum.items():
            rows.append({"日期": d, "计划累计里程碑数": int(c), "实际累计里程碑数": 0})
    total_actual = int(f1["项目阶段"].apply(_passed_count).sum())
    rows.append({"日期": TODAY, "计划累计里程碑数": total_plan, "实际累计里程碑数": total_actual})
    df = pd.DataFrame(rows).drop_duplicates("日期", keep="last")
    return df.sort_values("日期").reset_index(drop=True)


def build_v2_heatmap(dev):
    if dev.empty:
        return _EMPTY(["项目代码", "阶段", "偏差天数", "RAG"])
    return dev[["项目代码", "阶段", "偏差天数", "RAG"]]


def build_v2_roll_forecast(f1, dev):
    if dev.empty:
        return _EMPTY(["项目代码", "获批目标日期", "预计获批日期", "预计延迟天数"])
    plan = {}
    for _, r in f1.iterrows():
        d = _plan_date(r, "产品获批")
        if d is not None:
            plan[r["项目代码"]] = d
    rows = []
    for code, g in dev.groupby("项目代码"):
        approval = plan.get(code)
        if approval is None:
            continue
        max_lag = int(g["偏差天数"].max())
        rows.append({"项目代码": code, "获批目标日期": approval,
                     "预计获批日期": approval + timedelta(days=max_lag),
                     "预计延迟天数": max_lag})
    if not rows:
        return _EMPTY(["项目代码", "获批目标日期", "预计获批日期", "预计延迟天数"])
    return pd.DataFrame(rows).sort_values("预计延迟天数", ascending=False).reset_index(drop=True)


def build_v3_dept(f1):
    # 兜底处理绕过 ETL 直接传入计算层的部门全路径，确保同一末级科室合并统计。
    f1 = f1.assign(_department=f1["项目负责科室"].map(_department_leaf))
    rows = []
    for dept, g in f1.groupby("_department"):
        people = set()
        for _, project in g.iterrows():
            people.update(_project_people(project))
        n_member = len(people)
        n_proj = len(g)
        per = round(n_proj / n_member, 4) if n_member else None
        rows.append({"科室": dept, "项目数": n_proj, "去重负责人数": n_member,
                     "人均项目数": per, "饱和度": "饱和" if per and per > 3 else "正常"})
    if not rows:
        return _EMPTY(["科室", "项目数", "去重负责人数", "人均项目数", "饱和度"])
    return pd.DataFrame(rows).sort_values("项目数", ascending=False).reset_index(drop=True)


def build_v3_project_team(f1):
    rows = []
    for _, project in f1.iterrows():
        people = _project_people(project)
        if people:
            rows.append({"项目代码": project.get("项目代码"), "团队人数": len(people)})
    if not rows:
        return _EMPTY(["项目代码", "团队人数"])
    return pd.DataFrame(rows)


def build_v4_cost(cost):
    return cost[["项目代码", "项目阶段", "阶段类型", "立项总预算", "累计实际使用",
                 "预算使用率", "成本风险", "超支金额"]].sort_values(
        "预算使用率", ascending=False, na_position="last").reset_index(drop=True)


def build_v4_cost_yearly(f1, f3):
    rows_by_year = {}
    for year, col in YEARLY_BUDGET.items():
        b = float(f1[col].sum(skipna=True)) if col in f1.columns else 0.0
        rows_by_year[year] = {"年度": year, "年度预算": b, "累计实际使用": 0.0}
    usage_date_column = "费用截止月份" if "费用截止月份" in f3.columns else "使用月份"
    if not f3.empty and usage_date_column in f3.columns and f3[usage_date_column].notna().any():
        used = f3.copy()
        used["年度"] = pd.to_datetime(used[usage_date_column], errors="coerce").dt.year
        for year, s in used.groupby("年度")["实际使用金额"].sum().items():
            if pd.isna(year):
                continue
            year = int(year)
            row = rows_by_year.setdefault(
                year, {"年度": year, "年度预算": 0.0, "累计实际使用": 0.0}
            )
            row["累计实际使用"] = round(float(s), 4)
    return pd.DataFrame(sorted(rows_by_year.values(), key=lambda row: row["年度"]))


def build_v_alert(cost, dev):
    alerts = []
    if not dev.empty:
        for _, r in dev.iterrows():
            if r["风险等级"] in ("中", "高", "阻塞"):
                alerts.append({"项目代码": r["项目代码"], "预警类型": "进度滞后",
                               "级别": "黄" if r["风险等级"] == "中" else "红",
                               "预警文案": f"进度偏差 {r['偏差天数']} 天（{r['阶段']}），建议关注",
                               "生成时间": TODAY})
    for _, r in cost.iterrows():
        if r["成本风险"] == "低":
            alerts.append({"项目代码": r["项目代码"], "预警类型": "成本超支", "级别": "黄",
                           "预警文案": f"预算使用率 {r['预算使用率']:.0%}，注意控制",
                           "生成时间": TODAY})
        elif r["成本风险"] == "高":
            alerts.append({"项目代码": r["项目代码"], "预警类型": "成本超支", "级别": "红",
                           "预警文案": f"预算使用率 {r['预算使用率']:.0%}，超支风险",
                           "生成时间": TODAY})
    if not dev.empty:
        lag = dev[dev["偏差天数"] > 30]
        common = lag.groupby("阶段").filter(lambda g: len(g) >= 3)["阶段"].unique()
        for stage in common:
            for _, r in dev[dev["阶段"] == stage].iterrows():
                alerts.append({"项目代码": r["项目代码"], "预警类型": "共性滞后", "级别": "红",
                               "预警文案": f"阶段「{stage}」共性滞后（≥3 项目超 30 天），全部项目升级关注",
                               "生成时间": TODAY})
    if not alerts:
        return _EMPTY(["项目代码", "预警类型", "级别", "预警文案", "生成时间"])
    return pd.DataFrame(alerts).drop_duplicates(["项目代码", "预警类型"], keep="first")


def _formulation_frame(f1):
    """Return only projects with a formulation stage for progress indicators."""
    df = f1.copy()
    df["项目阶段"] = df[FORMULATION_STAGE_FIELD].map(_stage_text) if FORMULATION_STAGE_FIELD in df.columns else None
    return df[df["项目阶段"].notna()].copy()


def build_all(f1, f3, f5=None):
    """返回 {表名: DataFrame}，制剂与原料药阶段按独立口径计算。"""
    # Do not let an incomplete YiDa F1 row violate project-level DB keys.
    f1 = _valid_project_frame(f1)
    resolved = resolve_stage_frame(f1, f5)
    formulation = _formulation_frame(f1)
    dev_done = _dev_df(formulation, with_done=True)
    dev = dev_done.drop(columns=["已完成"])
    cost = _cost_df(resolved, f3)
    alerts = build_v_alert(cost, dev)
    tables = {
        "kpi_overview": build_kpi_overview(cost, dev, alerts, formulation),
        "v1_stage_dist": build_v1_stage_dist(formulation),
        "v1_raw_stage_dist": build_v1_raw_stage_dist(resolved),
        "v1_type_dist": build_v1_type_dist(f1),
        "v1_category_top10": build_v1_category_top10(f1),
        "v2_yearly_target": build_v2_yearly_target(dev_done),
        "v2_lag_list": build_v2_lag_list(dev),
        "v2_s_curve": build_v2_s_curve(formulation, dev),
        "v2_heatmap": build_v2_heatmap(dev),
        "v2_roll_forecast": build_v2_roll_forecast(formulation, dev),
        "v3_dept": build_v3_dept(f1),
        "v3_project_team": build_v3_project_team(f1),
        "v4_cost": build_v4_cost(cost),
        "v4_cost_yearly": build_v4_cost_yearly(f1, f3),
        "v_alert": alerts,
    }
    return {name: rename_for_db(name, frame) for name, frame in tables.items()}
