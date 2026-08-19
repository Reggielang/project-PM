# -*- coding: utf-8 -*-
"""Task B（保守版）：F4 市场阶段长文本中提取获批日期，写入 3 个新数字字段
策略：
  - 只写 NumberField（中国/美国/欧洲获批时间），不碰 SelectField（市场阶段）
  - 能明确归因到某国的日期才写，模糊的跳过
  - 日期格式：YYYYMMDD 整数（如 20241029）
"""
import json, sys, io, urllib.request, urllib.error, time, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

APP = "APP_Z82Q76RIM52DIQE84XEB"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
tok = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"

F4_CODE = "selectField_mss9z58f"
F4_TYPE = "radioField_msr3ti4m"
F4_CN_SEL = "selectField_mssdigav"
F4_US_SEL = "selectField_mssdigaw"
F4_EU_SEL = "selectField_mssdigax"
F4_CN_NUM = "numberField_msy31oce"  # 中国获批时间
F4_US_NUM = "numberField_msy31ocf"  # 美国获批时间
F4_EU_NUM = "numberField_msy31ocg"  # 欧洲获批时间

DATE_RE = re.compile(r'(\d{4})[-./](\d{1,2})[-./](\d{1,2})')

def parse_text(text):
    """解析多市场长文本，返回 {cn: date_int|None, us: date_int|None, eu: date_int|None}
    规则：
      - 跳过含 EOP 的行（EOP 不是获批日期）
      - 同一国家多个日期 → 跳过（模糊）
      - 只提取明确的获批日期
    """
    result = {'cn': None, 'us': None, 'eu': None}
    if not text or len(text) < 3:
        return result

    # 按行解析，先收集每个国家的日期
    country_dates = {'cn': [], 'us': [], 'eu': []}

    for raw_line in text.replace('\r', '').split('\n'):
        line = raw_line.strip()
        if not line:
            continue

        # 跳过含 EOP 的行
        if 'EOP' in line:
            continue

        # 提取本行所有日期
        dates = DATE_RE.findall(line)
        if not dates:
            continue

        # 取第一个日期
        y, m, d = dates[0]
        date_int = int(f"{y}{m.zfill(2)}{d.zfill(2)}")

        # 判断国家归属
        country = None
        if any(kw in line for kw in ['CDE', '中国']):
            country = 'cn'
        elif any(kw in line for kw in ['US', 'USA', '美国']):
            country = 'us'
        elif any(kw in line for kw in ['UK', 'EU', 'IE', '欧洲', '葡萄牙', '法国', '爱尔兰', 'BG', 'DCP']):
            country = 'eu'

        if country:
            country_dates[country].append(date_int)

    # 只取有且仅有 1 个日期的国家
    for c in ['cn', 'us', 'eu']:
        if len(country_dates[c]) == 1:
            result[c] = country_dates[c][0]

    return result

def search(fid, page, size=100):
    body = json.dumps({"formUuid": fid, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": tok})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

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

def alli(fid):
    out = []; p = 1
    while True:
        o = search(fid, p); out += o.get("data", [])
        if len(o.get("data", [])) < 100: break
        p += 1
    return out

# 拉全部 F4
all_rows = alli(F4)
print(f"F4 总实例 {len(all_rows)}")

# 找 19 条有长文本的
targets = []
for it in all_rows:
    fd = it.get("formData") or {}
    cn = str(fd.get(F4_CN_SEL) or "").strip()
    us = str(fd.get(F4_US_SEL) or "").strip()
    eu = str(fd.get(F4_EU_SEL) or "").strip()
    code = str(fd.get(F4_CODE) or "").strip()
    iid = it.get("formInstanceId")

    # 有长文本的（非纯状态词）
    has_long = any(len(x) > 20 for x in [cn, us, eu])
    if has_long:
        parsed = parse_text(cn)  # 三个字段通常文本相同，用中国字段解析
        targets.append({"iid": iid, "code": code, "cn_text": cn[:60], "parsed": parsed})

print(f"长文本实例 {len(targets)} 条\n")

# 打印解析结果（不执行写入，先让用户确认）
print("解析结果（待确认）：")
print(f"{'代码':10s} | {'中国日期':10s} | {'美国日期':10s} | {'欧洲日期':10s} | 文本片段")
for t in targets:
    p = t["parsed"]
    cn_d = str(p['cn']) if p['cn'] else "—"
    us_d = str(p['us']) if p['us'] else "—"
    eu_d = str(p['eu']) if p['eu'] else "—"
    print(f"{t['code']:10s} | {cn_d:10s} | {us_d:10s} | {eu_d:10s} | {t['cn_text'][:40]}")

# 统计可写入的
writable = [t for t in targets if any(t["parsed"][k] for k in ['cn', 'us', 'eu'])]
print(f"\n可写入数字字段：{len(writable)} 条")
print(f"需人工处理：{len(targets) - len(writable)} 条")

# 保存解析结果供后续使用
json.dump(targets, open(r"D:\project-PM\_work\f4_date_parse.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n解析结果已保存到 f4_date_parse.json")
