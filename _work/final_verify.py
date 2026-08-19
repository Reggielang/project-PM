# -*- coding: utf-8 -*-
"""最终回读验证：类别更新 + MT002-2 修正"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"
token = json.load(open(TOKEN_FILE, encoding="utf-8"))["token"]

report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
inst = {o["code"]: o["instId"] for o in report["ok"]}

def query(iid):
    url = (f"https://api.dingtalk.com/v1.0/yida/forms/instances/{iid}"
           f"?appType={APP}&systemToken={SYSTEM_TOKEN}&userId={USER_ID}")
    req = urllib.request.Request(url, method="GET",
                                 headers={"x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

checks = [
    ("NI215", "心血管系统"),
    ("LE049", "神经系统"),
    ("DI217", "呼吸系统"),
    ("SO053", "解毒剂"),
    ("MT002-2", None),  # 修正检查
]
for code, expect_cat in checks:
    iid = inst.get(code) or inst.get("MT002-2\n25mg/1ml")
    if not iid:
        print(f"  [!] {code} 无实例"); continue
    obj = query(iid)
    fd = obj["formData"]
    cat = fd.get("selectField_mssa90q3")
    if expect_cat:
        ok = cat == expect_cat
        print(f"  {code}: 类别={cat!r} 期望={expect_cat!r} {'✅' if ok else '❌'}")
    else:
        code_v = fd.get("textfield_zKZ8Xu3y")
        spec = fd.get("textField_mss9egab")
        print(f"  MT002-2: 代码={code_v!r} 规格={spec!r} {'✅' if code_v == 'MT002-2' and spec == '25mg/1ml' else '❌'}")
