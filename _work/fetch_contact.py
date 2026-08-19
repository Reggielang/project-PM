# -*- coding: utf-8 -*-
"""拉取全量通讯录：递归部门 + 部门成员（只读）"""
import json, time, urllib.request, urllib.error

token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]
BASE = f"https://oapi.dingtalk.com/topapi/v2/department/listsub?access_token={token}"

def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode())

def get_depts(dept_id=1):
    """递归获取部门树"""
    out = []
    r = post(BASE, {"dept_id": dept_id})
    if r.get("errcode") != 0:
        print(f"  部门列表错误: {r}")
        return out
    for d in r.get("result", []):
        out.append((d["dept_id"], d["name"]))
        out.extend(get_depts(d["dept_id"]))
        time.sleep(0.3)
    return out

def get_users(dept_id):
    """获取部门成员详情（含 userId/姓名/手机）"""
    for api in ("topapi/v2/user/list", "topapi/v2/user/listsimple"):
        r = post(f"https://oapi.dingtalk.com/{api}?access_token={token}",
                 {"dept_id": dept_id, "cursor": 0, "size": 100})
        if r.get("errcode") == 0:
            return r.get("result", {}).get("list", []), api
        if r.get("errcode") != 22:  # 22=接口不存在，继续试下一个
            print(f"  用户列表错误[{api}]: {r}")
    return [], "?"

print("=== 拉取部门树 ===")
depts = get_depts()
print(f"共 {len(depts)} 个部门")
users = []
for dept_id, name in depts:
    lst, api = get_users(dept_id)
    for u in lst:
        users.append({**u, "dept_name": name})
    if lst:
        print(f"  {name}({dept_id}): {len(lst)}人 [api={api.split('/')[-1]}]")
    time.sleep(0.3)

print(f"\n共 {len(users)} 名成员")
with open(r"D:\project-PM\_work\contact.json", "w", encoding="utf-8") as f:
    json.dump({"depts": depts, "users": users}, f, ensure_ascii=False, indent=1)
print("已保存 _work\\contact.json")
