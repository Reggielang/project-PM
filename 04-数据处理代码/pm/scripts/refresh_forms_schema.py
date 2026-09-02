# -*- coding: utf-8 -*-
"""Read the live YiDa definitions and refresh the checked-in schema snapshot.

This is intentionally read-only against YiDa.  After it writes the local JSON
snapshot, run ``python scripts/gen_forms_def.py`` to regenerate the runtime
field mapping used by ETL.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import APP_KEY, APP_SECRET, APP_TYPE, SYSTEM_TOKEN, USER_ID, TOKEN_FILE
from yida.client import YidaClient


OUT = ROOT.parent / "all_schema_summary.json"
FORMS = {
    "F1": "FORM-9K966171B3B8UVTKJRDRE54YJ2WR39GYG8RSM1",
    "F2": "FORM-V3H66B811198NU8XJ6OPXA9SLPUT32YM4COSM1",
    "F3": "FORM-855D895EB08F426AA57736A0C3FD3B77Z1KB",
    "F4": "FORM-AQ966U8100B8AIIUFOKIWABQ9EMM2IM4T3RSM1",
    "F5": "FORM-AD41BE80270147A5AA41CE9C03D57AC55C3J",
    "F6": "FORM-BQH66ZB181B80WKZH7XUZAYKRRUA2047J5RSM1",
    "F8": "FORM-418E2A3BBD0E457FAAF952F3BCD9E760FFQS",
    "F9": "FORM-AFA0475AE39D47B3AD31C37FEFC9D603WBK5",
}


def _label(value):
    """Extract the Chinese display label from YiDa i18n/JS-expression values."""
    if isinstance(value, dict):
        return str(value.get("zh_CN") or "").strip()
    if isinstance(value, str) and value.startswith("{"):
        try:
            return str(json.loads(value).get("zh_CN") or "").strip()
        except ValueError:
            pass
    return str(value or "").strip()


def _fields(definition):
    """Flatten nested definition components while retaining YiDa field order."""
    result, seen = [], set()

    def walk(value):
        if isinstance(value, list):
            for item in value:
                walk(item)
            return
        if not isinstance(value, dict):
            return
        field_id = value.get("fieldId")
        component = value.get("componentName")
        if field_id and component and field_id not in seen:
            seen.add(field_id)
            result.append({
                "fieldId": field_id,
                "type": component,
                "label": _label(value.get("label")),
            })
        for nested in value.values():
            if isinstance(nested, (dict, list)):
                walk(nested)

    walk(definition)
    return result


def main():
    client = YidaClient(APP_KEY, APP_SECRET, APP_TYPE, SYSTEM_TOKEN, USER_ID, token_file=TOKEN_FILE)
    snapshot = {}
    for key, form_uuid in FORMS.items():
        fields = _fields(client.fetch_definition(form_uuid))
        # The row count makes a schema refresh auditable without storing form data.
        total_count = len(client.fetch_all(form_uuid))
        snapshot[key] = {"name": "", "totalCount": total_count, "nfields": len(fields), "fields": fields}
        print(f"{key}: {len(fields)} fields, {total_count} rows")
    OUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
