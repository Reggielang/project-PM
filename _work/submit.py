# -*- coding: utf-8 -*-
"""提交 F1 补充文件数据到宜搭表单（单条测试模式）"""
import json, os, time, sys, urllib.request, urllib.error, openpyxl
from datetime import datetime

def to_ts(text):
    """'2021-04-01' 或 '2021-04-01 12:00:00' -> 毫秒时间戳(本地时区)；解析失败返回 None"""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return int(datetime.strptime(str(text).strip(), fmt).timestamp() * 1000)
        except ValueError:
            continue
    return None

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
APP_KEY = "dingjlsz2ww1kcuhp0rt"
APP_SECRET = "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"
TOKEN_FILE = r"D:\project-PM\_work\token.json"

# F1 补充文件列号(1-based) -> 宜搭 fieldId
COL_MAP = {
    1: "textfield_zKZ8Xu3y",            # 项目代码
    2: "textfield_82iteo3G",            # 产品名称
    3: "textField_msskv4aq",            # 英文名称
    4: "dateField_mssrfx7c",            # 立项通过时间
    5: "selectField_mssa90q3",          # 产品类别
    6: "radioField_mss9ega9",           # 项目类型
    7: "selectField_mssc233l",          # 项目阶段
    8: "employeefield_UKJN0pZ6",        # 项目负责人
    9: "textField_mss9ega8",            # 剂型
    10: "textField_mss9egab",           # 规格
    11: "textField_mss9egac",           # 适应症
    12: "textField_mss9egad",           # 批量
    13: "textField_mss9egae",           # 注册分类
    14: "textField_mss9egaf",           # 包材
    15: "textField_mss9egag",           # 专利
    16: "textareaField_mss9egah",       # 原料药外购货源情况
    17: "textareaField_mss9egai",       # 技术要点
    18: "textareaField_mss9egaj",       # 成功标准
    19: "textareaField_mss9egak",       # 关注要点及风险点
    20: "departmentSelectField_mss9egam",  # 项目负责科室
    21: "employeeField_mss9egan",       # 团队成员
    22: "dateField_mss9egap",           # 总体进度目标-处方工艺
    23: "dateField_mss9egaq",           # 总体进度目标-非临床研究
    24: "dateField_mss9egar",           # 总体进度目标-临床研究
    25: "dateField_mss9egas",           # 总体进度目标-工艺验证
    26: "dateField_mss9egat",           # 总体进度目标-注册申报
    27: "dateField_mss9egau",           # 总体进度目标-发补回复
    28: "dateField_mss9egav",           # 总体进度目标-产品获批
    29: "numberField_mss9egb1",         # 总周期(月)
    30: "numberField_mss9egaw",         # 立项总预算
    31: "numberField_mss9egax",         # 年度预算-2025
    32: "numberField_mss9egay",         # 年度预算-2026
    33: "numberField_mss9egaz",         # 年度预算-2027
    34: "numberField_mss9egb0",         # 年度预算-2028
}
# 组件类型（用于值转换）
DATE_FIELDS = {"dateField_mssrfx7c", "dateField_mss9egap", "dateField_mss9egaq",
               "dateField_mss9egar", "dateField_mss9egas", "dateField_mss9egat",
               "dateField_mss9egau", "dateField_mss9egav"}
NUM_FIELDS = {"numberField_mss9egb1", "numberField_mss9egaw", "numberField_mss9egax",
              "numberField_mss9egay", "numberField_mss9egaz", "numberField_mss9egb0"}

def get_token():
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, encoding="utf-8") as f:
            cache = json.load(f)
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
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump({"token": token, "expire": time.time() + obj.get("expireIn", 7200) - 60}, f)
    return token

def row_to_formdata(ws, r):
    """F1 行 -> formDataJson 字典"""
    fd = {}
    for col, fid in COL_MAP.items():
        v = ws.cell(r, col).value
        if v is None or (isinstance(v, str) and v.strip() == ""):
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if fid in DATE_FIELDS:                       # 日期 -> 毫秒时间戳
            ts = to_ts(v)
            if ts is None:
                print(f"  !! 日期无法解析: {v!r}")
                continue
            v = ts
        elif fid in NUM_FIELDS:                      # 数字
            try:
                v = float(str(v).replace(",", ""))
                v = int(v) if v.is_integer() else v
            except ValueError:
                continue
        elif isinstance(v, (int, float)):
            v = str(v)
        fd[fid] = v
    return fd

def save_form_data(token, form_data):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN,
        "userId": USER_ID, "formDataJson": json.dumps(form_data, ensure_ascii=False),
    }, ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

def main():
    code = sys.argv[1] if len(sys.argv) > 1 else "MT002-1"
    wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
    ws = wb["数据"]
    r = None
    for i in range(2, ws.max_row + 1):
        if ws.cell(i, 1).value == code:
            r = i; break
    if r is None:
        print(f"未找到 {code}"); return
    fd = row_to_formdata(ws, r)
    print(f"提交 {code}: {json.dumps(fd, ensure_ascii=False)}")
    token = get_token()
    try:
        resp = save_form_data(token, fd)
        print(f"[返回] {json.dumps(resp, ensure_ascii=False)}")
    except urllib.error.HTTPError as e:
        print(f"[{e.code}] {e.read().decode()[:800]}")

if __name__ == "__main__":
    main()
