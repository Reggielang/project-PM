# -*- coding: utf-8 -*-
"""关键指标周通知：默认预演，显式提交才发送。"""
from __future__ import annotations

import argparse
import datetime as dt
import io
from contextlib import redirect_stdout
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from data import alerts, km, projects as project_rules  # noqa: E402
from dingtalk import roster as roster_mod, roster_http  # noqa: E402
from dingtalk.robot import WorkNotifier  # noqa: E402
from scripts.push_issue_reminder import PushBusy, already_sent, push_lock, record  # noqa: E402
from scripts.push_project_inactivity import group_by_owner  # noqa: E402
from db import engine, km_schema  # noqa: E402


BEIJING = dt.timezone(dt.timedelta(hours=8))
KIND = "km-weekly-update"


def period(now: dt.datetime | None = None) -> dict:
    now = (now or dt.datetime.now(BEIJING)).astimezone(BEIJING)
    monday = now.date() - dt.timedelta(days=now.weekday())
    start = monday - dt.timedelta(days=7)
    year, week, _ = monday.isocalendar()
    checked_year, checked_week, _ = start.isocalendar()
    deadline = dt.datetime.combine(monday + dt.timedelta(days=6), dt.time(23, 59), BEIJING)
    return {
        "week": f"{year:04d}-W{week:02d}",
        "checked_week": f"{checked_year:04d}-W{checked_week:02d}",
        "deadline": deadline.isoformat(),
        "check_start": start,
        "week_start": monday,
        "as_of": now.replace(tzinfo=None),
    }



def read_snapshot(window: dict) -> tuple[list[dict], dict, list[dict]]:
    """项目、活动台账与写入历史来自同一只读快照。"""
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            cur.execute("SELECT `payload` FROM `board_dataset_rows` "
                        "WHERE `dataset` = 'projects' AND `deleted_at` IS NULL ORDER BY `row_index`, `id`")
            projects = [json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
                        for r in cur.fetchall()]
            grouped = {}
            for module in km.MODULES:
                cur.execute(f"SELECT * FROM `{km_schema.table_name(module)}` "
                            "WHERE `deleted_at` IS NULL ORDER BY `id`")
                rows = []
                for record in cur.fetchall():
                    row = km_schema.columns_to_row(module, record)
                    # 物料也有业务代号 code，通知归属只认物理项目列。
                    row["code"] = record["project_code"]
                    rows.append((record["row_key"], row))
                grouped[module.dataset] = rows
            datasets = sorted(km.KM_DATASETS)
            cur.execute(
                "SELECT DISTINCT `dataset`, `row_key` FROM `board_row_history` "
                "WHERE `created_at` >= %s AND `created_at` <= %s "
                f"AND `dataset` IN ({','.join(['%s'] * len(datasets))})",
                (window["check_start"], window["as_of"], *datasets),
            )
            return projects, grouped, list(cur.fetchall())
    finally:
        try:
            conn.rollback()
        finally:
            conn.close()


def candidates(projects: list[dict], grouped: dict, history: list[dict],
               today: dt.date) -> tuple[list[dict], list[dict]]:
    by_code = {str(row.get("code") or "").strip(): row for row in projects}
    updated = {(row["dataset"], str(row["row_key"])) for row in history}
    pending, orphan = [], []
    for alert in alerts.build_alerts(grouped, today=today):
        dataset = km.MODULES_BY_KEY[alert["module"]].dataset
        key = str(alert["rowKey"])
        if (dataset, key) in updated:
            continue
        item = {**alert, "dataset": dataset, "identity": f"{dataset}|{key}"}
        matches = project_rules.resolve_source_code(alert["code"], set(by_code))
        item["projects"] = [by_code[code] for code in matches]
        (pending if matches else orphan).append(item)
    return pending, orphan



def compose(window: dict, name: str, items: list[dict]) -> tuple[str, str]:
    title = f"关键指标更新通知｜{window['week']}｜本周内必须更新"
    end = window["week_start"] - dt.timedelta(days=1)
    body = [f"### {title}", "",
            f"{name}，以下事项存在待处理预警，且在 {window['checked_week']}"
            f"（{window['check_start']} 至 {end}）没有更新记录：", ""]
    groups = {}
    for item in items:
        for project in item["projects"]:
            key = (project["code"], item["module"])
            group = groups.setdefault(key, {"project": project, "items": []})
            group["items"].append(item)
    for index, ((code, _module), group) in enumerate(groups.items(), 1):
        rows = group["items"]
        raw_codes = sorted({row["code"] for row in rows} - {code})
        suffix = f"（台账：{'、'.join(raw_codes)}）" if raw_codes else ""
        reasons = list(dict.fromkeys(reason["title"] for row in rows for reason in row["reasons"]))
        summary = "；".join(reasons[:2])
        if len(reasons) > 2:
            summary += f"等 {len(reasons)} 项预警原因"
        forwarded = sorted({name for row in rows for name in row["forwarded_for"]})
        via = f"（代为跟进：{'、'.join(forwarded)}）" if forwarded else ""
        body.append(f"{index}. **{code}**{suffix} {group['project'].get('name', '')} / "
                    f"{rows[0]['moduleTitle']}：**{len(rows)} 条**{via}；{summary}")
    deadline = dt.datetime.fromisoformat(window["deadline"])
    body.append(f"\n必须于本周日（{deadline:%Y-%m-%d}）23:59 前完成上述关键指标信息更新，"
                "请核对当前状态、计划日期和进展说明。此期限是信息更新时间，不改变业务原计划。")
    if config.PUSH_BOARD_URL:
        body.append(f"[打开驾驶舱]({config.PUSH_BOARD_URL})")
    return title, "\n".join(body)


