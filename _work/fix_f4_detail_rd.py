# -*- coding: utf-8 -*-
"""F4 研发阶段版研发投入明细拆分：叙述式/单项式文本按"名称+金额"项拆成多行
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

def split_narrative(note):
    """叙述式文本 -> 多行子表；无法可靠拆 -> None"""
    s = note.strip()
    # 整条纯数字/纯数字+万 -> 保持单行
    if re.fullmatch(r"\d[\d,，.]*\s*万?元?", s):
        return None
    # 叙述历史（预算调整说明）-> 保持单行
    if "仅同意" in s or "故研发总投入" in s or "未予同意" in s:
        return None
    # 括号内容先保护（防逗号切断括注）
    parens = re.findall(r"（[^）]*）", s)
    s2 = s
    for i, p in enumerate(parens):
        s2 = s2.replace(p, f"__P{i}__", 1)
    # 分隔符：、；/。以及"逗号+空格"（千位分隔逗号后无空格，不会误切）
    segs = re.split(r"[、；/。]|\n|,\s+|，\s*", s2)
    rows = []
    for seg in segs:
        seg = seg.strip().strip("。：:，, ")
        if not seg:
            continue
        # 提取"名称 + 数字（万/万元）"
        m = re.search(r"^(.*?)([\d,，.]+)\s*万?元?", seg)
        if not m:
            if re.fullmatch(r"\d[\d,，.]*\s*万?元?", seg):
                continue
            rows.append({"textField_mssjr33l": seg})
            continue
        name = m.group(1).strip().strip("：:，,、 ")
        val = float(m.group(2).replace(",", "").replace("，", ""))
        # 纯数字片段（无数值名，如"1072.38万"）-> 跳过
        if re.fullmatch(r"\d[\d,，.]*\s*万?元?", seg):
            continue
        # 名称含数字或以"按"结尾（如"欧美按6：4"比例叙述）-> 说明行
        if not name or re.search(r"\d", name) or name.endswith("按"):
            rows.append({"textField_mssjr33l": seg})
            continue
        # 括注（数字后的括号内容）并入名称
        suffix = seg[m.end():].strip()
        for i, p in enumerate(parens):
            if suffix.startswith(f"__P{i}__"):
                name += " " + p
                break
        if "扣除" in name:
            val = -val
        # 汇总行跳过（总投入/合计，且此前已有数字行）
        if ("总投入" in name or "合计" in name) and any("numberField_mssjr33k" in r for r in rows):
            continue
        name = re.sub(r"^包括[：:]?", "", name).strip()
        rows.append({"textField_mssjr33l": name, "numberField_mssjr33k": val})
    if not rows:
        return None
    # 只有说明行没有数字行 -> 保持单行（信息未增值）
    if all("numberField_mssjr33k" not in r for r in rows):
        return None
    # 无数值说明行移到末尾（Yida 表格组件：无数值行在前会被填入后行数值）
    rows = sorted(rows, key=lambda r: 1 if "numberField_mssjr33k" not in r else 0)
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

# 只处理研发阶段
todo = []
for ins in insts:
    if ins["pipe"] != "研发阶段":
        continue
    rows = split_narrative(ins["note"])
    if rows:
        todo.append({**ins, "rows": rows})

print(f"研发阶段有明细实例: {sum(1 for i in insts if i['pipe']=='研发阶段')} | 可拆: {len(todo)}")
print("=" * 90)
for t in todo:
    print(f"[{t['pipe']}] {t['code']} ({t['instId']})")
    print(f"  原文: {t['note'][:110].replace(chr(10), ' / ')}")
    for row in t["rows"]:
        print(f"    -> {row['textField_mssjr33l'][:45]} | {row.get('numberField_mssjr33k')}")

json.dump(todo, open(r"D:\project-PM\_work\f4_detail_rd_todo.json", "w", encoding="utf-8"),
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
