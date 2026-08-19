# -*- coding: utf-8 -*-
"""Task C：按项目代码把「注册分类」目标值 PUT 到 F1 表的 textField_mss9egae 字段"""
import json, os, time, urllib.request, urllib.error, openpyxl, collections

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
APP_KEY = "dingjlsz2ww1kcuhp0rt"
APP_SECRET = "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"
TOKEN_FILE = r"D:\project-PM\_work\token.json"
FIELD = "textareaField_msy4fj6l"  # F1 注册分类（textField_mss9egae 为幽灵字段，API 静默丢弃）

def get_token():
    tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))
    if tok.get("expire", 0) > time.time() + 300:
        return tok["token"]
    body = json.dumps({"appKey": APP_KEY, "appSecret": APP_SECRET}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/oauth2/accessToken",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    token = obj.get("accessToken")
    if not token:
        raise RuntimeError(f"获取token失败: {obj}")
    json.dump({"token": token, "expire": time.time() + obj.get("expireIn", 7200) - 60},
              open(TOKEN_FILE, "w", encoding="utf-8"))
    return token

def put_field(token, inst_id, value, retries=2):
    fd = {FIELD: value}
    body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                       "userId": USER_ID, "formInstanceId": inst_id,
                       "updateFormDataJson": json.dumps(fd, ensure_ascii=False)},
                      ensure_ascii=False).encode()
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                         data=body, method="PUT",
                                         headers={"Content-Type": "application/json",
                                                  "x-acs-dingtalk-access-token": token})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return {"OK": resp.status}
        except urllib.error.HTTPError as e:
            if attempt < retries and e.code in (429, 500, 502, 503, 504):
                time.sleep(2)
                continue
            return {"HTTPError": e.code, "body": e.read().decode()[:500]}
        except Exception as e:
            if attempt < retries:
                time.sleep(2)
                continue
            return {"Error": str(e)}

def main():
    insts = json.load(open(r"D:\project-PM\_work\f1_insts.json", encoding="utf-8"))
    wb = openpyxl.load_workbook(r"D:\project-PM\_work\手动填写清单_20260818.xlsx")
    ws = wb["Task C 注册分类"]

    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue
        code, value = str(row[0]).strip(), (row[1] or "").strip()
        inst_id = insts.get(code)
        rows.append({"code": code, "value": value, "inst_id": inst_id})

    # 1. dry-run
    matched = sum(1 for r in rows if r["inst_id"])
    dup = [c for c, v in insts.items() if len(v) > 1]
    print(f"===== dry-run =====\nTask C 共 {len(rows)} 行，匹配 F1 实例 {matched} 行，未匹配 {len(rows) - matched} 行")
    if dup:
        print("F1 存在重复代码实例:", dup)
    for r in rows:
        if not r["inst_id"]:
            print(f"  [未匹配] {r['code']}")

    # 2. 执行更新
    print(f"\n===== PUT 更新 {FIELD} =====")
    token = get_token()
    ok, fail = [], []
    for r in rows:
        resp = put_field(token, r["inst_id"][0], r["value"])
        if "OK" in resp:
            ok.append({"code": r["code"]})
            print(f"  [OK] {r['code']}")
        else:
            fail.append({"code": r["code"], "err": resp})
            print(f"  [X] {r['code']} -> {resp}")
        time.sleep(0.25)

    print(f"\n===== 汇总 =====\n成功: {len(ok)}  失败: {len(fail)}")
    for f in fail:
        print(f"  {f['code']}: {str(f['err'])[:200]}")
    json.dump({"ok": ok, "fail": fail},
              open(r"D:\project-PM\_work\task_c_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("报告已保存: _work\\task_c_report.json")

if __name__ == "__main__":
    main()