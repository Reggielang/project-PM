# -*- coding: utf-8 -*-
"""搜索 F3 现有实例：查看存量数据格式（关联项目 value 形态）+ 已有代码清单"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F3 = "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(body):
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return {"_error": e.code, "_msg": e.read().decode()[:300]}

obj = call({"formUuid": FORM_F3, "appType": APP, "systemToken": SYSTEM_TOKEN,
            "userId": USER_ID, "currentPage": 1, "pageSize": 100})
if obj.get("_error"):
    print(f"错误 [{obj['_error']}] {obj['_msg']}")
else:
    print(f"totalCount={obj.get('totalCount')}, 返回 {len(obj.get('data', []))} 条")
    for it in obj.get("data", [])[:10]:
        fd = json.loads(it.get("formDataJson") or "{}")
        print(f"instId={it.get('formInstanceId')}")
        print(f"  formData={json.dumps(fd, ensure_ascii=False)[:500]}")
    # 汇总所有关联项目值
    vals = {}
    for it in obj.get("data", []):
        fd = json.loads(it.get("formDataJson") or "{}")
        v = fd.get("selectField_msoc7jhm") or fd.get("numberField_msr3oivp") or fd.get("dateField_msqx68r8")
        vals.setdefault(str(v)[:80], 0)
        vals[str(v)[:80]] += 1
    print("\n字段值分布:")
    for v, n in sorted(vals.items()):
        print(f"  {n} 条: {v}")
