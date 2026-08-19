# -*- coding: utf-8 -*-
"""F4 研发投入明细拆分：规则格式（①制剂研发费用/扣除PV/②原料药研发费用）拆成多行子表，其余保持单行
模式: preview 只解析打印；apply 执行 PUT 更新"""
import json, re, sys, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM_F4 = "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1"
T = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
U = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def api(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

def call(page, size=100):
    body = json.dumps({"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                       "userId": U, "currentPage": page, "pageSize": size}).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances/search",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())

NUM = re.compile(r"\d[\d,，.]*")
def get_num(seg, kw):
    i = seg.find(kw)
    if i < 0:
        return None
    m = NUM.search(seg[i + len(kw):i + len(kw) + 20])
    return float(m.group().replace(",", "").replace("，", "")) if m else None

def get_suffix(s, kw):
    """关键词后 25 字符内找"低于X万按照Y万评估"括注"""
    i = s.find(kw)
    if i < 0:
        return ""
    m = re.search(r"低于[\d，,.]+\s*万\s*按照[\d，,.]+\s*万\s*评估", s[i + len(kw):i + len(kw) + 25])
    return "（" + m.group(0) + "）" if m else ""

def split_detail(note):
    """规则格式文本 -> 多行子表；非规则格式 -> None（保持单行）"""
    s = note.strip()
    if "①" not in s or ("制剂研发费用" not in s and "制剂研发投入" not in s):
        return None
    if "原料药研发费用" not in s:
        return None
    # 剥离 PS 段后再检查额外费用子项（SU083 临床费用/PV费用、MT002-3 50mg/ml浓度等）
    body = re.split(r"PS[：:]", s)[0]
    extra_kw = ["临床费用", "临床前费用", "注册费用", "PV费用", "50mg/ml", "研发费用（注射笔"]
    for kw in extra_kw:
        if kw in body:
            return None
    zj = get_num(s, "制剂研发费用") or get_num(s, "制剂研发投入")
    kc = get_num(s, "扣除制剂PV领用成本")
    yly = get_num(s, "原料药研发费用")
    if zj is None:
        return None
    rows = []
    rows.append({"textField_mssjr33l": "制剂研发费用" + get_suffix(s, "制剂研发费用"),
                 "numberField_mssjr33k": zj})
    if kc is not None:
        rows.append({"textField_mssjr33l": "扣除制剂PV领用成本", "numberField_mssjr33k": -kc})
    if yly is not None:
        rows.append({"textField_mssjr33l": "原料药研发费用" + get_suffix(s, "原料药研发费用"),
                     "numberField_mssjr33k": yly})
    else:
        i = s.find("原料药研发费用")
        rest = s[i + len("原料药研发费用"):]
        note_txt = "原料药研发费用（" + rest.split("。")[0].split("\n")[0].strip("：:，,。 ") + "）"
        rows.append({"textField_mssjr33l": note_txt})
    # PS 段保留为说明行（截断到 ② 之前）
    m = re.search(r"PS[：:]([^①]*?)(?=\s*②|$)", s, re.S)
    if m and m.group(1).strip():
        rows.append({"textField_mssjr33l": "PS：" + m.group(1).strip()})
    return rows

# 拉取全部实例
insts = []
page = 1
while True:
    obj = call(page)
    for it in obj.get("data", []):
        fd = it.get("formData") or {}
        t = fd.get("tableField_mssjr33j")
        if not t or not t[0].get("textField_mssjr33l"):
            continue
        insts.append({
            "pipe": str(fd.get("radioField_msr3ti4m") or ""),
            "code": str(fd.get("selectField_mss9z58f") or "").strip(),
            "instId": it.get("formInstanceId"),
            "note": t[0]["textField_mssjr33l"],
            "num": t[0].get("numberField_mssjr33k"),
        })
    if len(obj.get("data", [])) < 100:
        break
    page += 1

todo = []
for ins in insts:
    rows = split_detail(ins["note"])
    if rows:
        todo.append({**ins, "rows": rows})
    else:
        ins["rows"] = None

print(f"实例总数: {len(insts)} | 可拆: {len(todo)} | 保持单行: {len(insts) - len(todo)}")
print("=" * 90)
for t in todo:
    print(f"[{t['pipe']}] {t['code']} ({t['instId']})")
    print(f"  原文: {t['note'][:100].replace(chr(10), ' / ')}")
    for row in t["rows"]:
        print(f"    -> {row['textField_mssjr33l'][:40]} | {row.get('numberField_mssjr33k')}")

json.dump(todo, open(r"D:\project-PM\_work\f4_detail_todo.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

if len(sys.argv) > 1 and sys.argv[1] == "apply":
    print("\n=== 执行 PUT 更新 ===")
    ok = fail = 0
    for t in todo:
        body = {"formUuid": FORM_F4, "appType": APP, "systemToken": T,
                "userId": U, "formInstanceId": t["instId"],
                "updateFormDataJson": json.dumps({"tableField_mssjr33j": t["rows"]})}
        st, resp = api("PUT", "https://api.dingtalk.com/v1.0/yida/forms/instances", body)
        if st == 200:
            ok += 1
            print(f"[OK] {t['pipe']} {t['code']}")
        else:
            fail += 1
            print(f"[FAIL] {t['pipe']} {t['code']}: {resp}")
        time.sleep(0.3)
    print(f"完成: OK {ok} / FAIL {fail}")
