# -*- coding: utf-8 -*-
"""抽查缺失代码的旧 instId 是否还在（GET 单条）"""
import json, urllib.request, urllib.error

token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
inst = {o["code"]: o["instId"] for o in report["ok"]}

# 抽查：成功过的 -A（AZ004-A、GO086-A）、失败的 -F（GO086-F）、IN323-A、脏代码行
samples = ["AZ004-A", "GO086-A", "GO086-F", "IN323-A", "TR285-A", "NU243-A", "FD242-A", "PA280-A"]
for code in samples:
    iid = inst.get(code)
    if not iid:
        print(f"{code}: 无记录"); continue
    q = "?appType=APP_Z82Q76RIM52DIQE84XEB&formUuid=FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1&systemToken=6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2&userId=17830685584775497"
    req = urllib.request.Request(f"https://api.dingtalk.com/v1.0/yida/forms/instances/{iid}{q}",
                                 headers={"x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            obj = json.loads(resp.read().decode())
        print(f"{code}: 存在 {iid} -> {str(obj)[:80]}")
    except urllib.error.HTTPError as e:
        print(f"{code}: [{e.code}] {e.read().decode()[:150]}")

# 对照：一条已知存在的（GO086）
iid = inst.get("GO086")
try:
    q = "?appType=APP_Z82Q76RIM52DIQE84XEB&formUuid=FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1&systemToken=6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2&userId=17830685584775497"
    req = urllib.request.Request(f"https://api.dingtalk.com/v1.0/yida/forms/instances/{iid}{q}",
                                 headers={"x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    print(f"GO086(对照): 存在 {iid} -> {str(obj)[:80]}")
except urllib.error.HTTPError as e:
    print(f"GO086(对照): [{e.code}] {e.read().decode()[:150]}")
