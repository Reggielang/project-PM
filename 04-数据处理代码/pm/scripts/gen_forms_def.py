# -*- coding: utf-8 -*-
"""历史脚本：从 all_schema_summary.json 生成 yida/forms_def.py（表单字段映射纯数据）。

当前生产运行时直接使用已生成的 `yida/forms_def.py`，不会执行本脚本；更新表单
schema 时才运行它。输入是仓库中的 `04-数据处理代码/all_schema_summary.json`，
运行前必须重新检查字段快照和输出目标。
"""
import json, io, sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]      # 04-数据处理代码/pm
SCHEMA = ROOT.parent / "all_schema_summary.json"
OUT = ROOT / "yida" / "forms_def.py"

UUID = {
    "F1": "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1",
    "F2": "FORM-V3H66B811198NU8XJ6OPXA9SLPUT32YM4COSM1",
    "F3": "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB",
    "F4": "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1",
    "F5": "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J",
    "F6": "FORM-BQH66ZB181B80WKZH7XUZAYKRRUA2047J5RSM1",
}


def zh(label):
    try:
        d = json.loads(label) if isinstance(label, str) else label
        return (d.get("zh_CN") or "").strip()
    except Exception:
        return str(label).strip()


def main():
    S = json.loads(SCHEMA.read_text(encoding="utf-8"))
    lines = ["# -*- coding: utf-8 -*-",
             '"""表单定义（由 scripts/gen_forms_def.py 从 all_schema_summary.json 生成，勿手改）"""',
             "FORMS = {"]
    for k in ("F1", "F2", "F3", "F4", "F5", "F6"):
        d = S[k]
        lines.append(f'    "{k}": {{')
        lines.append(f'        "uuid": "{UUID[k]}",')
        lines.append(f'        "name": {json.dumps(d.get("name", ""))},')
        lines.append('        "fields": [')
        seen_labels = set()
        for f in d["fields"]:
            label = zh(f.get("label"))
            # A flattened YiDa definition contains layout containers and, in
            # F1, several historical duplicate date labels.  ETL uses labels
            # as DataFrame columns, so retain the first real field only.
            if not label or f["type"] == "FormContainer" or label in seen_labels:
                continue
            seen_labels.add(label)
            lines.append(f'            {{"id": {json.dumps(f["fieldId"])}, '
                         f'"type": {json.dumps(f["type"])}, '
                         f'"label": {json.dumps(label)}}},')
        lines.append("        ],")
        lines.append("    },")
    lines.append("}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for k in ("F1", "F2", "F3", "F4", "F5", "F6"):
        print(f"{k}: {len(S[k]['fields'])} 字段")


if __name__ == "__main__":
    main()
