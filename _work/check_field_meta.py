# -*- coding: utf-8 -*-
"""检查字段定义元数据"""
import json, urllib.request, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F1 = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"

# 获取完整表单定义
req = urllib.request.Request(f"https://api.dingtalk.com/v1.0/yida/forms/definitions/{F1}?appType={APP}&systemToken={T}&userId={U}",
                             headers={"x-acs-dingtalk-access-token": tok})
with urllib.request.urlopen(req, timeout=30) as r:
    schema = json.loads(r.read().decode())

# 查找目标字段
target_fields = ["selectField_msy1vtjj", "textField_mss9egae", "selectField_mssc233l"]
print("字段定义对比：\n")

for field_id in target_fields:
    field_def = None
    for comp in schema.get("result", []):
        if comp.get("fieldId") == field_id:
            field_def = comp
            break

    if field_def:
        print(f"{field_id}:")
        print(f"  label: {field_def.get('label')}")
        print(f"  componentName: {field_def.get('componentName')}")
        # 打印所有属性看是否有权限相关字段
        for key in sorted(field_def.keys()):
            if key not in ["fieldId", "label", "componentName", "parentId"]:
                print(f"  {key}: {field_def[key]}")
        print()
    else:
        print(f"{field_id}: 未找到\n")
