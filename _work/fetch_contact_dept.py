# -*- coding: utf-8 -*-
"""拉取化学药物研究所部门成员（带限流重试）"""
import json, time, urllib.request, urllib.error

token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def post(url, body, retry=5):
    for attempt in range(retry):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                r = json.loads(resp.read().decode())
        except Exception as e:
            r = {"errcode": -1, "errmsg": str(e)}
        if r.get("errcode") in (0, 22):   # 22=接口不存在，不用重试
            return r
        if r.get("errcode") in (88, 429, 90018, 90032, 5000):  # 限流
            time.sleep(3 + attempt * 2)
            continue
        return r
    return r

def sub_depts(dept_id):
    r = post(f"https://oapi.dingtalk.com/topapi/v2/department/listsub?access_token={token}",
             {"dept_id": dept_id})
    return [(d["dept_id"], d["name"]) for d in r.get("result", [])] if r.get("errcode") == 0 else []

def get_users(dept_id):
    r = post(f"https://oapi.dingtalk.com/topapi/v2/user/list?access_token={token}",
             {"dept_id": dept_id, "cursor": 0, "size": 100})
    if r.get("errcode") != 0:
        print(f"  !! {dept_id}: {r}")
        return []
    return r.get("result", {}).get("list", [])

# 目标：化学药物研究所 70254028 及其子部门
all_users = []
def walk(dept_id, name, depth=0):
    users = get_users(dept_id)
    print(f"{'  '*depth}{name}({dept_id}): {len(users)}人")
    for u in users:
        all_users.append({**u, "dept": name, "dept_id": dept_id})
    for d_id, n in sub_depts(dept_id):
        time.sleep(0.4)
        walk(d_id, n, depth + 1)

walk(70254028, "化学药物研究所")
print(f"\n共 {len(all_users)} 名成员")
with open(r"D:\project-PM\_work\contact_dept.json", "w", encoding="utf-8") as f:
    json.dump(all_users, f, ensure_ascii=False, indent=1)
print("已保存 _work\\contact_dept.json")
