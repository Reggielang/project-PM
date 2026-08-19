# -*- coding: utf-8 -*-
"""Task B 执行：写入 4 条明确的获批日期到 F4 数字字段"""
import json, sys, io, urllib.request, urllib.error, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"

F4_CODE = "selectField_mss9z58f"
F4_CN_NUM = "numberField_msy31oce"  # 中国获批时间
F4_US_NUM = "numberField_msy31ocf"  # 美国获批时间
F4_EU_NUM = "numberField_msy31ocg"  # 欧洲获批时间

def put(iid, fd):
    body = {"formUuid": F4, "appType": APP, "systemToken": T, "userId": U,
            "formInstanceId": iid,
            "updateFormDataJson": json.dumps(fd)}
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=json.dumps(body).encode(), method="PUT",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

# 4 条可写入的记录（从解析结果）
writes = [
    {"code": "TE069", "cn": 20241029, "us": None, "eu": 20240212},
    {"code": "AM059", "cn": 20241122, "us": None, "eu": None},
    {"code": "CY018", "cn": 20240820, "us": 20241219, "eu": None},
    {"code": "FL058", "cn": None, "us": 20260220, "eu": None},
]

# 拉 F4 实例找 iid
def search(fid, page, size=100):
    body = json.dumps({"formUuid": fid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

all_rows = []
p = 1
while True:
    o = search(F4, p); all_rows += o.get("data", [])
    if len(o.get("data", [])) < 100: break
    p += 1

code_to_iid = {}
for it in all_rows:
    fd = it.get("formData") or {}
    code = str(fd.get(F4_CODE) or "").strip()
    code_to_iid[code] = it.get("formInstanceId")

print(f"F4 总实例 {len(all_rows)}，准备写入 {len(writes)} 条\n")

ok = fail = 0
for w in writes:
    iid = code_to_iid.get(w["code"])
    if not iid:
        print(f"✗ {w['code']}: 未找到实例")
        fail += 1
        continue

    fd = {}
    if w["cn"]: fd[F4_CN_NUM] = w["cn"]
    if w["us"]: fd[F4_US_NUM] = w["us"]
    if w["eu"]: fd[F4_EU_NUM] = w["eu"]

    print(f"  {w['code']}: 中国={w['cn']} 美国={w['us']} 欧洲={w['eu']}")
    st, msg = put(iid, fd)
    if st == 200:
        print(f"    ✓ PUT 200")
        ok += 1
    else:
        print(f"    ✗ PUT {st}: {msg}")
        fail += 1
    time.sleep(0.1)

print(f"\n写入完成：成功 {ok}，失败 {fail}")

# 回读验证
time.sleep(1)
all_v = []
p = 1
while True:
    o = search(F4, p); all_v += o.get("data", [])
    if len(o.get("data", [])) < 100: break
    p += 1

ok_v = 0
for w in writes:
    iid = code_to_iid.get(w["code"])
    it = next((x for x in all_v if x.get("formInstanceId") == iid), None)
    if not it:
        print(f"  回读 {w['code']}: 未找到")
        continue
    fd = it.get("formData") or {}
    cn_v = fd.get(F4_CN_NUM)
    us_v = fd.get(F4_US_NUM)
    eu_v = fd.get(F4_EU_NUM)
    match = (cn_v == w["cn"] and us_v == w["us"] and eu_v == w["eu"])
    if match:
        ok_v += 1
        print(f"  ✓ {w['code']}: 中国={cn_v} 美国={us_v} 欧洲={eu_v}")
    else:
        print(f"  ✗ {w['code']}: 期望 中{w['cn']}/美{w['us']}/欧{w['eu']}, 实际 中{cn_v}/美{us_v}/欧{eu_v}")

print(f"\n回读验证 {ok_v}/{len(writes)} 通过")
