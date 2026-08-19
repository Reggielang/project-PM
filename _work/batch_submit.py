# -*- coding: utf-8 -*-
"""F1 全量批量提交宜搭：类别映射 dry-run + 提交 + 汇总报告"""
import json, os, time, urllib.request, urllib.error, openpyxl, collections
from datetime import datetime

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
APP_KEY = "dingjlsz2ww1kcuhp0rt"
APP_SECRET = "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"
TOKEN_FILE = r"D:\project-PM\_work\token.json"
SKIP_CODES = {"MT002-1"}  # 测试记录已在库，跳过避免重复

# 宜搭 selectField_mssa90q3 选项（取自表单设计器 JSON，截断部分未知）
CATEGORY_OPTIONS = {"抗肿瘤及肿瘤相关", "抗感染", "眼科", "妇科", "血液", "消化系统及代谢",
                    "子宫内膜异位症", "心血管系统", "精神神经", "内分泌"}

COL_MAP = {
    1: "textfield_zKZ8Xu3y", 2: "textfield_82iteo3G", 3: "textField_msskv4aq",
    4: "dateField_mssrfx7c", 5: "selectField_mssa90q3", 7: "selectField_mssc233l",
    9: "textField_mss9ega8", 10: "textField_mss9egab", 11: "textField_mss9egac",
    12: "textField_mss9egad", 13: "textField_mss9egae", 14: "textField_mss9egaf",
    15: "textField_mss9egag", 16: "textareaField_mss9egah", 17: "textareaField_mss9egai",
    18: "textareaField_mss9egaj", 19: "textareaField_mss9egak",
    22: "dateField_mss9egap", 23: "dateField_mss9egaq", 24: "dateField_mss9egar",
    25: "dateField_mss9egas", 26: "dateField_mss9egat", 27: "dateField_mss9egau",
    28: "dateField_mss9egav", 29: "numberField_mss9egb1", 30: "numberField_mss9egaw",
    31: "numberField_mss9egax", 32: "numberField_mss9egay", 33: "numberField_mss9egaz",
    34: "numberField_mss9egb0",
}
DATE_FIELDS = {"dateField_mssrfx7c", "dateField_mss9egap", "dateField_mss9egaq",
               "dateField_mss9egar", "dateField_mss9egas", "dateField_mss9egat",
               "dateField_mss9egau", "dateField_mss9egav"}
NUM_FIELDS = {"numberField_mss9egb1", "numberField_mss9egaw", "numberField_mss9egax",
              "numberField_mss9egay", "numberField_mss9egaz", "numberField_mss9egb0"}
# 本次留空字段：6项目类型、8项目负责人、20项目负责科室、21团队成员（无 userId/部门ID 映射）；7项目阶段（选项未知）
SKIP_COLS = {6, 8, 20, 21, 7}

def to_ts(text):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return int(datetime.strptime(str(text).strip(), fmt).timestamp() * 1000)
        except ValueError:
            continue
    return None

def get_token():
    if os.path.exists(TOKEN_FILE):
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
    if not token:
        raise RuntimeError(f"获取token失败: {obj}")
    json.dump({"token": token, "expire": time.time() + obj.get("expireIn", 7200) - 60},
              open(TOKEN_FILE, "w", encoding="utf-8"))
    return token

def map_category(v):
    """类别映射：精确命中 -> (值, '精确'); 去'用药'后缀命中 -> (值,'去后缀'); 否则 (None,'未匹配')"""
    v = str(v).strip()
    if v in CATEGORY_OPTIONS:
        return v, "精确"
    if v.endswith("用药") and v[:-2] in CATEGORY_OPTIONS:
        return v[:-2], "去后缀"
    return None, "未匹配"

