# -*- coding: utf-8 -*-
"""诊断：完整回写模式（GET 整条 -> 原样回传所有字段 + 注册分类）是否可写 F1 的注册分类"""
import json, time, urllib.request

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
TOKEN = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
IID = "FINST-P7866DB13YE8TEH7NDQHSDEEFLGV3HC0YTWSMHC2"  # AC051

HDR = {"Content-Type": "application/json", "x-acs-dingtalk-access-token": TOKEN}

def get():
    req = urllib.request.Request(
        f"https://api.dingtalk.com/v1.0/yida/forms/instances/{IID}?appType={APP}&systemToken={T}&userId={U}",
        headers=HDR)
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

def put(fd):
    body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": T, "userId": U,
                       "formInstanceId": IID,
                       "updateFormDataJson": json.dumps(fd, ensure_ascii=False)},
                      ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="PUT", headers=HDR)
    try:
        r = urllib.request.urlopen(req, timeout=30)
        return r.status, r.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

VAL = ("大规格：\n通过：1\n\n1.四川汇宇（3类，30ml:6g）\n申请：6\n1.石家庄四药有限公司（3类，25ml:5g）"
       "\n2.福安药业集团庆余堂制药有限公司（3类，20ml:4g）\n3.四川上善六经医药科技有限公司;四川汇宇制药股份有限公司(3类)（25ml：5g）"
       "\n4.成都瑞尔医药科技有限公司；成都瑞尔医药科技有限公司(3类)（20ml∶4g）"
       "\n5.四川海梦智森生物制药有限公司/海南倍特药业有限公司；四川海梦智森生物制药有限公司/四川美大康华康药业有限公司（一致性评价）"
       "\n6.江苏迪赛诺制药(25ml:5g，3类)")

o1 = get()
fd1 = dict(o1.get("formData") or {})
print("GET 现有字段数:", len(fd1), "| 注册分类在列:", "textField_mss9egae" in fd1)
print("修改时间 PUT 前:", o1.get("modifiedTimeGMT"))

fd1["textField_mss9egae"] = VAL
print("完整回写 PUT 状态:", put(fd1))
time.sleep(3)
o2 = get()
fd2 = o2.get("formData") or {}
print("PUT 后修改时间:", o2.get("modifiedTimeGMT"))
print("注册分类写回结果:", "textField_mss9egae" in fd2)
print("值前80字:", str(fd2.get("textField_mss9egae"))[:80].replace("\n", " / "))