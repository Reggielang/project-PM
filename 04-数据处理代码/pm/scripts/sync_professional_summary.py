# -*- coding: utf-8 -*-
"""将 Excel Sheet2 的专业人员汇总同步到宜搭。

该表单不是项目明细表，而是一个汇总实例，只有三个 EmployeeField：
工艺、质量、药理。脚本默认只做预检；显式传入 ``--apply`` 才会写入。
EmployeeField 始终提交钉钉 userId 数组，并在每次写入后回读验证，避免宜搭
接口返回 200 但成员字段被静默丢弃。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent.parent
ASSETS = PROJECT_ROOT / "assets"

# 该 UUID 来自用户提供的“专业人员汇总”表单。
SUMMARY_FORM_UUID = "FORM-1A9DA37A566A4DA18D4ADA2E073B5C4CFWKV"

# 当前表单定义只保留三个成员字段；字段值必须使用 userId 数组。
SUMMARY_FIELDS = {
    "质量": "employeeField_mti0puma",
    "工艺": "employeeField_mti0pumb",
    "药理": "employeeField_mti0pumc",
}
F1_EMPLOYEE_FIELDS = (
    "employeeField_mss9egan",  # 工艺/合成/发酵
    "employeeField_mtbeup5e",  # 质量
    "employeeField_mtbeup5f",  # 其他/药理
    "employeeField_msypobk8",  # 项目负责人也可能是专业成员
)
SOURCE_WORKBOOK_NAME = "项目人员表（按项目整理）.xlsx"


def _text(value: Any) -> str:
    """把 Excel 或宜搭返回的标量转为去首尾空白的文本。"""
    if isinstance(value, Mapping):
        value = value.get("value") or value.get("label") or value.get("name")
    return str(value or "").strip()


def _items(value: Any) -> list[Any]:
    """统一成员字段可能出现的字符串、对象、数组形态。"""
    if value in (None, ""):
        return []
    return value if isinstance(value, list) else [value]


def _user_ids(value: Any) -> list[str]:
    """提取并去重 userId，保持宜搭返回或目标数据的顺序。"""
    output: list[str] = []
    for item in _items(value):
        if isinstance(item, Mapping):
            item = item.get("userId") or item.get("userid") or item.get("id")
        user_id = _text(item)
        if user_id and user_id not in output:
            output.append(user_id)
    return output


def _names(value: Any) -> list[str]:
    """提取成员展示姓名，用于审计与未匹配提示。"""
    output: list[str] = []
    for item in _items(value):
        if isinstance(item, Mapping):
            item = item.get("name") or item.get("label") or item.get("userName")
        name = _text(item)
        if name and name not in output:
            output.append(name)
    return output


def source_workbook(path: Path | None = None) -> Path:
    """定位唯一的人员工作簿，避免误读 Excel 临时锁文件。"""
    if path is not None:
        if not path.is_file():
            raise FileNotFoundError(f"人员工作簿不存在: {path}")
        return path
    candidate = ASSETS / SOURCE_WORKBOOK_NAME
    if not candidate.is_file():
        raise FileNotFoundError(f"人员工作簿不存在: {candidate}")
    return candidate


def read_summary(path: Path) -> dict[str, dict[str, Any]]:
    """读取第二个工作表并校验专业、姓名清单、人数三者一致。"""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if len(workbook.worksheets) < 2:
            raise ValueError("人员工作簿没有第二个工作表（专业人员汇总）")
        worksheet = workbook.worksheets[1]
        header = [_text(value) for value in next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True))]
        expected = ["专业", "人员名单", "人数"]
        if header[:3] != expected:
            raise ValueError(f"Sheet2 表头应为 {expected}，实际为 {header[:3]}")

        summary: dict[str, dict[str, Any]] = {}
        separator = "、"
        for row_number, values in enumerate(worksheet.iter_rows(min_row=2, values_only=True), 2):
            profession = _text(values[0] if len(values) > 0 else None)
            if not profession:
                continue
            if profession not in SUMMARY_FIELDS:
                raise ValueError(f"Sheet2 第 {row_number} 行存在未知专业: {profession}")
            if profession in summary:
                raise ValueError(f"Sheet2 专业重复: {profession}")
            raw_names = _text(values[1] if len(values) > 1 else None)
            names = []
            for name in raw_names.split(separator):
                name = name.strip()
                if name and name not in names:
                    names.append(name)
            raw_count = values[2] if len(values) > 2 else None
            try:
                count_as_float = float(raw_count)
                declared_count = int(count_as_float)
            except (TypeError, ValueError):
                raise ValueError(f"Sheet2 第 {row_number} 行人数不是整数: {raw_count!r}")
            if count_as_float != declared_count:
                raise ValueError(f"Sheet2 第 {row_number} 行人数不是整数: {raw_count!r}")
            if declared_count != len(names):
                raise ValueError(
                    f"Sheet2 第 {row_number} 行人数不一致: 声明 {declared_count}，姓名 {len(names)}"
                )
            summary[profession] = {
                "profession": profession,
                "names": names,
                "declared_count": declared_count,
                "source_row": row_number,
            }

        missing = [profession for profession in SUMMARY_FIELDS if profession not in summary]
        if missing:
            raise ValueError(f"Sheet2 缺少专业行: {', '.join(missing)}")
        return summary
    finally:
        workbook.close()


def build_name_user_ids(f1_instances: list[dict[str, Any]]) -> dict[str, set[str]]:
    """从当前 F1 成员字段建立“姓名 → userId 集合”索引。"""
    index: dict[str, set[str]] = defaultdict(set)
    for instance in f1_instances:
        data = instance.get("data") or {}
        for field_id in F1_EMPLOYEE_FIELDS:
            names = _items(data.get(field_id))
            ids = _items(data.get(field_id + "_id"))
            for name, user_id in zip(names, ids):
                if isinstance(name, Mapping):
                    name = name.get("name") or name.get("label") or name.get("userName")
                if isinstance(user_id, Mapping):
                    user_id = user_id.get("userId") or user_id.get("userid") or user_id.get("id")
                name_text, user_id_text = _text(name), _text(user_id)
                if name_text and user_id_text:
                    index[name_text].add(user_id_text)
    return index


def _target_payload(summary: dict[str, dict[str, Any]], name_user_ids: Mapping[str, set[str]]) -> dict[str, list[str]]:
    """把三类姓名按工作簿顺序解析为 EmployeeField userId 数组。"""
    unresolved: list[str] = []
    ambiguous: list[dict[str, Any]] = []
    payload: dict[str, list[str]] = {}
    for profession, field_id in SUMMARY_FIELDS.items():
        user_ids: list[str] = []
        for name in summary[profession]["names"]:
            candidates = sorted(name_user_ids.get(name, set()))
            if not candidates:
                unresolved.append(f"{profession}:{name}")
            elif len(candidates) > 1:
                ambiguous.append({"profession": profession, "name": name, "user_ids": candidates})
            elif candidates[0] not in user_ids:
                user_ids.append(candidates[0])
        payload[field_id] = user_ids
    if unresolved or ambiguous:
        details = {"unresolved": unresolved, "ambiguous": ambiguous}
        raise ValueError("Sheet2 姓名无法唯一解析为 userId: " + json.dumps(details, ensure_ascii=False))
    return payload


def _row_ids(data: Mapping[str, Any], field_id: str) -> list[str]:
    """优先读取宜搭自动生成的 *_id 配对字段，兼容直接返回 ID 的形态。"""
    return _user_ids(data.get(field_id + "_id") or data.get(field_id))


def _same_payload(data: Mapping[str, Any], desired: Mapping[str, list[str]]) -> bool:
    """比较成员集合而非顺序；宜搭保存 EmployeeField 时可能自动重排。"""
    return all(
        set(_row_ids(data, field_id)) == set(user_ids)
        and len(_row_ids(data, field_id)) == len(user_ids)
        for field_id, user_ids in desired.items()
    )


def build_plan(
    summary: dict[str, dict[str, Any]],
    f1_instances: list[dict[str, Any]],
    summary_instances: list[dict[str, Any]],
) -> dict[str, Any]:
    """生成不写入宜搭的计划，并对目标表重复实例做安全拦截。"""
    payload = _target_payload(summary, build_name_user_ids(f1_instances))
    item: dict[str, Any] = {
        "form_uuid": SUMMARY_FORM_UUID,
        "source_workbook": SOURCE_WORKBOOK_NAME,
        "source_rows": {profession: summary[profession]["source_row"] for profession in SUMMARY_FIELDS},
        "source_counts": {profession: summary[profession]["declared_count"] for profession in SUMMARY_FIELDS},
        "source_names": {profession: summary[profession]["names"] for profession in SUMMARY_FIELDS},
        "target_user_id_counts": {field_id: len(user_ids) for field_id, user_ids in payload.items()},
        "target_payload": payload,
        "target_instance_count_before": len(summary_instances),
    }
    if len(summary_instances) == 0:
        item["status"] = "CREATE"
    elif len(summary_instances) > 1:
        item["status"] = "TARGET_DUPLICATE"
        item["target_instance_ids"] = [row.get("inst_id") for row in summary_instances]
    else:
        current = summary_instances[0]
        item["target_instance_id"] = current.get("inst_id")
        item["current_names"] = {
            profession: _names((current.get("data") or {}).get(field_id))
            for profession, field_id in SUMMARY_FIELDS.items()
        }
        item["current_user_id_counts"] = {
            field_id: len(_row_ids(current.get("data") or {}, field_id))
            for field_id in SUMMARY_FIELDS.values()
        }
        item["status"] = "ALREADY_SAME" if _same_payload(current.get("data") or {}, payload) else "UPDATE"
        item["current_data"] = current.get("data") or {}
    return item


def _verify_data(data: Mapping[str, Any], desired: Mapping[str, list[str]]) -> bool:
    return _same_payload(data, desired)


def _find_matching(rows: list[dict[str, Any]], desired: Mapping[str, list[str]]) -> list[dict[str, Any]]:
    return [row for row in rows if _verify_data(row.get("data") or {}, desired)]


def apply_plan(client: Any, plan: dict[str, Any], delay_seconds: float = 0.4) -> dict[str, Any]:
    """执行 CREATE/UPDATE，并在写入后回读；重复目标实例直接拒绝。"""
    status = plan.get("status")
    if status == "TARGET_DUPLICATE":
        raise RuntimeError("专业人员汇总表存在多个实例，已停止写入，请先人工合并")
    if status == "ALREADY_SAME":
        plan["write_status"] = "SKIPPED_ALREADY_SAME"
        return plan
    desired = plan["target_payload"]
    if status == "CREATE":
        response_status, body = client.create(SUMMARY_FORM_UUID, desired)
        if response_status not in (200, 201, 202):
            raise RuntimeError(f"专业人员汇总创建失败 [{response_status}] {str(body)[:300]}")
        # 宜搭创建后列表可能短暂延迟，最多进行三次只读回读。
        matches: list[dict[str, Any]] = []
        for attempt in range(3):
            time.sleep(delay_seconds if attempt == 0 else delay_seconds * 2)
            matches = _find_matching(client.fetch_all(SUMMARY_FORM_UUID), desired)
            if len(matches) == 1:
                break
        if len(matches) != 1:
            plan["write_status"] = "VERIFY_FAILED"
            raise RuntimeError(f"专业人员汇总创建后回读不唯一，匹配实例数={len(matches)}")
        plan["target_instance_id"] = matches[0].get("inst_id")
        plan["write_status"] = "VERIFIED_CREATED"
        return plan
    if status != "UPDATE":
        raise RuntimeError(f"不支持的计划状态: {status}")

    instance_id = str(plan["target_instance_id"])
    current = dict(plan.get("current_data") or {})
    # ignoreEmpty=false 会清空未提交字段；保留未知字段，并清除 EmployeeField
    # 的 *_id 配对值，让宜搭根据 canonical userId 数组重新生成展示值。
    update = dict(current)
    for field_id, user_ids in desired.items():
        update[field_id] = list(user_ids)
        update.pop(field_id + "_id", None)
    response_status, body = client.put(SUMMARY_FORM_UUID, instance_id, update)
    if response_status != 200:
        raise RuntimeError(f"专业人员汇总更新失败 [{response_status}] {str(body)[:300]}")
    time.sleep(delay_seconds)
    readback = client.fetch_inst(SUMMARY_FORM_UUID, instance_id).get("formData") or {}
    verified = _verify_data(readback, desired)
    plan["write_status"] = "VERIFIED_UPDATED" if verified else "VERIFY_FAILED"
    plan["readback_user_id_counts"] = {
        field_id: len(_row_ids(readback, field_id)) for field_id in SUMMARY_FIELDS.values()
    }
    if not verified:
        raise RuntimeError("专业人员汇总更新后 EmployeeField 回读不一致，已停止")
    return plan


def _write_audit(plan: dict[str, Any], mode: str) -> tuple[Path, Path]:
    """写入 JSON 明细和 Markdown 摘要，便于后续审计。"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work = PROJECT_ROOT / "_work"
    work.mkdir(parents=True, exist_ok=True)
    json_path = work / f"professional_summary_sync_{timestamp}.json"
    md_path = work / f"professional_summary_sync_{timestamp}.md"
    json_path.write_text(json.dumps({"mode": mode, **plan}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# 专业人员汇总同步报告",
        "",
        f"- 执行模式：{mode}",
        f"- 目标表单：{SUMMARY_FORM_UUID}",
        f"- 来源：{SOURCE_WORKBOOK_NAME} / Sheet2（专业人员汇总）",
        f"- 计划状态：{plan.get('status')}",
        f"- 写入结果：{plan.get('write_status', '未执行（预检）')}",
        "",
        "| 专业 | 来源人数 | 目标 userId 数量 |",
        "| --- | ---: | ---: |",
    ]
    for profession, field_id in SUMMARY_FIELDS.items():
        lines.append(
            f"| {profession} | {plan['source_counts'][profession]} | {plan['target_user_id_counts'][field_id]} |"
        )
    lines += [
        "",
        "说明：EmployeeField 使用 userId 数组写入，写入后通过宜搭实例回读验证；目标表存在多个实例时不会自动选择或覆盖。",
        "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="同步 Excel Sheet2 专业人员汇总到宜搭")
    parser.add_argument("--apply", action="store_true", help="执行已通过预检的宜搭写入；默认只读")
    parser.add_argument("--workbook", type=Path, help="可选：指定人员工作簿路径")
    args = parser.parse_args(argv)

    workbook_path = source_workbook(args.workbook)
    summary = read_summary(workbook_path)

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from etl import build_client  # noqa: E402
    from yida.forms import TABLES  # noqa: E402

    client = build_client()
    f1_instances = client.fetch_all(TABLES["F1"].uuid)
    summary_instances = client.fetch_all(SUMMARY_FORM_UUID)
    plan = build_plan(summary, f1_instances, summary_instances)
    mode = "apply" if args.apply else "dry-run"
    try:
        if args.apply:
            apply_plan(client, plan)
    except Exception as exc:
        # 即使写入失败也保留审计文件，记录已发生的外部状态变化。
        plan["error"] = str(exc)
        json_path, md_path = _write_audit(plan, mode)
        print(f"json={json_path}")
        print(f"markdown={md_path}")
        raise
    json_path, md_path = _write_audit(plan, mode)
    counts = Counter([plan.get("status")])
    print(json.dumps({"mode": mode, "status": plan.get("status"), "counts": dict(counts)}, ensure_ascii=False))
    print(f"json={json_path}")
    print(f"markdown={md_path}")


if __name__ == "__main__":
    main()
