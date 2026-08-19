# -*- coding: utf-8 -*-
"""提取每个代码的制剂项目阶段和原料药项目阶段（分别映射），批量更新宜搭"""
import json, os, time, urllib.request, urllib.error, openpyxl, collections

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"

src = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))
report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
inst = {o["code"]: o["instId"] for o in report["ok"]}

def get_token():
    cache = json.load(open(TOKEN_FILE, encoding="utf-8"))
    if cache.get("expire", 0) > time.time() + 300:
        return cache["token"]
    body = json.dumps({"appKey": "dingjlsz2ww1kcuhp0rt", "appSecret": "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"}).encode()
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

def norm(v):
    if v is None: return None
    s = str(v).strip()
    return None if s in ("N/A", "NA", "/", "") else s

def find_row(code, sheet_name, code_col):
    for r in src[sheet_name]["rows"]:
        v = norm(r.get(code_col))
        if v and (v == code or v.split("\n")[0].strip() == code.split("\n")[0].strip()):
            return r
    return None

def simple(v):
    return v is not None and "\n" not in v and len(v) <= 15

# 提取两种阶段
results = []
wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]

for r in range(2, ws.max_row + 1):
    code = norm(ws.cell(r, 1).value)
    if not code: continue

    # 制剂项目阶段
    zj_stage, zj_src = None, None
    rr = find_row(code, "制剂已获批 ", "B")
    if rr:
        v = norm(rr.get("I"))
        if v:
            zj_stage = "已获批"; zj_src = "制剂已获批"
    if not zj_stage:
        rr = find_row(code, "制剂（待）已申报（整合）", "A")
        if rr:
            v = norm(rr.get("T"))
            if v: zj_stage = v; zj_src = "制剂待申报"
    if not zj_stage:
        rr = find_row(code, "制剂研发阶段 ", "B")
        if rr:
            q = norm(rr.get("Q")); u = norm(rr.get("U"))
            if simple(q): zj_stage = q; zj_src = "制剂研发.Q"
            elif simple(u): zj_stage = u; zj_src = "制剂研发.U"
            else:
                # 复杂长文本取首行有意义的部分或留空
                if q: zj_stage = "(复杂)"

    # 原料药项目阶段
    yly_stage, yly_src = None, None
    rr = find_row(code, "原料药已获批 ", "B")
    if rr:
        v = norm(rr.get("D"))
        if v and v != "原料药研发阶段":
            yly_stage = v; yly_src = "原料药已获批"
    if not yly_stage:
        rr = find_row(code, "原料药、辅料（待）已申报", "B")
        if rr:
            v = norm(rr.get("F"))
            if v and v != "原料药项目阶段":
                yly_stage = v; yly_src = "原料药待申报.F"
            else:
                v = norm(rr.get("L"))
                if v and "一所补充" not in str(v):
                    yly_stage = v; yly_src = "原料药待申报.L"
    if not yly_stage:
        rr = find_row(code, "原料药、辅料研发阶段", "B")
        if rr:
            d = norm(rr.get("D")); f = norm(rr.get("F"))
            # 优先取有意义值
            if d and "研发阶段" not in str(d) and "项目已暂停" not in str(d):
                yly_stage = d; yly_src = "原料药研发.D"
            elif f and "原料药研发阶段" not in str(f):
                yly_stage = f; yly_src = "原料药研发.F"

    results.append({"code": code, "zj_stage": zj_stage, "yly_stage": yly_stage})

print("=== 制剂项目阶段分布 ===")
zj_cnt = collections.Counter()
for x in results:
    if x["zj_stage"]: zj_cnt[x["zj_stage"]] += 1
for k, v in zj_cnt.most_common():
    print(f" {k!r}: {v}")

print(f"\n=== 原料药项目阶段分布 (有值={sum(1 for x in results if x['yly_stage'])}) ===")
yly_cnt = collections.Counter()
for x in results:
    if x["yly_stage"]: yly_cnt[x["yly_stage"]] += 1
for k, v in yly_cnt.most_common():
    print(f" {k!r}: {v}")

print(f"\n=== 两者皆无: {[x['code'] for x in results if not x['zj_stage'] and not x['yly_stage']]} ===")

# 批量更新：先试探更新几个不同值
print("\n=== 试探更新(1条每种值) ===")
FIELD_ZJ = "selectField_msy1vtjj"   # 制剂项目阶段
FIELD_YLY = "selectField_mssc233l"   # 原料药项目阶段

def update(inst_id, data):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "formInstanceId": inst_id,
        "updateFormDataJson": json.dumps(data, ensure_ascii=False),
    }, ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]

# 试探不同值
probe_vals = {
    "制剂": ["已获批", "研发中", "处方工艺开发中", "完成PV", "专业审评中", "待启动", "技术转移进行中"],
    "原料药": ["已转A", "完成PV", "PV完成", "工艺开发", "研发中", "待启动"],
}
# 用 PE003(制剂=已获批) 测制剂阶段；用 AZ004-A(原料药=已转A) 测原料药阶段
for code, zj_s, yly_s in [
    ("PE003", "已获批", None),
    ("LA114", "完成PV", None),
    ("HY-1022", "FDA咨询已提交", None),
    ("AV319", "待启动", None),
    ("AZ004-A", None, "已转A"),
    ("GO086-1-F-1", None, "PV完成"),
    ("FD242-A", None, "研发中"),
]:
    iid = inst.get(code)
    if not iid:
        print(f" {code}: 无实例ID")
        continue
    data = {}
    if zj_s: data[FIELD_ZJ] = zj_s
    if yly_s: data[FIELD_YLY] = yly_s
    st, body = update(iid, data)
    flag = "OK" if st == 200 else f"ERR_{st}"
    print(f" {code} zj={zj_s!r} yly={yly_s!r}: [{flag}] {body[:100]}")
    time.sleep(0.4)

json.dump(results, open(r"D:\project-PM\_work\two_phases.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
