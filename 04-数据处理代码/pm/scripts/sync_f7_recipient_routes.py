# -*- coding: utf-8 -*-
"""将宜搭“导出F7”推送人校正为最新 F1 项目负责人。

默认只做只读预检；只有显式传入 ``--apply`` 才会写入宜搭。脚本按项目代码
将 F1 与“后台推送人ID”表单关联，每次 PUT 后都会重新读取实例验证，避免宜搭
接口返回 200 但 EmployeeField 静默丢弃的情况。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from etl import build_client  # noqa: E402
from yida.forms import TABLES  # noqa: E402


PUSH_RECIPIENT_FORM_UUID = "FORM-83D030CFDE59496E92E0A916E2B5CF37NK7L"
F1_CODE_FIELD = "textfield_zKZ8Xu3y"
F1_OWNER_FIELD = "employeeField_msypobk8"
RECIPIENT_FIELD = "employeeField_mt6o071d"
RECIPIENT_TYPE_FIELD = "radioField_mt6s9n3x"
RECIPIENT_PROJECT_FIELD = "selectField_mt6s9n3w"
F7_EXPORT_TYPE = "导出F7"


def _text(value: Any) -> str:
    """将宜搭标量安全转换为去首尾空白的文本。"""
    if isinstance(value, dict):
        value = value.get("value") or value.get("label") or value.get("name")
    return str(value or "").strip()


def _items(value: Any) -> list[Any]:
    """统一 EmployeeField 的字符串、对象、数组三种返回形态。"""
    if value in (None, ""):
        return []
    return value if isinstance(value, list) else [value]


def _names(value: Any) -> list[str]:
    """提取 EmployeeField 展示姓名并去重，保持宜搭返回顺序。"""
    output: list[str] = []
    for item in _items(value):
        if isinstance(item, dict):
            item = item.get("name") or item.get("label") or item.get("userName")
        name = _text(item)
        if name and name not in output:
            output.append(name)
    return output


def _canonical_name(value: Any) -> str:
    """去除宜搭 EmployeeField 展示值末尾的“(userid)”后缀。"""
    return re.sub(r"\s*\([^()]+\)\s*$", "", _text(value)).strip()


def _user_ids(value: Any) -> list[str]:
    """提取 EmployeeField 的 userId，并按首次出现顺序去重。"""
    output: list[str] = []
    for item in _items(value):
        if isinstance(item, dict):
            item = item.get("userId") or item.get("userid") or item.get("id")
        user_id = _text(item)
        if user_id and user_id not in output:
            output.append(user_id)
    return output


def _code(value: Any) -> str:
    """统一项目代码大小写，避免 F1 与权限表大小写差异造成漏匹配。"""
    return _text(value).upper()


def _match_code(value: Any) -> str:
    """为旧权限表中的“代码（用途说明）”值提取可比对的项目代码。"""
    code = _code(value)
    return re.sub(r"\s*[（(][^（）()]*[）)]\s*$", "", code).strip()


def _f1_index(instances: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """建立项目代码到 F1 实例的索引，保留重复记录供安全判定。"""
    index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for instance in instances:
        data = instance.get("data") or {}
        project_code = _code(data.get(F1_CODE_FIELD))
        if project_code:
            index[project_code].append(
                {
                    "inst_id": instance.get("inst_id"),
                    "project_code": project_code,
                    "owner_names": _names(data.get(F1_OWNER_FIELD)),
                    "owner_ids": _user_ids(data.get(F1_OWNER_FIELD + "_id")),
                }
            )
    return index


def build_plan(
    f1_instances: list[dict[str, Any]],
    recipient_instances: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """生成每条现有导出F7权限记录的安全更新计划，不执行写入。"""
    f1_by_code = _f1_index(f1_instances)
    plan: list[dict[str, Any]] = []
    for instance in recipient_instances:
        data = instance.get("data") or {}
        delivery_type = _text(data.get(RECIPIENT_TYPE_FIELD))
        if delivery_type != F7_EXPORT_TYPE:
            continue

        current_project_code = _code(data.get(RECIPIENT_PROJECT_FIELD))
        project_code = _match_code(current_project_code)
        current_names = _names(data.get(RECIPIENT_FIELD))
        current_ids = _user_ids(data.get(RECIPIENT_FIELD + "_id"))
        f1_matches = f1_by_code.get(project_code, [])
        item: dict[str, Any] = {
            "recipient_instance_id": instance.get("inst_id"),
            "project_code": project_code,
            "current_project_code": current_project_code,
            "current_recipient_names": current_names,
            "current_recipient_user_ids": current_ids,
            "current_data": data,
        }
        if not project_code:
            item["status"] = "RECIPIENT_PROJECT_BLANK"
        elif not f1_matches:
            item["status"] = "F1_UNMATCHED"
        elif len(f1_matches) > 1:
            item["status"] = "F1_DUPLICATE"
            item["f1_matches"] = f1_matches
        else:
            f1 = f1_matches[0]
            item.update(
                {
                    "f1_instance_id": f1["inst_id"],
                    "f1_owner_names": f1["owner_names"],
                    "f1_owner_user_ids": f1["owner_ids"],
                }
            )
            if not f1["owner_ids"]:
                item["status"] = "F1_OWNER_BLANK"
            elif (
                current_project_code == _code(f1["project_code"])
                and current_ids == f1["owner_ids"]
            ):
                item["status"] = "ALREADY_SAME"
            else:
                item["status"] = "READY"
                item["target_project_code"] = _code(f1["project_code"])
                item["target_recipient_names"] = f1["owner_names"]
                item["target_recipient_user_ids"] = f1["owner_ids"]
        plan.append(item)
    return plan


def _verify_recipient(
    client: Any,
    instance_id: str,
    expected_project_code: str,
    expected_names: list[str],
    expected_ids: list[str],
) -> tuple[bool, str, list[str], list[str]]:
    """回读权限实例并验证项目代码、姓名与 userId 三组字段。"""
    data = client.fetch_inst(PUSH_RECIPIENT_FORM_UUID, instance_id).get("formData") or {}
    actual_type = _text(data.get(RECIPIENT_TYPE_FIELD))
    actual_project_code = _code(data.get(RECIPIENT_PROJECT_FIELD))
    actual_names = _names(data.get(RECIPIENT_FIELD))
    actual_ids = _user_ids(data.get(RECIPIENT_FIELD + "_id"))
    return (
        actual_type == F7_EXPORT_TYPE
        and actual_project_code == expected_project_code
        and [_canonical_name(name) for name in actual_names]
        == [_canonical_name(name) for name in expected_names]
        and actual_ids == expected_ids,
        actual_project_code,
        actual_names,
        actual_ids,
    )


def apply_plan(client: Any, plan: list[dict[str, Any]], delay_seconds: float = 0.4) -> None:
    """执行 READY 项并逐条回读；首条失败立即停止，避免部分静默覆盖。"""
    for item in plan:
        if item.get("status") != "READY":
            continue
        instance_id = str(item["recipient_instance_id"])
        # 该批量更新接口在 ignoreEmpty=false 时会清空未提交字段，因此
        # 必须基于当前完整 formData 更新，不能只提交两个目标字段。
        update = dict(item["current_data"])
        update[RECIPIENT_TYPE_FIELD] = F7_EXPORT_TYPE
        update[RECIPIENT_TYPE_FIELD + "_id"] = F7_EXPORT_TYPE
        update[RECIPIENT_PROJECT_FIELD] = item["target_project_code"]
        update[RECIPIENT_PROJECT_FIELD + "_id"] = item["target_project_code"]
        # EmployeeField 的输入值必须是 userId 数组；展示姓名及 ``*_id``
        # 配对字段由宜搭自动生成，提交显示文本会导致字段静默丢弃。
        update[RECIPIENT_FIELD] = item["target_recipient_user_ids"]
        update.pop(RECIPIENT_FIELD + "_id", None)
        status, body = client.put(PUSH_RECIPIENT_FORM_UUID, instance_id, update)
        if status != 200:
            raise RuntimeError(f"{item['project_code']}: PUT failed [{status}] {body[:300]}")
        time.sleep(delay_seconds)
        verified, project_code, names, user_ids = _verify_recipient(
            client,
            instance_id,
            item["target_project_code"],
            item["target_recipient_names"],
            item["target_recipient_user_ids"],
        )
        item.update(
            {
                "write_status": "VERIFIED" if verified else "VERIFY_FAILED",
                "readback_project_code": project_code,
                "readback_recipient_names": names,
                "readback_recipient_user_ids": user_ids,
            }
        )
        if not verified:
            raise RuntimeError(f"{item['project_code']}: recipient read-back mismatch; stopped")


def _write_report(plan: list[dict[str, Any]], mode: str) -> Path:
    """将完整预检/写入结果保存到 _work，便于审计与回溯。"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = ROOT.parent.parent / "_work" / f"f7_recipient_sync_{timestamp}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps({"mode": mode, "counts": dict(Counter(x["status"] for x in plan)), "items": plan}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="以最新 F1 项目负责人校正后台导出F7权限")
    parser.add_argument("--apply", action="store_true", help="执行已通过预检的宜搭写入")
    args = parser.parse_args(argv)

    client = build_client()
    f1_instances = client.fetch_all(TABLES["F1"].uuid)
    recipient_instances = client.fetch_all(PUSH_RECIPIENT_FORM_UUID)
    plan = build_plan(f1_instances, recipient_instances)
    counts = Counter(item["status"] for item in plan)
    print(json.dumps({"mode": "apply" if args.apply else "dry-run", "f1_count": len(f1_instances), "recipient_export_count": len(plan), "counts": dict(counts)}, ensure_ascii=False))

    if args.apply:
        apply_plan(client, plan)
    output = _write_report(plan, "apply" if args.apply else "dry-run")
    print(f"report={output}")


if __name__ == "__main__":
    main()
