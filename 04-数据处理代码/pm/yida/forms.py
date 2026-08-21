# -*- coding: utf-8 -*-
"""表单表模型 + formData 值规范化（label→解码值）
解码规则（宜搭 API 实测形态）：
- NumberField: fd[fid] 为数字，fd[fid+"_value"] 为字符串
- DateField: Unix 毫秒时间戳 → "YYYY-MM-DD HH:MM:SS"（北京时间 UTC+8）
- SelectField/RadioField: fd[fid] 为选项值，fd[fid+"_id"] 为选项 ID；值为 dict 时取 .value
- EmployeeField/DepartmentSelectField: 值为 ["姓名", ...] 或 [{"name":...}] → 拼 "、" 字符串
- 其余类型（富文本/表格等）: 原样 JSON
"""
import json
from datetime import datetime, timezone, timedelta

from yida.forms_def import FORMS

CN = timezone(timedelta(hours=8))  # 北京时间

NUMBER = "NumberField"
DATE = "DateField"
SELECT = ("SelectField", "RadioField")
MEMBER = ("EmployeeField", "DepartmentSelectField")


def _name_list(v):
    """成员/部门值 → 姓名列表（兼容 [str] / [{"name":...}] / {"name":...} / str）"""
    if v is None:
        return []
    if isinstance(v, str):
        return [v] if v.strip() else []
    if isinstance(v, dict):
        return [v.get("name")] if v.get("name") else []
    out = []
    for x in v:
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict) and x.get("name"):
            out.append(x["name"])
    return out


def normalize_department_name(value):
    """部门全路径转为末级科室；多选部门仍以“、”拼接。"""
    if not isinstance(value, str):
        return None
    departments = []
    for name in value.split("、"):
        leaf = name.rsplit("-", 1)[-1].strip()
        if leaf:
            departments.append(leaf)
    return "、".join(departments) if departments else None


class Field:
    __slots__ = ("fid", "type", "label")

    def __init__(self, fid, ftype, label):
        self.fid = fid
        self.type = ftype
        self.label = label

    def decode(self, fd):
        fid = self.fid
        if self.type == NUMBER:
            v = fd.get(fid)
            if v is None:
                v = fd.get(fid + "_value")
            return float(v) if v is not None and v != "" else None
        if self.type == DATE:
            v = fd.get(fid)
            if not v:
                return None
            try:
                ms = int(v)
                return datetime.fromtimestamp(ms / 1000, CN).strftime("%Y-%m-%d %H:%M:%S")
            except (ValueError, TypeError):
                return str(v)
        if self.type in SELECT:
            v = fd.get(fid)
            if isinstance(v, dict):
                v = v.get("value")
            return str(v) if v is not None and v != "" else None
        if self.type in MEMBER:
            names = _name_list(fd.get(fid))
            value = "、".join(names) if names else None
            if self.type == "DepartmentSelectField":
                return normalize_department_name(value)
            return value
        if self.type == "TableField":
            v = fd.get(fid)
            return json.dumps(v, ensure_ascii=False) if v else None
        v = fd.get(fid)
        return str(v) if v is not None and v != "" else None


class Table:
    """一张宜搭表单的映射。改表单字段只需重新生成 forms_def.py"""

    def __init__(self, key):
        meta = FORMS[key]
        self.key = key
        self.uuid = meta["uuid"]
        self.fields = [Field(f["id"], f["type"], f["label"]) for f in meta["fields"]]
        self.by_fid = {f.fid: f for f in self.fields}
        self.by_label = {f.label: f for f in self.fields if f.label}

    def normalize(self, fd, inst_id=None, create_time=None, modified_time=None):
        """formData → 规范化 dict（key=中文 label；含 inst_id/时间戳/原始 JSON）"""
        out = {"inst_id": inst_id}
        for f in self.fields:
            out[f.label] = f.decode(fd)
        out["_create_time"] = create_time
        out["_modified_time"] = modified_time
        out["_raw"] = fd
        return out

    def column_names(self):
        return [f.label for f in self.fields]


TABLES = {k: Table(k) for k in FORMS}
