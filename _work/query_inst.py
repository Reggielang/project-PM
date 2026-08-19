# -*- coding: utf-8 -*-
"""查询表单实例详情，验证测试记录字段落库"""
import json, os, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
INST_ID = "FINST-HAC66HC1P1F81VT2OW6CZ63QFVAT2PS8STWSM7L"
TOKEN_FILE = r"D:\project-PM\_work\token.json"

cache = json.load(open(TOKEN_FILE, encoding="utf-8"))
token = cache["token"]
url = (f"https://api.dingtalk.com/v1.0/yida/forms/instances/{INST_ID}"
       f"?appType={APP}&systemToken={SYSTEM_TOKEN}&userId={USER_ID}")
req = urllib.request.Request(url, method="GET",
                             headers={"x-acs-dingtalk-access-token": token})
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    print(json.dumps(obj, ensure_ascii=False, indent=1)[:2500])
except urllib.error.HTTPError as e:
    print(f"[{e.code}] {e.read().decode()[:800]}")
