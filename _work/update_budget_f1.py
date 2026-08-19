# -*- coding: utf-8 -*-
"""按 预算提取报告说明.md：把 42 个匹配项目的 2026 预算写入 F1 表 numberField_mss9egay（年度预算-2026）

流程（每条约 4 次请求）：
  1. GET 单条实例 -> 确认存在 numberField_mss9egay 且 formData 结构
  2. PUT updateFormDataJson={"numberField_mss9egay": 金额}
  3. GET 单条回读 -> 验证值等于写入值
"""
import json, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
FIELD = "numberField_mss9egay"  # 年度预算-2026
TOKEN = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
HDR = {"Content-Type": "application/json", "x-acs-dingtalk-access-token": TOKEN}

def get_instance(iid):
    req = urllib.request.Request(
        f"https://api.dingtalk.com/v1.0/yida/forms/instances/{iid}?appType={APP}&systemToken={T}&userId={U}",
        headers={"x-acs-dingtalk-access-token": TOKEN})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def put_field(iid, value, retries=2):
    fd = {FIELD: value}
    body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": T,
                       "userId": U, "formInstanceId": iid,
                       "updateFormDataJson": json.dumps(fd, ensure_ascii=False)},
                      ensure_ascii=False).encode()
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                         data=body, method="PUT", headers=HDR)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return {"OK": resp.status}
        except urllib.error.HTTPError as e:
            if attempt < retries and e.code in (429, 500, 502, 503, 504):
                time.sleep(2)
                continue
            return {"HTTPError": e.code, "body": e.read().decode()[:300]}
        except Exception as e:
            if attempt < retries:
                time.sleep(2)
                continue
            return {"Error": str(e)}

def main():
    report = json.load(open(r"D:\project-PM\_work\budget_2026_report.json", encoding="utf-8"))
    insts = json.load(open(r"D:\project-PM\_work\f1_insts.json", encoding="utf-8"))

    rows = []
    for code, info in report["matched"].items():
        amount = round(float(info["extracted_budget"]) / 10000.0, 4)  # 元 -> 万元（字段带单位'万元'）
        inst_id = insts.get(code, [None])[0]
        rows.append({"code": code, "amount": amount, "inst_id": inst_id,
                     "f1_name": str(info.get("f1_name", "")).replace("\n", " ")})

    print(f"===== 待写入 {len(rows)} 条 =====")
    miss = [r for r in rows if not r["inst_id"]]
    if miss:
        print("无 instId:", [r["code"] for r in miss])
    for r in miss:
        rows.remove(r)

    ok, fail, blocked = [], [], []
    for i, r in enumerate(rows, 1):
        # 1) GET 单条确认字段存在（记忆教训：先读实例结构）
        try:
            o = get_instance(r["inst_id"])
        except Exception as e:
            fail.append({"code": r["code"], "err": f"GET失败 {e}"})
            continue
        fd = o.get("formData") or {}
        if FIELD not in fd and "numberField_mss9egay_value" not in fd:
            blocked.append({"code": r["code"], "err": "实例无数字段"})
            print(f"[X] {r['code']}: 实例无 {FIELD} 字段，跳过")
            continue
        code_now = str(fd.get("textfield_zKZ8Xu3y") or "").strip()
        if code_now != r["code"]:
            fail.append({"code": r["code"], "err": f"instId 对应代码 {code_now!r} 不匹配"})
            continue

        # 2) PUT
        resp = put_field(r["inst_id"], r["amount"])
        if "OK" not in resp:
            fail.append({"code": r["code"], "err": str(resp)[:200]})
            print(f"[X] {r['code']}: {resp}")
            continue
        time.sleep(0.5)

        # 3) GET 回读验证
        try:
            o2 = get_instance(r["inst_id"])
            v = (o2.get("formData") or {}).get(FIELD)
            got = None if v in (None, "") else float(v)
            if got is not None and abs(got - r["amount"]) < 0.005:
                ok.append({"code": r["code"], "amount": r["amount"]})
                print(f"[OK] {i}/{len(rows)} {r['code']}: {r['amount']:,.2f}")
            else:
                blocked.append({"code": r["code"], "err": f"回读值 {v!r} != 写入值", "amount": r["amount"]})
                print(f"[X] {r['code']}: 回读 {v!r} 不等于写入 {r['amount']}")
        except Exception as e:
            fail.append({"code": r["code"], "err": f"回读失败 {e}"})
        time.sleep(0.5)

    print(f"\n===== 汇总 =====\n写入成功: {len(ok)}  失败: {len(fail)}  字段缺失/回读不符: {len(blocked)}")
    tot = sum(r["amount"] for r in ok)
    print(f"写入金额合计: {tot:,.4f} 万元")
    for f in fail:
        print("  FAIL", f)
    for b in blocked:
        print("  BLOCK", b)
    json.dump({"ok": ok, "fail": fail, "blocked": blocked},
              open(r"D:\project-PM\_work\budget_write_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("报告: _work\\budget_write_report.json")

if __name__ == "__main__":
    main()