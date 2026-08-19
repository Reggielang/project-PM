# -*- coding: utf-8 -*-
"""1) 尝试拉取带选项的表单 schema；2) 按用户确认的映射更新 18 条类别 + 修正 MT002-2"""
import json, os, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
APP_KEY = "dingjlsz2ww1kcuhp0rt"
APP_SECRET = "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"
TOKEN_FILE = r"D:\project-PM\_work\token.json"

def get_token():
    cache = json.load(open(TOKEN_FILE, encoding="utf-8"))
    if cache.get("expire", 0) > time.time() + 300:
        return cache["token"]
    body = json.dumps({"appKey": APP_KEY, "appSecret": APP_SECRET}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/oauth2/accessToken",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        obj = json.loads(resp.read().decode())
    token = obj.get("accessToken")
    json.dump({"token": token, "expire": time.time() + obj.get("expireIn", 7200) - 60},
              open(TOKEN_FILE, "w", encoding="utf-8"))
    return token

token = get_token()

# ===== 1. 尝试拉取带 options 的 schema =====
for name, url in [
    ("formSchemas", f"https://api.dingtalk.com/v1.0/yida/forms/formSchemas?appType={APP}&formUuid={FORM}&systemToken={SYSTEM_TOKEN}&userId={USER_ID}"),
    ("formSchemas2", f"https://api.dingtalk.com/v1.0/yida/forms/{FORM}/schemas?appType={APP}&systemToken={SYSTEM_TOKEN}&userId={USER_ID}"),
]:
    try:
        req = urllib.request.Request(url, method="GET",
                                     headers={"x-acs-dingtalk-access-token": token})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode()
        print(f"[OK] {name}: {raw[:600]}")
        break
    except urllib.error.HTTPError as e:
        print(f"[{e.code}] {name}: {e.read().decode()[:200]}")
    except Exception as e:
        print(f"[ERR] {name}: {e}")

# ===== 2. 按映射更新 18 条类别 =====
report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
inst = {o["code"]: o["instId"] for o in report["ok"]}

# 用户确认的映射 + 最相似名称原则
CAT_MAP = {
    "NI215": "心血管系统", "NI225": "心血管系统", "LA231": "心血管系统",   # 心脑血管→心血管系统
    "HY-1029-TA": "抗肿瘤及肿瘤相关", "HY-1030-TA": "抗肿瘤及肿瘤相关",    # 抗肿瘤→抗肿瘤及肿瘤相关
    "LE049": "神经系统", "SO048": "神经系统",                              # 神经系统用药→神经系统
    "DI217": "呼吸系统",                                                    # 用户新增选项
    "SO053": "解毒剂",                                                      # 用户新增选项
    "BU094-1": "神经系统",                                                  # 神经→神经系统（最相似）
    "MT002-2": "自免", "MT002-3": "自免",                                   # 待验证"自免"选项是否存在
    "SZ273": "其他", "BU275": "其他", "PA280": "其他",                      # 待验证"其他"选项是否存在
    "ME187": "肌肉与骨骼",                                                  # 待验证
    "NU243": "骨骼与肌肉", "CI042": "骨骼与肌肉",                           # 骨骼与肌肉用药→去后缀；待验证
}

def update_inst(inst_id, data_dict):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "formInstanceId": inst_id,
        "updateFormDataJson": json.dumps(data_dict, ensure_ascii=False),
    }, ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:300]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:500]

print(f"\n===== 更新 18 条类别映射 =====")
ok_n = fail_n = 0
for code, cat in CAT_MAP.items():
    iid = inst.get(code)
    if not iid:
        print(f"  [!] {code} 无实例ID"); continue
    st, body = update_inst(iid, {"selectField_mssa90q3": cat})
    if st == 200 or (isinstance(body, str) and '"success":true' in body):
        print(f"  [OK] {code} -> {cat}")
        ok_n += 1
    else:
        print(f"  [X] {code} -> {cat}: [{st}] {body}")
        fail_n += 1
    time.sleep(0.4)
print(f"成功 {ok_n} 失败 {fail_n}")

# ===== 3. 修正 MT002-2（代码含换行） =====
print(f"\n===== 修正 MT002-2 =====")
iid = inst.get("MT002-2\n25mg/1ml")
if iid:
    st, body = update_inst(iid, {"textfield_zKZ8Xu3y": "MT002-2", "textField_mss9egab": "25mg/1ml"})
    print(f"  更新代码+规格: [{st}] {body}")
else:
    print("  [!] 未找到 MT002-2 实例")
