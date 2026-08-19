# -*- coding: utf-8 -*-
"""1) 拉取 F3 表单定义；2) 205 条支出代码制剂/原料药细分（-A/-1 后缀识别）"""
import json, openpyxl, urllib.request, urllib.error

SRC = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))
APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F3 = "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

# ===== 1. 拉 F3 表单定义 =====
def api(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]

st, b = api("GET", f"https://api.dingtalk.com/v1.0/yida/forms/definitions/{APP}/{FORM_F3}?systemToken={SYSTEM_TOKEN}&userId={USER_ID}")
print(f"[F3 表单定义] {st}")
if st == 200:
    d = json.loads(b)
    comps = d.get("result", {}).get("formSchema", {}).get("components", [])
    # 递归找 schema 内容
    def walk(items, depth=0):
        for it in items:
            fid = it.get("id")
            t = it.get("type") or it.get("componentType")
            label = it.get("label") or it.get("title")
            extra = ""
            if it.get("options"):
                extra = " | options=" + str(it.get("options"))[:200]
            if it.get("relatedFormUuid") or it.get("relationFormUuid"):
                extra += f" | 关联表单={it.get('relatedFormUuid') or it.get('relationFormUuid')}"
            print("  " * depth + f"{fid} | {t} | {label}{extra}")
            children = it.get("children") or it.get("childrenList") or []
            for ch in children:
                walk([ch], depth + 1)
    walk(comps)
else:
    print(b)
