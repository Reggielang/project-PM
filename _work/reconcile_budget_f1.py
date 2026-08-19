# -*- coding: utf-8 -*-
"""核对报告：F1「年度预算-2026」(万元) vs 原始预算文件(元)。
1. 引用 budget_2026_extract.json 的部门金额作为原始值基准（提取时已核对第12行）；
2. 对 top 金额项目直接从原始 Excel 重读第 12 行交叉验证 extract；
3. 拉 F1 全部实例当前预算字段值，逐条比对并输出 xlsx 报告。
"""
import json, openpyxl, math, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

SRC_FILES = [
    r"D:\project-PM\assets\2026年预算-化药所（项目）-一所一室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目）-一所二室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目） -一所三室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目） -一所四室.xlsx",
    r"D:\project-PM\assets\2026年预算-化药所（项目）- 药理部.xlsx",
]

def read_raw_table(filepath):
    """原始文件'项目汇总（分项目）'：行9=项目代码(列7起)，行12=研发投入合计（元）(同列)"""
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = None
    for name in wb.sheetnames:
        if "项目汇总" in name or "分项目" in name:
            ws = wb[name]
            break
    if ws is None:
        return {}
    codes = {}
    for c in range(7, ws.max_column + 1):
        v = ws.cell(9, c).value
        if v not in (None, ""):
            codes[str(v).strip()] = c
    out = {}
    for code, col in codes.items():
        v = ws.cell(12, col).value
        if isinstance(v, (int, float)):
            out[code] = float(v)
    return out

DEPT_NAMES = ["一所一室", "一所二室", "一所三室", "一所四室", "药理部"]

