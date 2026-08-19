# -*- coding: utf-8 -*-
"""调用宜搭接口获取表单组件定义（只读，无副作用）"""
import json, urllib.request

API = "https://api.dingtalk.com/yida/formDesign/getFormComponentDefinationList.json"
params = {
    "formUuid": "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1",
    "appType": "APP_Z82Q76RIM52DIQE84XEB",
    "systemToken": "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2",
    "language": "zh_CN",
    "userId": "17830685584775497",
}
req = urllib.request.Request(API, data=json.dumps(params).encode("utf-8"),
                             headers={"Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        print(raw)
        obj = json.loads(raw)
        print("\n=== 字段列表 ===")
        if obj.get("success"):
            for f in obj["result"]:
                label = f.get("label", "")
                label = label.get("zh_CN", "") if isinstance(label, dict) else label
                print(f"{f.get('key')}\t{label}\t{f.get('componentName', '')}")
        else:
            print("errorCode:", obj.get("errorCode"), "errorMsg:", obj.get("errorMsg"))
except Exception as e:
    print("调用失败:", e)
