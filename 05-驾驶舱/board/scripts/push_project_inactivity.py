# -*- coding: utf-8 -*-
"""检查上一个自然月无业务更新的项目，按负责人汇总发送钉钉工作通知。

默认预演；显式传 --commit 才发送。失败可重跑，成功按月份和收件人去重。
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import config  # noqa: E402
from data import projects as project_rules  # noqa: E402
from db import engine  # noqa: E402
from dingtalk import roster as roster_mod  # noqa: E402
from dingtalk import roster_http  # noqa: E402
from dingtalk.robot import WorkNotifier  # noqa: E402
from scripts.push_issue_reminder import PushBusy, already_sent, push_lock, record  # noqa: E402


KIND = "project-inactivity"
_PEOPLE_SPLIT = re.compile(r"[、,，;；]")


def previous_month(today: dt.date | None = None) -> str:
    first = (today or dt.date.today()).replace(day=1)
    return (first - dt.timedelta(days=1)).strftime("%Y-%m")


def month_bounds(month: str) -> tuple[dt.date, dt.date]:
    try:
        first = dt.date.fromisoformat(month + "-01")
    except ValueError as exc:
        raise ValueError("月份须为 YYYY-MM。") from exc
    if first.strftime("%Y-%m") != month:
        raise ValueError("月份须为 YYYY-MM。")
    last = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return first, last


def history_in_month(month: str) -> list[dict]:
    start, end = month_bounds(month)
    datasets = sorted(project_rules.UPDATE_TRACKED_DATASETS)
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `dataset`, `row_key`, `patch_before`, `patch_after` "
                "FROM `board_row_history` WHERE `created_at` >= %s AND `created_at` < %s "
                f"AND `dataset` IN ({','.join(['%s'] * len(datasets))})",
                (start, end, *datasets),
            )
            return list(cur.fetchall())
    finally:
        conn.close()


def _payload(value) -> dict:
    if value is None:
        return {}
    if isinstance(value, (str, bytes, bytearray)):
        value = json.loads(value)
    return value if isinstance(value, dict) else {}


def updated_codes(history: list[dict], known_codes: set[str]) -> set[str]:
    """新增、编辑、删除、整表导入均认；历史的前后项目代码都认。"""
    found: set[str] = set()
    for event in history:
        for column in ("patch_before", "patch_after"):
            code = _payload(event.get(column)).get("code")
            found.update(project_rules.resolve_source_code(code, known_codes))
    return found


def inactive_projects(projects: list[tuple[str, dict]], history: list[dict]) -> list[tuple[str, dict]]:
    codes = {str(row.get("code") or "").strip() for _key, row in projects}
    updated = updated_codes(history, codes)
    return [(key, row) for key, row in projects
            if str(row.get("code") or "").strip() not in updated]


def group_by_owner(projects: list[tuple[str, dict]]) -> tuple[dict[str, list[tuple[str, dict]]], list[str]]:
    owners: dict[str, list[tuple[str, dict]]] = {}
    missing: list[str] = []
    for key, row in projects:
        names = dict.fromkeys(n.strip() for n in _PEOPLE_SPLIT.split(str(row.get("owner") or "")) if n.strip())
        if not names:
            missing.append(str(row.get("code") or key))
        for name in names:
            owners.setdefault(name, []).append((key, row))
    return owners, missing


def batches_for(owners: dict, roster, month: str) -> tuple[list[tuple], list[tuple]]:
    """同一钉钉账号一条；姓名不唯一或查不到时交给现有代转收件人。"""
    recipients: dict[str, tuple[str, dict[str, tuple[dict, str]]]] = {}
    unresolved: list[tuple[str, str, list[tuple[str, dict]]]] = []
    for name, projects in sorted(owners.items()):
        status, user_id, _dept = roster.resolve(name)
        if status != roster_mod.RESOLVED or not user_id:
            unresolved.append((name, "同名多人" if status == roster_mod.AMBIGUOUS else "花名册未找到", projects))
            continue
        if user_id not in recipients:
            recipients[user_id] = (name, {})
        for key, row in projects:
            recipients[user_id][1][key] = (row, "")

    if unresolved:
        if not config.PUSH_FALLBACK_USER_IDS:
            raise ValueError("有负责人无法匹配钉钉账号，但未配置代转收件人。")
        for user_id in config.PUSH_FALLBACK_USER_IDS:
            if user_id not in recipients:
                recipients[user_id] = ("代为跟进", {})
            for owner_name, _reason, rows in unresolved:
                for key, row in rows:
                    recipients[user_id][1][key] = (row, owner_name)

    batches: list[tuple[str, str, str, str, list[str]]] = []
    for user_id, (name, items) in sorted(recipients.items()):
        projects = [(key, row) for key, (row, _owner) in items.items()]
        owner_names = [owner for _row, owner in items.values()]
        title, body = compose(month, projects, name, owner_names)
        batches.append((user_id, title, body, name, list(items)))
    return batches, unresolved


def compose(month: str, projects: list[tuple[str, dict]], name: str,
            owner_names: list[str] | None = None) -> tuple[str, str]:
    title = f"{month} 项目未更新提醒"
    body = [f"### {title}", "", f"{name}，以下 **{len(projects)}** 个项目在 {month} 没有业务信息更新：", ""]
    for index, (_key, row) in enumerate(projects, 1):
        code = str(row.get("code") or "—").strip()
        project_name = str(row.get("name") or "").strip()
        owner = (f"（负责人：{owner_names[index - 1]}）"
                 if owner_names and owner_names[index - 1] else "")
        body.append(f"{index}. **{code}** {project_name}{owner}")
    body.append("\n请打开驾驶舱核对并更新项目进展。")
    if config.PUSH_BOARD_URL:
        body.append(f"[打开驾驶舱]({config.PUSH_BOARD_URL})")
    return title, "\n".join(body)


def run(month: str, commit: bool = False, show_text: bool = False) -> None:
    month_bounds(month)
    projects = engine.fetch_dataset_rows_with_keys(["projects"]).get("projects", [])
    history = history_in_month(month)
    inactive = inactive_projects(projects, history)
    owners, missing = group_by_owner(inactive)
    roster = roster_http.fetch()
    batches, unresolved = batches_for(owners, roster, month)
    sent = already_sent(month, KIND)
    todo = [item for item in batches if item[0] not in sent]

    print(f"月份 {month}｜在管项目 {len(projects)} 个｜未更新 {len(inactive)} 个｜负责人 {len(owners)} 人")
    print(f"待发 {len(todo)} 条｜已成功发送 {len(batches) - len(todo)} 条｜未填负责人 {len(missing)} 个")
    for name, reason, rows in unresolved:
        print(f"  代为跟进：{name}，{len(rows)} 个项目，{reason}")
    if missing:
        print("  未填负责人项目：" + "、".join(missing))
    if show_text and batches:
        print("\n消息正文样例：\n" + batches[0][2])
    if not commit:
        print("预演结束，一条都没发。")
        return

    notifier = WorkNotifier()
    if not notifier.configured:
        raise SystemExit("钉钉推送应用未配置，无法发送。")
    failures = []
    for user_id, title, body, name, keys in todo:
        try:
            notifier.send_markdown([user_id], title, body)
            record(month, KIND, user_id, name, keys, True, None, title, body)
            print(f"  ✓ {name} → {user_id}")
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            record(month, KIND, user_id, name, keys, False, error, title, body)
            failures.append((name, error))
            print(f"  ✗ {name} → {user_id}  {error[:80]}")
    print(f"发送完成：成功 {len(todo) - len(failures)} 条，失败 {len(failures)} 条")
    if failures:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="项目月度未更新钉钉提醒")
    parser.add_argument("--month", help="检查月份 YYYY-MM，默认上一个自然月")
    parser.add_argument("--commit", action="store_true", help="实际发送；默认仅预演")
    parser.add_argument("--show-text", action="store_true", help="打印消息正文样例")
    args = parser.parse_args()
    month = args.month or previous_month()
    try:
        month_bounds(month)
    except ValueError as exc:
        parser.error(str(exc))
    if args.commit:
        with push_lock(month):
            run(month, True, args.show_text)
    else:
        run(month, False, args.show_text)


if __name__ == "__main__":
    try:
        main()
    except PushBusy as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(75) from exc
