# -*- coding: utf-8 -*-
"""指标计算层：宜搭规范化数据 → pandas 处理 → 派生表 DataFrame
口径来源：需求分析 4.2 / 架构设计 7.9（2026-08-19 已确认）
- 成本：使用率 = 累计实际 ÷ 立项总预算；≤120% 无 / 120~150% 低 / >150% 高
- 进度：目标日期逾期天数；≤0 无 / ≤30天 低 / ≤90天 中 / ≤180天 高 / >180天 阻塞；RAG 无低=绿 中=黄 高阻=红
- 年度：目标数 = 进度目标×7 日期落在该年；完成 = 目标日期已过 且 项目阶段已越过该里程碑
- 人员：人均 = 项目数 ÷ 去重负责人数；>3 饱和
- 预警：进度≥中 或 成本≥低；共性滞后 = 同阶段滞后>30天 ≥3 项目 → 该阶段全部升级
"""
from datetime import date

import pandas as pd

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

TODAY = date.today()


def _dev_risk(dev_days):
    """偏差天数 → 风险等级（口径 7.9，按天折算）"""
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


def _team_size(team_str):
    if not team_str:
        return None
    names = {n.strip() for n in str(team_str).split("、") if n.strip()}
    return len(names)


def _owners_set(owner_str):
    if not owner_str:
        return set()
    return {n.strip() for n in str(owner_str).split("、") if n.strip()}


# ---------------- 各派生表 ----------------

def build_dim_project(f1):
    cols = ["项目代码", "产品名称", "英文名称", "项目类型", "产品类别", "项目阶段",
            "剂型", "规格", "适应症", "立项通过时间", "总周期(月)",
            "项目负责科室", "项目负责人", "立项总预算",
            "年度预算-2025", "年度预算-2026", "年度预算-2027", "年度预算-2028"]
    df = f1[cols].copy()
    df["团队人数"] = f1["团队成员"].apply(_team_size)
    for s in STAGES7:
        df[f"进度目标-{s}"] = f1[f"总体进度目标-{s}"]
    df["_modified_time"] = f1["_modified_time"]
    return df.drop_duplicates("项目代码", keep="first").reset_index(drop=True)


def build_fact_budget_month(f3):
    df = f3[["关联项目", "使用月份", "实际使用金额"]].copy()
    df = df.rename(columns={"关联项目": "项目代码"})
    df = df[df["项目代码"].notna() & df["实际使用金额"].notna()]
    df["使用月份"] = pd.to_datetime(df["使用月份"]).dt.date
    df["实际使用金额"] = df["实际使用金额"].astype(float)
    return df.groupby(["项目代码", "使用月份"], as_index=False)["实际使用金额"].sum()


def build_fact_project_cost(f1, f3):
    used = f3.groupby("关联项目", as_index=False)["实际使用金额"].sum()
    used = used.rename(columns={"关联项目": "项目代码"})
    df = f1[["项目代码", "立项总预算"]].copy()
    df = df.merge(used, on="项目代码", how="left")
    df["累计实际使用"] = df["实际使用金额"].fillna(0)
    df["预算使用率"] = df["累计实际使用"] / df["立项总预算"]  # 预算空 → NaN
    df["成本风险"] = df["预算使用率"].apply(
        lambda r: "高" if pd.notna(r) and r > 1.5 else
                  ("低" if pd.notna(r) and r > 1.2 else
                   ("无" if pd.notna(r) else None)))
    return df.drop(columns=["实际使用金额"])


def _dev_df(f1, with_done=False):
    """每项目 × 7 里程碑的偏差明细（内部用，可带 已完成 列）"""
    rows = []
    for _, r in f1.iterrows():
        code = r["项目代码"]
        cur_idx = STAGE_IDX.get(str(r["项目阶段"] or ""))
        for s in STAGES7:
            plan = r.get(f"总体进度目标-{s}")
            if pd.isna(plan):
                continue
            plan_d = plan.date() if isinstance(plan, pd.Timestamp) else plan
            dev = (TODAY - plan_d).days
            done = cur_idx is not None and cur_idx > MILESTONE_PASS[s]
            rows.append({"项目代码": code, "阶段": s, "目标日期": plan_d,
                         "实际日期": None,  # F1 无实际完成字段；F2 填报数据到位后接入
                         "偏差天数": max(dev, 0),
                         "已完成": done})
    df = pd.DataFrame(rows)
    if df.empty:
        df["已完成"] = pd.Series(dtype=bool)
        return df if with_done else df.drop(columns=["已完成"])
    df["RAG"] = df["风险等级"].apply(_rag)
    if not with_done:
        df = df.drop(columns=["已完成"])
    return df


def build_fact_progress_deviation(f1):
    return _dev_df(f1)


def build_fact_yearly_target(dev_done):
    """dev_done: 带「已完成」列的偏差明细（内部 _dev_df(f1, with_done=True) 输出）"""
    if dev_done.empty:
        return pd.DataFrame(columns=["年度", "阶段", "目标数", "完成数", "完成率"])
    df = dev_done.copy()
    df["年度"] = pd.to_datetime(df["目标日期"]).dt.year
    agg = df.groupby(["年度", "阶段"], as_index=False).agg(
        目标数=("目标日期", "count"),
        完成数=("已完成", "sum"))
    agg["完成率"] = agg["完成数"] / agg["目标数"]
    return agg


def build_fact_dept_workload(f1):
    rows = []
    for dept, g in f1.groupby("项目负责科室"):
        if not dept:
            continue
        owners = set()
        for v in g["项目负责人"].dropna():
            owners |= _owners_set(v)
        n_owner = len(owners)
        n_proj = len(g)
        per = round(n_proj / n_owner, 4) if n_owner else None
        rows.append({"科室": dept, "项目数": n_proj, "去重负责人数": n_owner,
                     "人均项目数": per, "饱和度": "饱和" if per and per > 3 else "正常"})
    return pd.DataFrame(rows)


def build_fact_alert(cost, dev):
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
        return pd.DataFrame(columns=["项目代码", "预警类型", "级别", "预警文案", "生成时间"])
    return pd.DataFrame(alerts).drop_duplicates(["项目代码", "预警类型"], keep="first")


def build_all(f1, f3):
    """返回 {表名: DataFrame}（含 yearly_target 与 alert）"""
    dev_done = _dev_df(f1, with_done=True)
    cost = build_fact_project_cost(f1, f3)
    return {
        "dim_project": build_dim_project(f1),
        "fact_budget_month": build_fact_budget_month(f3),
        "fact_project_cost": cost,
        "fact_progress_deviation": dev_done.drop(columns=["已完成"]),
        "fact_yearly_target": build_fact_yearly_target(dev_done),
        "fact_dept_workload": build_fact_dept_workload(f1),
        "fact_alert": build_fact_alert(cost, dev_done.drop(columns=["已完成"])),
    }
