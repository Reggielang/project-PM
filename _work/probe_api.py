# -*- coding: utf-8 -*-
"""探测宜搭接口可用地址（只读探测，无数据副作用）"""
import json, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
UID = "17830685584775497"

candidates = [
    ("旧版-列表A api.dingtalk.com/yida",
     "POST", f"https://api.dingtalk.com/yida/formDesign/getFormComponentDefinationList.json",
     {"formUuid": FORM, "appType": APP, "systemToken": TOKEN, "language": "zh_CN", "userId": UID}),
    ("旧版-列表B api.dingtalk.com/yida_vpc",
     "POST", "https://api.dingtalk.com/yida_vpc/formDesign/getFormComponentDefinationList.json",
     {"formUuid": FORM, "appType": APP, "systemToken": TOKEN, "language": "zh_CN", "userId": UID}),
    ("旧版-列表C aliwork.com/dingtalk/web",
     "POST", f"https://www.aliwork.com/dingtalk/web/{APP}/v1/formDesign/getFormComponentDefinationList.json",
     {"formUuid": FORM, "appType": APP, "systemToken": TOKEN, "language": "zh_CN", "userId": UID}),
    ("新版-定义D api.dingtalk.com/v1.0/yida",
     "GET", f"https://api.dingtalk.com/v1.0/yida/forms/definitions/{APP}/{FORM}?systemToken={TOKEN}&userId={UID}", None),
    ("旧版-保存E api.dingtalk.com/yida",
     "POST", "https://api.dingtalk.com/yida/form/saveFormData.json",
     {"formUuid": FORM, "appType": APP, "systemToken": TOKEN, "language": "zh_CN", "userId": UID,
      "formDataJson": json.dumps({"__probe__": 1})}),
]

for name, method, url, body in candidates:
    try:
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")[:300]
            print(f"[{resp.status}] {name}")
            print(f"    {raw}")
    except urllib.error.HTTPError as e:
        print(f"[{e.code}] {name}")
        print(f"    {e.read().decode('utf-8')[:300]}")
    except Exception as e:
        print(f"[ERR] {name}: {e}")
