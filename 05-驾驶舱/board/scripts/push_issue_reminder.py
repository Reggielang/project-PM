# -*- coding: utf-8 -*-
"""每周给未闭环问题的责任人推一条钉钉待办，提醒更新进度及进度详情。

由服务器上的 cron / 计划任务每周一调一次：

    python scripts/push_issue_reminder.py                 # 预演，一条都不发
    python scripts/push_issue_reminder.py --commit        # 真发

**默认不发。** 这是本仓库第一个往外发消息的脚本，和迁移脚本最大的不同在于：
迁移写错了可以拿快照回滚，**消息发出去收不回**。所以先看名单再发，且不做成单一事务
——发到第 15 个人时挂了，前 14 条已经在人家手机上，回滚数据库只会让下次重复发。

收件人规则（当事人定的口径，2026-09-28 收紧）：

*   责任人在**化学药物研究所**里 → 推给本人。
*   有责任人、且责任人不在所内（含查不到、同名多人）→ 汇总推给兜底收件人
    （邓敏、张飘飘）代为跟进。**发出去的消息里不出现「兜底」字样**，只说「代为跟进」。
*   没填责任人的问题不推送——只有有负责人且不在所内的才发；预演时单独报数。

去重：同一周同一收件人只发一次，靠 ``board_push_log`` 的 ``once_key``。
**只有成功才算发过**，失败行不占去重键，下次重跑会补发。
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import config  # noqa: E402
from db import engine  # noqa: E402
from dingtalk import roster as roster_mod  # noqa: E402
from dingtalk import roster_http  # noqa: E402
from dingtalk.robot import WorkNotifier  # noqa: E402

KIND = "issue-reminder"
# 重定向测试单独记一种 kind：否则测试把 (周, 我) 这个去重键占掉，
# 正式跑的时候我该收的那条会被当成「本周已发过」跳掉。
KIND_TEST = "issue-reminder-test"
CLOSED = "已闭环"
NO_OWNER = "(未填责任人)"
PRIO_RANK = {"高": 0, "中": 1, "低": 2}


class PushBusy(RuntimeError):
    """同一周期的推送正在执行。"""


@contextmanager
def push_lock(week: str):
    """跨 CLI 与 HTTP 调用串行，锁住查询已发送记录至最后一条发完。"""
    lock_name = f"pm_board_issue_reminder:{week}"
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 0) AS `ok`", (lock_name,))
            acquired = cur.fetchone()["ok"] == 1
        if not acquired:
            raise PushBusy(f"{week} 的提醒正在推送，请稍后重试。")
        try:
            yield
        finally:
            with conn.cursor() as cur:
                cur.execute("SELECT RELEASE_LOCK(%s)", (lock_name,))
    finally:
        conn.close()


def text_of(value) -> str:
    return str(value if value is not None else "").strip()


def week_id(today: dt.date | None = None) -> str:
    """ISO 周，如 2026-W40。跨年那几天用 ISO 年而不是日历年，否则 12/31 和 1/1 会算成两周。"""
    year, week, _ = (today or dt.date.today()).isocalendar()
    return f"{year}-W{week:02d}"


def prog_done(prog) -> bool:
    """进度到 100% 视为活儿已干完，不催。库里 prog 是数字（0/10/…/100），顺手兜住 '100%' 写法。"""
    t = text_of(prog).rstrip("%").strip()
    try:
        return float(t) >= 100
    except ValueError:
        return False


def open_issues() -> list[tuple[str, dict]]:
    """未闭环 = 状态 ≠ 已闭环，且进度没到 100%。状态为空的也算——状态都没填，正是该催的。"""
    rows = engine.fetch_dataset_rows_with_keys(["issues"])["issues"]
    return [(k, r) for k, r in rows
            if text_of(r.get("status")) != CLOSED and not prog_done(r.get("prog"))]


def group_by_owner(rows: list[tuple[str, dict]]) -> dict[str, list[tuple[str, dict]]]:
    """按责任人展开。一条问题挂几个人，几个人都会收到。"""
    out: dict[str, list[tuple[str, dict]]] = {}
    for row_key, row in rows:
        names = [n for n in (text_of(row.get("resp")).split("、")) if n.strip()]
        for name in (names or [NO_OWNER]):
            out.setdefault(name.strip(), []).append((row_key, row))
    return out


def route(owners: dict[str, list], roster) -> tuple[dict, list]:
    """姓名 → 收件人。回 (直推 {姓名: (userid, 问题)}, 代转的 [(姓名, 原因, 问题)])。

    没填责任人的问题不进任何清单（2026-09-28 口径：只有有负责人且不在所内的
    才代转），条数由 main 单独报出来，不静默。"""
    direct: dict[str, tuple[str, list]] = {}
    fallback: list[tuple[str, str, list]] = []
    for name, issues in owners.items():
        if name == NO_OWNER:
            continue
        status, user_id, _dept = roster.resolve(name)
        if status == roster_mod.AMBIGUOUS:
            fallback.append((name, "组织里同名多人，不猜", issues))
        elif status != roster_mod.RESOLVED:
            fallback.append((name, "组织里查不到这个名字", issues))
        elif not roster.inside(name):
            fallback.append((name, "不在化学药物研究所", issues))
        else:
            direct[name] = (user_id, issues)
    return direct, fallback


def issue_line(index: int, row: dict, with_owner: bool = False) -> str:
    prio = text_of(row.get("prio")) or "—"
    desc = text_of(row.get("desc")) or "(无描述)"
    if len(desc) > 60:
        desc = desc[:60] + "…"
    target = text_of(row.get("targetYm")) or "未定"
    status = text_of(row.get("status")) or "未填状态"
    prog = text_of(row.get("prog"))
    who = f"（{text_of(row.get('resp')) or '未填责任人'}）" if with_owner else ""
    tail = f"{status} {prog}".strip()
    return (f"**{index}. [{prio}] {desc}**{who}\n"
            f"> 目标闭环 {target} ｜ 当前 {tail}\n")


def compose(title: str, lead: str, issues: list, with_owner: bool = False) -> tuple[str, str]:
    # 高→中→低，没填优先级的殿后；同级的保持原顺序（sorted 本来就稳定）。
    issues = sorted(issues, key=lambda kr: PRIO_RANK.get(text_of(kr[1].get("prio")), 3))
    body = [f"### {title}", "", lead, ""]
    for i, (_key, row) in enumerate(issues, 1):
        body.append(issue_line(i, row, with_owner))
    body.append("请在驾驶舱「问题闭环」里更新**进度**与**进度详情**；已经解决的请把状态改为「已闭环」。")
    if config.PUSH_BOARD_URL:
        body.append(f"\n[打开驾驶舱]({config.PUSH_BOARD_URL})")
    return title, "\n".join(body)


def already_sent(week: str, kind: str = KIND) -> set[str]:
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT `user_id` FROM `board_push_log` "
                        "WHERE `week` = %s AND `kind` = %s AND `ok` = 1", (week, kind))
            return {str(r["user_id"]) for r in cur.fetchall()}
    finally:
        conn.close()


def record(week: str, kind: str, user_id: str, name: str,
           row_keys: list[str], ok: bool, error: str | None,
           message_title: str, message_text: str) -> None:
    """一条一条地记。这里刻意不做批量——失败的那条也要留痕，且不能连累已成功的。"""
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO `board_push_log`(`week`,`kind`,`user_id`,`recipient_name`,"
                "`row_keys`,`ok`,`error`,`message_title`,`message_text`) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (week, kind, user_id, name[:64], json.dumps(row_keys, ensure_ascii=False),
                 1 if ok else 0, (error or None) and error[:255], message_title, message_text),
            )
        conn.commit()
    except Exception as exc:          # 记不上不该让已发出的消息变成"没发过"
        conn.rollback()
        print(f"    ! 结果没记进库：{type(exc).__name__}")
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="问题闭环周提醒推送")
    parser.add_argument("--commit", action="store_true", help="实际发送；不加则只预演")
    parser.add_argument("--refresh-roster", action="store_true", help="强制重拉花名册（约 3 分钟）")
    parser.add_argument("--week", default=None, help="覆盖周标识，默认取当前 ISO 周")
    parser.add_argument("--show-text", action="store_true", help="预演时打印消息正文全文")
    parser.add_argument("--redirect", default=None, metavar="USERID",
                        help="把所有消息改发给这一个人。名单照常算、正文照常出，"
                             "只是收件人换掉——自己试的时候用，不打扰别人。"
                             "走独立的 kind，不影响正式推送的按周去重")
    parser.add_argument("--limit", type=int, default=0, metavar="N",
                        help="只发前 N 条。配合 --redirect 用，免得一次收十几条")
    args = parser.parse_args()

    week = args.week or week_id()
    if args.commit:
        with push_lock(week):
            _run(args, week)
    else:
        _run(args, week)


def _run(args, week: str) -> None:
    rows = open_issues()
    owners = group_by_owner(rows)
    print(f"周次 {week}｜未闭环 {len(rows)} 条，涉及责任人 {len(owners)} 个")

    if args.refresh_roster:
        print("强制刷新花名册…")
        roster_mod.save_snapshot(roster_mod.build())
    print("从内部接口读取花名册…")
    roster = roster_http.fetch()
    age_h = (dt.datetime.now().timestamp() - roster.built_at) / 3600
    print(f"  {len(roster)} 个姓名，建于 {age_h:.1f} 小时前，重名 {len(roster.ambiguous_names)} 个")

    direct, fallback = route(owners, roster)
    fb_issues: list = []
    seen_keys: set[str] = set()
    for _name, _why, issues in fallback:
        for key, row in issues:
            if key not in seen_keys:
                seen_keys.add(key)
                fb_issues.append((key, row))

    print(f"\n直推 {len(direct)} 人 / {sum(len(v[1]) for v in direct.values())} 条")
    for name, (user_id, issues) in sorted(direct.items()):
        print(f"  {name:<8}{user_id:<20}{len(issues)} 条")
    print(f"代转 {len(fallback)} 人 / {len(fb_issues)} 条（去重后）")
    for name, why, issues in sorted(fallback):
        print(f"  {name:<8}{len(issues)} 条  —— {why}")
    no_owner = owners.get(NO_OWNER, [])
    if no_owner:
        print(f"另有 {len(no_owner)} 条没填责任人，按口径不推送")

    if not config.PUSH_FALLBACK_USER_IDS and fb_issues:
        raise SystemExit("\n没有配置兜底收件人（PUSH_FALLBACK_USER_IDS），"
                         f"但有 {len(fb_issues)} 条问题要走兜底。拒绝继续——"
                         "否则这些问题会被静默丢掉。")

    batches: list[tuple[list[str], str, str, str, list[str]]] = []
    for name, (user_id, issues) in sorted(direct.items()):
        title, text = compose("问题闭环待办提醒",
                              f"{name}，你名下有 **{len(issues)}** 条问题尚未闭环：", issues)
        batches.append(([user_id], title, text, name, [k for k, _ in issues]))
    if fb_issues:
        title, text = compose(
            "问题闭环待办提醒（代转）",
            f"以下 **{len(fb_issues)}** 条问题的责任人不在化学药物研究所或无法定位，请代为跟进：",
            fb_issues, with_owner=True)
        for user_id in config.PUSH_FALLBACK_USER_IDS:
            batches.append(([user_id], title, text, "代转", [k for k, _ in fb_issues]))

    if args.show_text and batches:
        print("\n" + "=" * 60 + "\n消息正文样例（第一条）：\n" + "=" * 60)
        print(batches[0][2])

    kind = KIND_TEST if args.redirect else KIND
    if args.redirect:
        # 收件人整体换掉，标题加前缀、正文首行点名原收件人——一口气收到十几条长得
        # 差不多的消息时，看不出哪条本该发给谁就没法核对。
        batches = [([args.redirect], f'【测试】{title}',
                    f'> 本条原应发给：**{name}**\n\n{text}', f'测试·{name}', keys)
                   for _ids, title, text, name, keys in batches]
        # 兜底那条会按收件人复制成好几份，重定向之后就是同一条内容发我好几遍。
        # 按正文去重，留一份——测试要看的是消息长什么样，不是收几遍。
        unique, seen_text = [], set()
        for item in batches:
            if item[2] in seen_text:
                continue
            seen_text.add(item[2])
            unique.append(item)
        batches = unique
    if args.limit > 0:
        batches = batches[: args.limit]

    sent = already_sent(week, kind)
    # 重定向时收件人全是同一个人，按 userid 去重会只剩一条，那就没法逐条看了。
    todo = batches if args.redirect else [b for b in batches if b[0][0] not in sent]
    skipped = len(batches) - len(todo)
    print(f"\n本周待发 {len(todo)} 条；{skipped} 条本周已成功发过，跳过")
    if args.redirect:
        print(f"** 重定向：全部改发给 {args.redirect}，kind={kind}，不影响正式去重 **")

    if not args.commit:
        print("\n预演结束，一条都没发。加 --commit 真发。")
        return

    notifier = WorkNotifier()
    if not notifier.configured:
        raise SystemExit("AgentId 或凭据没配置（DINGTALK_AGENT_ID），无法发送。")

    ok_n, bad = 0, []
    for user_ids, title, text, name, row_keys in todo:
        try:
            notifier.send_markdown(user_ids, title, text)
            ok_n += 1
            if not args.redirect:
                # 重定向测试不记：收件人只有一个，去重键第一条之后必撞，
                # 记了也只会刷一串假警报。去重记录是给正式推送用的。
                record(week, kind, user_ids[0], name, row_keys, True, None, title, text)
            print(f"  ✓ {name} → {user_ids[0]}")
        except Exception as exc:      # 单条失败不能中断其余——已发的收不回来
            msg = f"{type(exc).__name__}: {exc}"
            bad.append((name, user_ids[0], msg))
            if not args.redirect:
                record(week, kind, user_ids[0], name, row_keys, False, msg, title, text)
            print(f"  ✗ {name} → {user_ids[0]}  {msg[:80]}")

    print(f"\n发送完成：成功 {ok_n} 条，失败 {len(bad)} 条")
    if bad:
        print("失败清单（下次重跑会补发）：")
        for name, user_id, msg in bad:
            print(f"  - {name} {user_id}  {msg[:120]}")
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except PushBusy as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(75) from exc