def batches_for(items: list[dict], roster, window: dict) -> tuple[list[dict], list[str], list[tuple]]:
    recipients, unresolved, missing = {}, {}, set()
    for item in items:
        owners, no_owner = group_by_owner([(p["code"], p) for p in item["projects"]])
        missing.update(no_owner)
        for name, owned in owners.items():
            status, user_id, _dept = roster.resolve(name)
            forwarded = status != roster_mod.RESOLVED or not user_id
            if forwarded:
                unresolved[name] = "同名多人" if status == roster_mod.AMBIGUOUS else "花名册未找到"
                if not config.PUSH_FALLBACK_USER_IDS:
                    raise ValueError("有负责人无法匹配钉钉账号，但未配置代转收件人。")
                user_ids = config.PUSH_FALLBACK_USER_IDS
            else:
                user_ids = [user_id]
            for target in user_ids:
                recipient = recipients.setdefault(target, {"name": "代为跟进" if forwarded else name,
                                                             "items": {}})
                entry = recipient["items"].setdefault(
                    item["identity"], {**item, "projects": [], "forwarded_for": []})
                projects = {p["code"]: p for p in entry["projects"]}
                projects.update({key: p for key, p in owned})
                entry["projects"] = list(projects.values())
                if forwarded and name not in entry["forwarded_for"]:
                    entry["forwarded_for"].append(name)
    batches = []
    for user_id, recipient in sorted(recipients.items()):
        keys = sorted(recipient["items"])
        entries = [recipient["items"][key] for key in keys]
        title, text = compose(window, recipient["name"], entries)
        batches.append({"user_id": user_id, "name": recipient["name"], "keys": keys,
                        "title": title, "text": text})
    return batches, sorted(missing), sorted(unresolved.items())


def run(window: dict, commit: bool, show_text: bool) -> tuple[dict, int]:
    projects, grouped, history = read_snapshot(window)
    items, orphan = candidates(projects, grouped, history, window["as_of"].date())
    has_owner = any(str(p.get("owner") or "").strip() for item in items for p in item["projects"])
    roster = roster_http.fetch() if has_owner else None
    batches, missing, unresolved = batches_for(items, roster, window)
    sent = already_sent(window["week"], KIND) if batches else set()
    todo = [batch for batch in batches if batch["user_id"] not in sent]
    lines = [f"通知周 {window['week']}｜检查周 {window['checked_week']}"
             f"（{window['check_start']} 至 {window['week_start'] - dt.timedelta(days=1)}）",
             f"快照 {window['as_of']}（北京时间）｜截止 {window['deadline']}",
             f"在管项目 {len(projects)} 个｜待更新条目 {len(items)} 条｜待发 {len(todo)} 条｜"
             f"已成功发送 {len(batches) - len(todo)} 条"]
    for item in items + orphan:
        reasons = "；".join(f"{r['title']}：{r['detail']}" for r in item["reasons"])
        lines.append(f"  {item['identity']}｜{item['code']}｜{item['moduleTitle']}｜{reasons}")
    if orphan:
        lines.append("无法关联在管项目：" + "、".join(sorted({i["code"] for i in orphan})))
    if missing:
        lines.append("未填负责人项目：" + "、".join(missing))
    for name, reason in unresolved:
        lines.append(f"代为跟进：{name}，{reason}")
    if show_text:
        for batch in batches:
            lines.append(f"\n消息正文（{batch['name']}）：\n{batch['text']}")
    failed = 0
    if not commit:
        lines.append("预演结束，一条都没发。")
    elif todo:
        notifier = WorkNotifier()
        if not notifier.configured:
            raise RuntimeError("钉钉推送应用未配置，无法发送。")
        for batch in todo:
            error = None
            try:
                notifier.send_markdown([batch["user_id"]], batch["title"], batch["text"])
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                failed += 1
            record(window["week"], KIND, batch["user_id"], batch["name"], batch["keys"],
                   error is None, error, batch["title"], batch["text"])
            lines.append(f"  {'✗' if error else '✓'} {batch['name']} → {batch['user_id']}"
                         + (f"  {error[:120]}" if error else "（钉钉已受理）"))
    if commit:
        lines.append(f"发送完成：成功 {len(todo) - failed} 条，失败 {failed} 条")
    result = {key: window[key] for key in ("week", "checked_week", "deadline")}
    result.update(committed=commit, output="\n".join(lines))
    return result, int(failed > 0)


def execute(commit: bool = False, show_text: bool = False) -> tuple[dict, int]:
    window = period()
    if commit:
        with push_lock(f"{KIND}:{window['week']}"):
            return run(window, True, show_text)
    return run(window, False, show_text)


def main() -> None:
    parser = argparse.ArgumentParser(description="关键指标周度更新通知，要求当周完成信息更新")
    parser.add_argument("--commit", action="store_true", help="实际发送；默认预演")
    parser.add_argument("--show-text", action="store_true", help="包含通知正文")
    args = parser.parse_args()
    diagnostics = io.StringIO()
    try:
        with redirect_stdout(diagnostics):
            result, code = execute(args.commit, args.show_text)
    except PushBusy as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(75) from exc
    if diagnostics.getvalue():
        result["output"] += "\n" + diagnostics.getvalue().rstrip()
    print(json.dumps(result, ensure_ascii=False))
    if code:
        raise SystemExit(code)


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    main()
