# -*- coding: utf-8 -*-
"""把智能项目管理系统（8765）的专项台账迁进驾驶舱的 14 张 ``board_km_*`` 表。

用法（默认预检不写库）：

    python scripts/migrate_from_8765.py --src "D:/项目管理预警系统优化/项目管理预警系统"
    python scripts/migrate_from_8765.py --src ... --apply

字段不需要映射：``data/km.py`` 的 14 个专项定义本来就是从 8765 的 ``schema.py``
生成的，列名一个字没改。要转换的只有三处：

1. **进度链** —— 8765 存 ``[{name, done, date, _by, _at}, …]``，这边存定长的
   完成日期数组（``km.normalize_chain`` 直接认这种形态）；
2. **项目代码** —— 按 :data:`CODE_MAP` 归并到驾驶舱项目主数据的代码；
3. **冻结点** —— 冻结时刻之后被改过的文件改从当天备份 zip 里取，
   否则迁进来的是冻结点之后的数据，和约定的口径对不上。
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data import km            # noqa: E402
from db import engine          # noqa: E402


# 8765 的文件前缀 → 我方模块 key。没列出的前缀（progress/team/risk/alert_reg…）
# 要么驾驶舱已有对应页面，要么属于报警体系，不在本次台账迁移范围内。
PREFIX_TO_MODULE = {
    "rld": "ref", "equip": "eq", "material": "mat", "methods": "mth",
    "formu": "frm", "pilot": "pv", "nonclin": "nc", "bneck": "bn",
}

# 台账行藏在这些键里（不同专项用词不一样）。
# study_items / studies 是实测补上的：处方工艺、非临床研究这两张表不用通用键名，
# 少了它们这两个专项一行都迁不出来（预检显示 0 行，但源文件里分别有 67 行和 1 行）。
LIST_KEYS = ("batches", "items", "rows", "list", "records", "study_items", "studies")

# 8765 项目代码 → 驾驶舱项目主数据代码。
# 依据是 2026-09-16 的对照结果：10 个直接命中，3 个要处理。
CODE_MAP = {
    "HY-0001-PlanA-X1": "HY-0001-Plan A-X1",   # 文件名里没有空格，主数据里有
}
# 演示数据与联调用的假项目，一律不迁。
SKIP_CODES = {"DEMO-001", "APITEST", "NPTEST", "TEST01", "CA288-2"}


def parse_args():
    p = argparse.ArgumentParser(description="从 8765 迁移专项台账")
    p.add_argument("--src", required=True, help="8765 项目根目录")
    p.add_argument("--freeze", default="2026-09-17 10:00",
                   help="冻结点，之后改过的文件从当天备份里取（默认 2026-09-17 10:00）")
    p.add_argument("--apply", action="store_true", help="实际写库；不加则只预检")
    p.add_argument("--actor", default="migrate-8765", help="留痕里的操作人")
    return p.parse_args()


def load_frozen(src: str, freeze: dt.datetime) -> tuple[dict[str, dict], list[str], list[str]]:
    """读出冻结点当时的数据文件内容。

    返回 (文件名 → 内容, 从备份取的文件名, 既没赶上冻结点也不在备份里的文件名)。
    """
    data_dir = os.path.join(src, "data")
    backup = os.path.join(data_dir, "备份", freeze.strftime("%Y%m%d") + ".zip")
    from_backup: list[str] = []
    missing: list[str] = []
    content: dict[str, dict] = {}

    zf = zipfile.ZipFile(backup) if os.path.exists(backup) else None
    in_zip = {os.path.basename(n): n for n in zf.namelist()} if zf else {}

    for name in sorted(os.listdir(data_dir)):
        if not name.endswith(".json"):
            continue
        prefix = name.rsplit("_", 1)[0] if "_" in name else ""
        if prefix not in PREFIX_TO_MODULE:
            continue
        path = os.path.join(data_dir, name)
        mtime = dt.datetime.fromtimestamp(os.path.getmtime(path))
        if mtime <= freeze:
            raw = io.open(path, encoding="utf-8").read()
        elif name in in_zip:
            raw = zf.read(in_zip[name]).decode("utf-8")
            from_backup.append(name)
        else:
            # 冻结点后改过、备份里又没有——只能用当前内容，但必须报出来。
            raw = io.open(path, encoding="utf-8").read()
            missing.append(name)
        try:
            content[name] = json.loads(raw)
        except Exception as exc:
            print("  ! %s 解析失败：%s" % (name, exc))
    if zf:
        zf.close()
    return content, from_backup, missing


def rows_of(payload) -> list[dict]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in LIST_KEYS:
            if isinstance(payload.get(key), list):
                return [r for r in payload[key] if isinstance(r, dict)]
    return []


def convert(module: km.Module, row: dict, code: str) -> dict:
    """把 8765 的一行转成驾驶舱台账的一行。字段名同源，基本是原样搬。"""
    allowed = km.field_keys(module)
    out = {k: v for k, v in row.items() if k in allowed}
    chain_key = km.chain_field(module)
    if chain_key:
        out[chain_key] = km.normalize_chain(row.get(chain_key) or row.get("steps"),
                                            len(module.chain))
    km.sync_gate_field(module, out)
    out["code"] = code
    # 留住来源，迁完之后还能追到是从哪一行来的
    out["_src"] = {"aid": row.get("aid", ""), "by": row.get("_by", ""), "at": row.get("_at", "")}
    return out


def main():
    args = parse_args()
    freeze = dt.datetime.strptime(args.freeze, "%Y-%m-%d %H:%M")
    print("源目录 :", args.src)
    print("冻结点 :", freeze)
    print("模式   :", "写库" if args.apply else "预检（不写库）")
    print()

    content, from_backup, missing = load_frozen(args.src, freeze)
    if from_backup:
        print("冻结点之后改过、已改从当天备份取：", "、".join(from_backup))
    if missing:
        print("!! 冻结点之后改过但备份里没有，用的是当前内容：", "、".join(missing))
    print()

    planned: dict[str, list[tuple[str, dict]]] = {}
    skipped: list[str] = []
    for name, payload in sorted(content.items()):
        prefix, _, code_part = name[:-len(".json")].partition("_")
        module = km.MODULES_BY_KEY[PREFIX_TO_MODULE[prefix]]
        code = CODE_MAP.get(code_part, code_part)
        if code in SKIP_CODES or code_part in SKIP_CODES:
            skipped.append(name)
            continue
        rows = rows_of(payload)
        if not rows:
            continue
        for index, row in enumerate(rows):
            key = "mig-%s-%s-%d" % (module.key, code_part.replace("/", "-"), index)
            planned.setdefault(module.dataset, []).append((key, convert(module, row, code)))

    # 项目代码对不上主数据的话，行照样写得进去，但关键指标页是「先选项目再看台账」，
    # 主数据里没有的代码根本选不出来——迁进去等于石沉大海。预检阶段必须先报出来。
    try:
        known = {
            str(row.get("code"))
            for _key, row in engine.fetch_dataset_rows_with_keys(("projects",)).get("projects", [])
            if row.get("code")
        }
        known |= set(km.expand_codes(known))   # expand_codes 返回 list
    except Exception as exc:
        known = set()
        print("!! 读不到项目主数据，无法校验项目代码：%s" % exc)
    if known:
        orphan = sorted({
            str(row.get("code"))
            for pairs in planned.values() for _key, row in pairs
            if str(row.get("code") or "") not in known
        })
        if orphan:
            print("!! 这些项目代码在项目主数据里不存在，迁进去页面上选不到、看不见：")
            print("   " + "、".join(orphan))
            print("   先在 CODE_MAP 里补上映射，或确认这些项目确实已经不在册。")
            print()

    # 日期列是真的 DATE 了，旧系统用 JSON 存什么都塞得进去。被归一或被丢掉的值
    # 必须逐条报出来——静默改写日期是最难查的那种错。
    from db import km_schema
    notes: list[str] = []
    for dataset, pairs in planned.items():
        module = km.MODULES_BY_DATASET[dataset]
        chain_key = km.chain_field(module)
        for row_key, row in pairs:
            for field in module.fields:
                if field.kind == "date":
                    _iso, why = km_schema.parse_date(row.get(field.key))
                    if why:
                        notes.append("%s / %s / %s：%s" % (module.title, row.get("code"), field.label, why))
                elif field.kind == "chain" and chain_key:
                    for i, step in enumerate(row.get(chain_key) or []):
                        _iso, why = km_schema.parse_date(step)
                        if why:
                            notes.append("%s / %s / %s 第%d步：%s"
                                         % (module.title, row.get("code"), field.label, i + 1, why))
    if notes:
        print("!! 以下日期不是标准写法，迁移时会按右边的方式处理：")
        for line in notes:
            print("   " + line)
        print()

    total = sum(len(v) for v in planned.values())
    print("%-18s %-16s %s" % ("专项", "dataset", "行数"))
    print("-" * 50)
    for module in km.MODULES:
        n = len(planned.get(module.dataset, []))
        if n:
            print("%-18s %-16s %d" % (module.title, module.dataset, n))
    print("-" * 50)
    print("合计 %d 行，跳过演示/测试项目 %d 个文件" % (total, len(skipped)))
    if skipped:
        print("跳过：", "、".join(skipped))

    if not args.apply:
        print()
        print("以上为预检结果。确认无误后加 --apply 实际写库。")
        return

    written = 0
    for dataset, pairs in planned.items():
        for row_key, row in pairs:
            engine.save_km_row(dataset, row_key, row,
                               actor=args.actor, actor_name="从 8765 迁移")
            written += 1
    print()
    print("已写入 %d 行，每行都在 board_row_history 里留了痕。" % written)


if __name__ == "__main__":
    main()
