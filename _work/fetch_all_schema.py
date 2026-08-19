# -*- coding: utf-8 -*-
"""拉取 F1-F6 全部表单 schema + 实例数统计，输出字段清单"""
import json, sys, io, urllib.request
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

FORMS = {
    "F1": "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1",
    "F2": "FORM-V3H66B811198NU8XJ6OPXA9SLPUT32YM4COSM1",
    "F3": "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB",
    "F4": "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1",
    "F5": "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J",
    "F6": "FORM-BQH66ZB181B80WKZH7XUZAYKRRUA2047J5RSM1",
}

def get(url):
    req = urllib.request.Request(url, headers={"x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def search_count(form_uuid):
    body = json.dumps({"formUuid": form_uuid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": 1, "pageSize": 1}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode()).get("totalCount")

def name_of(item):
    lab = item.get("label") or {}
    return lab.get("zh_CN") if isinstance(lab, dict) else str(lab)

summary = {}
for f, fid in FORMS.items():
    d = get(f"https://api.dingtalk.com/v1.0/yida/forms/definitions/{APP}/{fid}?systemToken={T}&userId={U}")
    json.dump(d, open(rf"D:\project-PM\_work\{f.lower()}_schema.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    fields = []
    for item in d.get("result", []):
        n = name_of(item)
        cid = item.get("componentName") or ""
        if cid == "FormContainer" or cid == "FooterYida" or not item.get("fieldId"):
            continue
        fields.append({"fieldId": item["fieldId"], "type": cid, "label": n})
    total = search_count(fid)
    summary[f] = {"totalCount": total, "nfields": len(fields), "fields": fields}
    print(f"=== {f} 字段数={len(fields)} 实例数={total} ===")

json.dump(summary, open(r"D:\project-PM\_work\all_schema_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\n已保存 all_schema_summary.json")
