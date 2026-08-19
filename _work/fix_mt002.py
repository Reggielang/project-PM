# -*- coding: utf-8 -*-
"""纠正 MT002-2：删除研发表实例，重建已获批实例（用户确认：源文件已获批表才有 MT002-2）"""
import json, time, urllib.request, urllib.error
from datetime import datetime

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

def api(method, url, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:400]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]

# 1) 删除研发表 MT002-2（保留错误的实例）
st, b = api("DELETE", "https://api.dingtalk.com/v1.0/yida/forms/instances",
            {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
             "formInstanceId": "FINST-3MA66T812YE8FELULNAC35IAHK5A3KXEYTWSM602"})
print(f"1) 删除研发表 MT002-2: [{st}] {b}")

# 2) 重建已获批 MT002-2（源数据：行32 代码=MT002-2、规格=25mg/1ml、类别=抗肿瘤及肿瘤相关、立项=2021-04-01）
ts = int(datetime.strptime("2021-04-01", "%Y-%m-%d").timestamp() * 1000)
fd = {
    "textfield_zKZ8Xu3y": "MT002-2",
    "textfield_82iteo3G": "预充式甲氨蝶呤注射液",
    "dateField_mssrfx7c": ts,
    "selectField_mssa90q3": "抗肿瘤及肿瘤相关",
    "textField_mss9egab": "25mg/1ml",
}
st, b = api("POST", "https://api.dingtalk.com/v1.0/yida/forms/instances",
            {"formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
             "formDataJson": json.dumps(fd, ensure_ascii=False)})
print(f"2) 重建已获批 MT002-2: [{st}] {b}")
