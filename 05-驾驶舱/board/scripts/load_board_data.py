# -*- coding: utf-8 -*-
"""把看板 HTML 内置的 window.__DATA__ 一次性装载进 MySQL。

默认只做解析与核对（dry-run）；只有显式传 ``--apply`` 才写库，且每张表是
「先删该 dataset 再整表写入」的单事务操作，写完立即回读行数核对。

    python scripts/load_board_data.py            # 预检
    python scripts/load_board_data.py --apply    # 实际装载
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from data.datasets import (  # noqa: E402
    DATASETS,
    DATASETS_BY_NAME,
    META_DATASET,
    META_ROW_KEY,
    row_key_for,
)
from db import engine  # noqa: E402


DEFAULT_TEMPLATE = ROOT / "static" / "board.html"
DATA_MARKER = "window.__DATA__="


def extract_data(path: Path) -> dict:
    """从看板 HTML 中取出内置数据对象。"""
    html = path.read_text(encoding="utf-8")
    start = html.find(DATA_MARKER)
    if start < 0:
        raise SystemExit(f"未找到 {DATA_MARKER}：{path}")
    start += len(DATA_MARKER)
    end = html.find("\n", start)
    raw = html[start:end].strip().rstrip(";")
    data = json.loads(raw)
    if not data:
        raise SystemExit(
            f"{path} 里的 {DATA_MARKER} 是空的。\n"
            "看板模板自 2026-09-18 起不再内置种子数据（库已是唯一真源，一次性初装早就跑完了）。\n"
            '要那份旧种子：git show 666decf:"05-驾驶舱/board/static/board.html"\n'
            "要恢复某张表的历史数据请走 restore_snapshot.py。"
        )
    return data


def plan_dataset(name: str, rows: list) -> tuple[list[tuple[str, dict]], list[str]]:
    """生成 (row_key, row) 列表；重复 key 追加序号并记入告警。"""
    dataset = DATASETS_BY_NAME[name]
    prepared: list[tuple[str, dict]] = []
    seen: dict[str, int] = {}
    warnings: list[str] = []
    for index, row in enumerate(rows):
        key = row_key_for(dataset, row, index)
        if key in seen:
            seen[key] += 1
            deduped = f"{key}#{seen[key]}"
            warnings.append(f"{name}: row_key 重复 {key!r} → {deduped!r}")
            key = deduped
        else:
            seen[key] = 0
        prepared.append((key, row))
    return prepared, warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="装载看板底单到 MySQL")
    parser.add_argument("--template", default=str(DEFAULT_TEMPLATE), help="看板 HTML 路径")
    parser.add_argument("--apply", action="store_true", help="实际写库；不加则只预检")
    args = parser.parse_args()

    data = extract_data(Path(args.template))
    plans: dict[str, list[tuple[str, dict]]] = {}
    all_warnings: list[str] = []

    print(f"{'底单':<12}{'源行数':>8}{'待写行数':>10}")
    for dataset in DATASETS:
        rows = data.get(dataset.name) or []
        if not isinstance(rows, list):
            raise SystemExit(f"{dataset.name} 不是数组，源数据结构与预期不符。")
        prepared, warnings = plan_dataset(dataset.name, rows)
        plans[dataset.name] = prepared
        all_warnings.extend(warnings)
        print(f"{dataset.name:<12}{len(rows):>8}{len(prepared):>10}")

    meta = data.get("meta") or {}
    print(f"{'meta':<12}{len(meta):>8}{1:>10}  (dict，整体存为一行)")

    unknown = set(data) - {item.name for item in DATASETS} - {"meta"}
    if unknown:
        all_warnings.append(f"源数据里有未登记的表：{sorted(unknown)}（不会写入）")

    if all_warnings:
        print("\n告警：")
        for line in all_warnings:
            print(f"  - {line}")

    if not args.apply:
        print("\n预检完成，未写库。加 --apply 执行装载。")
        return

    print("\n开始装载…")
    engine.ensure_schema()

    # 源里某张表是空的，就等于把库里那张表清空：replace_dataset 是先删后写，而底下那段
    # 回读核对「写 0 行、读到 0 行」照样判 OK，屏幕上还是「装载完成，回读核对全部一致」。
    # 两种踩法都真实存在：board.html 自 2026-09-18 起不再内置整套种子（库已是唯一真源）；
    # 服务端渲染出来的页面则只含当前登录人可见的那部分，拿它当 --template 会按可见范围截断。
    live = engine.dataset_counts()
    emptied = [(name, live.get(name, 0)) for name, prepared in plans.items()
               if not prepared and live.get(name, 0) > 0]
    if emptied:
        detail = "；".join(f"{name} 库里 {count} 行 → 源里 0 行" for name, count in emptied)
        raise SystemExit(
            f"源数据里这些表是空的，继续下去会把库里对应的表清空：{detail}。\n"
            f"模板：{args.template}\n"
            "这个脚本只用于一次性初装。要恢复历史数据请走 restore_snapshot.py。"
        )

    written = {}
    for name, prepared in plans.items():
        written[name] = engine.replace_dataset(name, prepared)
    written[META_DATASET] = engine.replace_dataset(META_DATASET, [(META_ROW_KEY, meta)])

    counts = engine.dataset_counts()
    print(f"\n{'底单':<12}{'已写':>8}{'回读':>8}  结果")
    failed = False
    for name in list(plans) + [META_DATASET]:
        actual = counts.get(name, 0)
        ok = actual == written[name]
        failed = failed or not ok
        print(f"{name:<12}{written[name]:>8}{actual:>8}  {'OK' if ok else '不一致'}")
    if failed:
        raise SystemExit("装载后回读行数不一致，请检查数据库。")
    print("\n装载完成，回读核对全部一致。")


if __name__ == "__main__":
    main()
