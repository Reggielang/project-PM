# -*- coding: utf-8 -*-
"""删除本次重复提交的 10 条实例（保留 2026-08-14 原有记录）"""
import json, time, urllib.request, urllib.error

APP = "APP_Z82Q76RIM52DIQE84XEB"
FORM = "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1"
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"
token = json.load(open(r"D:\project-PM\_work\token.json", encoding="utf-8"))["token"]

# 本次重复提交的实例（2026-08-17T14:05Z 创建）
DUP_INSTS = {
    "AZ004": "FINST-GOD667C1LXE8ZQRGJ59QB8BGIL5P2AOJXTWSM2F",
    "CR287": "FINST-7PD66GC17VE8C6ZENFZ24C11BL1H2L8JYTWSMDW1",
    "DO011": "FINST-JCD66ZC191B8JYKROSR65A24FHTY2G5JXTWSMDIU",
    "GO086-1（中英加）": "FINST-9IC66X71DSB8JC4XK8MJ59LBXGBG2NPIYTWSM2CD",
    "GO086（中美英加）": "FINST-DSE66Y81JWE8O6Q7KG4OS7XW0KO43H7IYTWSMKF1",
    "HY-1022": "FINST-JM866PC1PJD8JDANKW0ET6FJIHC03ESJYTWSMLX6",
    "HY-2003-X1": "FINST-2MB66TA1N2F86H16JROKW7PJ71S134I8YTWSMN1",
    "LA114": "FINST-B9H668D1DWE852TIHEF7786BDFQM3O19YTWSMJG1",
    "NU243": "FINST-7WG66R71TWE8QC3PLX0E34NEOMFG3HK9YTWSMV8",
    "PE003": "FINST-F1A663810XE8SVP2IF7RF62M4RYX37KIXTWSMDG5",
}

def delete_inst(inst_id):
    body = json.dumps({
        "formUuid": FORM, "appType": APP, "systemToken": SYSTEM_TOKEN, "userId": USER_ID,
        "formInstanceId": inst_id,
    }, ensure_ascii=False).encode()
    req = urllib.request.Request("https://api.dingtalk.com/v1.0/yida/forms/instances",
                                 data=body, method="DELETE",
                                 headers={"Content-Type": "application/json",
                                          "x-acs-dingtalk-access-token": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]

ok_n = fail_n = 0
for code, iid in DUP_INSTS.items():
    st, body = delete_inst(iid)
    if st == 200:
        ok_n += 1
        print(f"  [OK] 已删重复: {code} ({iid[:20]}...)")
    else:
        fail_n += 1
        print(f"  [X] {code}: [{st}] {body}")
    time.sleep(0.3)
print(f"\n删除重复: 成功 {ok_n} 失败 {fail_n}")
