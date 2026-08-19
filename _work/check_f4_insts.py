# -*- coding: utf-8 -*-
"""查 F4 现有实例：管线类型+项目代码"""
import json, urllib.request

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

obj = call(1)
print(f"F4 现有实例: {obj.get('totalCount')}")
for it in obj.get("data", []):
    fd = it.get("formData") or {}
    print(f"  {it.get('formInstanceId')}: 管线类型={fd.get('radioField_msr3ti4m')!r} "
          f"代码={fd.get('selectField_mss9z58f')!r} 名称={str(fd.get('selectField_mssaohkf'))[:30]!r}")
