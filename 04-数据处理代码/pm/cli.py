# -*- coding: utf-8 -*-
"""PM 数据处理入口
用法（在 04-数据处理代码/pm 目录下）:
  python cli.py build --dump out      # 拉取 F1+F3 → 计算派生表 → 导出 CSV（本地验证，不连库）
  python cli.py build                 # 拉取 F1+F3 → 计算派生表 → upsert 落库（需配置 MySQL）
  python cli.py init-db               # 执行 db/schema.sql 建表
  python cli.py tables                # 列出 6 张表单字段数
"""
import io, json, sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

import etl
from calc import build
from yida.forms import TABLES

DUMP_KEYS = ["F1", "F3"]


def _dump_tables(tables, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False, encoding="utf-8-sig")
    print(f"[dump] 已导出 {len(tables)} 张表 → {out}")


def cmd_build(argv):
    dump = None
    if "--dump" in argv:
        dump = argv[argv.index("--dump") + 1]
    client = etl.build_client()
    f1 = etl.fetch_df(client, "F1")
    f3 = etl.fetch_df(client, "F3")
    print(f"[fetch] F1 {len(f1)} 条 / F3 {len(f3)} 条")
    tables = build.build_all(f1, f3)
    for name, df in tables.items():
        print(f"  {name:<26} {len(df):>5} 行")
    if dump:
        _dump_tables(tables, dump)
        return
    from db import engine
    engine.init_db()
    for name, df in tables.items():
        n = engine.upsert_many(name, df.to_dict("records"))
        print(f"  {name:<26} upsert {n} 行")
    print("[build] 派生表落库完成")


def cmd_report(argv):
    period = "weekly"
    if "--period" in argv:
        try:
            period = argv[argv.index("--period") + 1]
        except IndexError:
            raise ValueError("--period requires weekly or monthly")
    unknown = set(argv) - {"--period", period, "--dry-run"}
    if unknown or period not in {"weekly", "monthly"}:
        raise ValueError("usage: python cli.py report --period weekly|monthly [--dry-run]")
    from reporting.service import generate_project_report
    result = generate_project_report(period, dry_run="--dry-run" in argv)
    print(json.dumps(result, ensure_ascii=False, default=str))


def main(argv):
    if not argv:
        print(__doc__)
        return
    cmd = argv[0]
    if cmd == "build":
        cmd_build(argv[1:])
    elif cmd == "init-db":
        from db import engine
        engine.init_db()
    elif cmd == "tables":
        for k, t in TABLES.items():
            print(f"{k}: {t.uuid}  字段 {len(t.fields)}")
    elif cmd == "report":
        cmd_report(argv[1:])
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