def build_formdata(ws, r, cat_value):
    fd = {}
    for col, fid in COL_MAP.items():
        if col in SKIP_COLS:
            continue
        v = ws.cell(r, col).value
        if v is None or (isinstance(v, str) and v.strip() == ""):
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if fid in DATE_FIELDS:
            ts = to_ts(v)
            if ts is None:
                continue
            v = ts
        elif fid in NUM_FIELDS:
            try:
                v = float(str(v).replace(",", ""))
                v = int(v) if v.is_integer() else v
            except ValueError:
                continue
        elif isinstance(v, (int, float)):
            v = str(v)
        fd[fid] = v
    if cat_value:
        fd["selectField_mssa90q3"] = cat_value
    return fd

def save_form_data(token, fd, retries=1):
    body = json.dumps({"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
                       "userId": USER_ID, "formDataJson": json.dumps(fd, ensure_ascii=False)},
                      ensure_ascii=False).encode()
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                         data=body, method="POST",
                                         headers={"Content-Type": "application/json",
                                                  "x-acs-dingtalk-access-token": token})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if attempt < retries and e.code in (429, 500, 502, 503, 504):
                time.sleep(2)
                continue
            return {"HTTPError": e.code, "body": e.read().decode()[:500]}
        except Exception as e:
            if attempt < retries:
                time.sleep(2)
                continue
            return {"Error": str(e)}

def main():
    wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
    ws = wb["数据"]

    # ===== 1. dry-run：类别映射预计算 =====
    rows = []
    cat_stat = collections.Counter()
    unmatched = collections.defaultdict(list)
    for r in range(2, ws.max_row + 1):
        code = ws.cell(r, 1).value
        if not code:
            continue
        code = str(code).strip()
        cat_raw = ws.cell(r, 5).value
        cat_value, cat_kind = (None, "无值")
        if cat_raw not in (None, ""):
            cat_value, cat_kind = map_category(cat_raw)
            cat_stat[cat_kind] += 1
            if cat_kind == "未匹配":
                unmatched[str(cat_raw).strip()].append(code)
        rows.append({"r": r, "code": code, "cat": cat_value, "cat_kind": cat_kind})

    print(f"===== dry-run 类别映射 (140条) =====")
    print(f"精确匹配: {cat_stat.get('精确', 0)}  |  去后缀匹配: {cat_stat.get('去后缀', 0)}  |  无值: {cat_stat.get('无值', 0)}  |  未匹配: {cat_stat.get('未匹配', 0)}")
    if unmatched:
        print(f"\n未匹配类别清单（需你补充）:")
        for cat, codes in sorted(unmatched.items()):
            print(f"  {cat!r}: {len(codes)}条  e.g. {codes[:3]}")
    print(f"\n去后缀映射明细:")
    for r in range(2, ws.max_row + 1):
        raw = ws.cell(r, 5).value
        if raw not in (None, "") and str(raw).strip().endswith("用药"):
            cv, ck = map_category(raw)
            if ck == "去后缀":
                print(f"  {str(raw).strip()} -> {cv}")

    # ===== 2. 批量提交 =====
    print(f"\n===== 批量提交 =====")
    token = get_token()
    ok, fail = [], []
    for item in rows:
        code = item["code"]
        if code in SKIP_CODES:
            print(f"  跳过(已在库): {code}")
            continue
        fd = build_formdata(ws, item["r"], item["cat"])
        if not fd:
            fail.append({"code": code, "err": "无任何可提交字段"})
            continue
        resp = save_form_data(token, fd)
        if "result" in resp:
            ok.append({"code": code, "instId": resp["result"]})
            print(f"  [OK] {code} -> {resp['result'][:20]}...")
        else:
            fail.append({"code": code, "err": json.dumps(resp, ensure_ascii=False)})
            print(f"  [X] {code} -> {resp}")
        time.sleep(0.3)

    print(f"\n===== 汇总 =====")
    print(f"成功: {len(ok)}  失败: {len(fail)}")
    if fail:
        print("失败明细:")
        for f in fail:
            print(f"  {f['code']}: {f['err'][:200]}")
    json.dump({"ok": ok, "fail": fail, "unmatched": {k: v for k, v in unmatched.items()}},
              open(r"D:\project-PM\_work\submit_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("报告已保存: _work\\submit_report.json")

if __name__ == "__main__":
    main()
