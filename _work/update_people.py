# -*- coding: utf-8 -*-
"""更新 F1 负责人/科室：python update_people.py --test <代码> 试单条；无参数全量"""
import json, sys, time, urllib.request, urllib.error, openpyxl

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
TOKEN_FILE = r"D:\project-PM\_work\token.json"
INST = "FINST-OO866VA1DUE862S8MDA1MAKUEWIX2U5YXTWSM5C1"

# 姓名 -> userId（已确认）
NAME_UID = {
    "罗桂林": "15555042817461037", "刘慕华": "16032859630228733", "范刘春": "16188204980012569",
    "刘劲菲": "15582455134652621", "刘云龙": "121748353726646366", "李二永": "025929406526065658",
    "李瑞如": "15746778252119766", "颜易凤": "146515444886", "刘厦": "16545796260156603",
    "张丽君": "1635824968843774", "徐彬": "15948931301169770", "毛亚琴": "15594778730282362",
    "张峰": "15620471197131586", "李彬": "121748353726635898", "李尔特": "065506080226174643",
    "吴琳": "0762612533697983", "杨玉容": "103711272526379960", "何璇": "15541768913712449",
    "文倩": "1900664368826242", "张西彪": "16273766595826504", "苟瑜": "15757923373835086",
    "李周阳": "15594778308779914",
    # 用户确认的映射
    "刘夏": "16545796260156603",   # = 刘厦
    "张瑜": "1572856092292790",    # = 张瑜1
    "李瑞茹": "15746778252119766", # = 李瑞如
}
# 科室 -> 部门ID
DEPT_ID = {"一室": 116234431, "二室": 116381451, "三室": 116383363, "四室": 123150148}

token = json.load(open(TOKEN_FILE, encoding="utf-8"))["token"]
report = json.load(open(r"D:\project-PM\_work\submit_report.json", encoding="utf-8"))
inst = {o["code"]: o["instId"] for o in report["ok"]}

def update_inst(iid, data_dict):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "formInstanceId": iid,
        "updateFormDataJson": json.dumps(data_dict, ensure_ascii=False),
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

def build_updates(ws):
    """收集每条记录需要的更新（负责人/科室）"""
    rows = []
    for r in range(2, ws.max_row + 1):
        code = ws.cell(r, 1).value
        if not code:
            continue
        code = str(code).strip()
        iid = inst.get(code)
        if not iid:
            continue
        data = {}
        p = ws.cell(r, 8).value
        if p and str(p).strip() not in ("待定",):
            uid = NAME_UID.get(str(p).strip())
            if uid:
                data["employeefield_UKJN0pZ6"] = [uid]
            else:
                print(f"  !! {code} 负责人 {p!r} 无映射")
        d = ws.cell(r, 20).value
        if d and str(d).strip() not in ("待定",):
            did = DEPT_ID.get(str(d).strip())
            if did:
                data["departmentSelectField_mss9egam"] = [str(did)]
            else:
                print(f"  !! {code} 科室 {d!r} 无映射")
        if data:
            rows.append((code, iid, data))
    return rows

wb = openpyxl.load_workbook(r"D:\project-PM\assets\补充文件\F1-项目主数据表_补充_20260817.xlsx")
ws = wb["数据"]
rows = build_updates(ws)

if "--test" in sys.argv:
    code = sys.argv[sys.argv.index("--test") + 1]
    item = next((x for x in rows if x[0] == code), None)
    if not item:
        print(f"未找到 {code}（或该行无负责人/科室）"); raise SystemExit
    st, body = update_inst(item[1], item[2])
    print(f"[TEST] {item[0]}: {item[2]} -> [{st}] {body}")
    raise SystemExit

print(f"共 {len(rows)} 条待更新")
ok = fail = 0
for code, iid, data in rows:
    st, body = update_inst(iid, data)
    if st == 200:
        ok += 1
        print(f"  [OK] {code}: {data}")
    else:
        fail += 1
        print(f"  [X] {code}: [{st}] {body}")
    time.sleep(0.3)
print(f"\n成功 {ok} 失败 {fail}")