def main():
    ext = json.load(open(r"D:\project-PM\_work\budget_2026_extract.json", encoding="utf-8"))
    rep = json.load(open(r"D:\project-PM\_work\budget_2026_report.json", encoding="utf-8"))
    insts = json.load(open(r"D:\project-PM\_work\f1_insts.json", encoding="utf-8"))

    # ---- 1. 交叉验证：原始文件行9×行12 重读 vs extract.budgets[code][dept] ----
    print("===== 原始文件重读 交叉验证 extract =====")
    ext_dept_sum = {d: 0.0 for d in DEPT_NAMES}
    mismatches = 0
    for fp, dept in zip(SRC_FILES, DEPT_NAMES):
        raw = read_raw_table(fp)
        ext_dept = ext["budgets"].get(dept, {})
        # extract 里该部门累计（按 extract 顶层 code 键冗余判断略，直接逐代码）
        print(f"  {dept}: 原始行数 {len(raw)} 项")
        n_ok = 0
        for code, v in raw.items():
            ev = ext_dept.get(code)
            if ev is None:
                continue
            if abs(ev - v) > 0.01:
                mismatches += 1
                print(f"    [不一致] {code}: 原始={v:,.2f} extract={ev:,.2f}")
            else:
                n_ok += 1
        print(f"    extract 对应比对一致 {n_ok} 项")
        # 该部门合计
        tot = sum(raw.values())
        ext_dept_sum[dept] = tot
    print("  原始文件各部合计(元):", {k: f"{v:,.2f}" for k, v in ext_dept_sum.items()})
    print("  extract 各部合计(元):", {k: f"{v:,.2f}" for k, v in ext["budgets"]["合计"].items()})
    print(f"  交叉验证不一致项: {mismatches}")

    # ---- 1. 原始基准：extract 部门金额按项目汇总（元） ----
    budgets = ext["budgets"]
    codes_all = [c for c in budgets if c != "合计"]
    raw_src = {}   # code -> 元（跨部门 sum）
    for c in codes_all:
        depts = budgets[c]
        if isinstance(depts, dict):
            raw_src[c] = sum(float(v) for v in depts.values() if v not in (None, ""))
        else:
            raw_src[c] = float(depts or 0)

    # 42 条 matched 的 code -> source_codes 汇总
    rows = []
    for code, info in rep["matched"].items():
        amount = float(info["extracted_budget"])
        src_codes = info.get("source_codes", [code])
        # source_codes 可能多代码（制剂+API），原始合计 = 这些代码在 extract 里之和
        raw_total = sum(raw_src.get(sc, 0.0) for sc in src_codes)
        rows.append({"f1_code": code, "f1_name": str(info.get("f1_name", "")).replace("\n", " "),
                     "src_codes": src_codes, "raw_yuan": raw_total,
                     "rep_yuan": amount})

    # ---- 2. F1 全量回读 ----
    print("\n===== 拉取 F1 实例 =====")
    import urllib.request
    tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
    APP = "APP_Z82Q76RIM52DIQE84XEB"; T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"; U = "17830685584775497"
    F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"

    def call(page=1, size=100):
        body = json.dumps({"formUuid": F1, "appType": APP, "systemToken": T, "userId": U,
                           "currentPage": page, "pageSize": size}).encode()
        req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                     data=body, method="POST",
                                     headers={"Content-Type": "application/json",
                                              "x-acs-dingtalk-access-token": tok})
        return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

    f1_vals = {}   # f1_code -> (万元值, instId)
    p = 1
    while True:
        o = call(p)
        for it in o.get("data", []):
            fd = it.get("formData") or {}
            code = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
            v = fd.get("numberField_mss9egay")
            f1_vals[code] = (None if v in (None, "") else float(v), it.get("formInstanceId"))
        if len(o.get("data", [])) < 100:
            break
        p += 1
    print("F1 实例数:", len(f1_vals))

    # ---- 4. 比对 ----
    print("\n===== 逐条比对 =====")
    ok, diff, no_f1, extra = [], [], [], []
    for r in rows:
        v_wan, iid = f1_vals.get(r["f1_code"], (None, None))
        if v_wan is None:
            no_f1.append(r["f1_code"])
            continue
        f1_yuan = v_wan * 10000.0
        d = r["raw_yuan"] - f1_yuan
        pct = (d / r["raw_yuan"] * 100) if r["raw_yuan"] else 0.0
        r.update({"wan": v_wan, "f1_yuan": f1_yuan, "diff": d, "diff_pct": pct,
                  "status": ("一致" if abs(d) < 1.0 else f"差 {d:,.2f}元")})  # 万元字段4位小数=1元精度
        if abs(d) < 1.0:
            ok.append(r)
        else:
            diff.append(r)
            print(f"  [差异] {r['f1_code']}: F1={v_wan:,.4f}万 vs 原始={r['raw_yuan']:,.2f}元, 差{d:,.2f}元({pct:.2f}%)")
    # F1 有值但不在 42 条内的实例（意外写入检查）
    extra = [c for c, (v, _) in f1_vals.items() if v is not None and c not in {r["f1_code"] for r in rows}]
    print(f"\n一致: {len(ok)}  有差异: {len(diff)}  F1缺值: {len(no_f1)}  F1多余有值: {len(extra)}")
    for e in extra:
        print(f"  [额外有值] {e}: {f1_vals[e][0]:,.4f}万")

    # ---- 5. 输出 xlsx 报告 ----
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "逐条核对"
    ws.append(["F1项目代码", "F1项目名称", "源代码组", "原始预算(元)", "F1填写(万元)",
               "F1换算(元)", "差额(元)", "差异率", "状态"])
    for r in (ok + diff + no_f1):
        if isinstance(r, str):
            ws.append([r, "", "", "", "", "", "", "F1无该代码或字段为空", ""])
        else:
            ws.append([r["f1_code"], r["f1_name"], "+".join(r["src_codes"]), r["raw_yuan"],
                       r.get("wan"), r.get("f1_yuan"), r.get("diff"), f'{r.get("diff_pct", 0):.4f}%',
                       r.get("status")])
    ws2 = wb.create_sheet("汇总")
    ws2.append(["核对项", "数值"])
    ws2.append(["F1 实例总数", len(f1_vals)])
    ws2.append(["42 条中一致", len(ok)])
    ws2.append(["42 条中有差异", len(diff)])
    ws2.append(["F1 缺值(未写入)", len(no_f1)])
    ws2.append(["F1 多余有值(非42条)", len(extra)])
    ws2.append(["原始预算合计(元)", sum(ext["budgets"]["合计"].values())])
    ws2.append(["F1 42条合计(万元)", sum(r.get("wan") or 0 for r in ok + diff)])
    ws2.append(["F1 42条合计(元)", sum(r.get("f1_yuan") or 0 for r in ok + diff)])
    out = r"D:\project-PM\_work\预算核对报告_20260818.xlsx"
    wb.save(out)
    print(f"\n报告已保存: {out}")
    json.dump({"ok": ok, "diff": diff, "no_f1": no_f1, "extra": extra},
              open(r"D:\project-PM\_work\budget_reconcile_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()