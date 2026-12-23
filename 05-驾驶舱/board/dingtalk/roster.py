"""按姓名查钉钉账号，供对外推送确定收件人。

这个模块做的事和 :mod:`dingtalk.directory` 正好相反：那边由不透明的 userid 查部门，
这里由**显示名**反查 userid。`directory` 的模块注释写着「display names are never used
as an identity key」——那条约束在这里依然成立，本模块的处理方式是：

*   同一个姓名在组织里对应多个账号时，**两个都不取**，标记为 ambiguous 交给调用方兜底。
*   查不到的姓名不猜、不模糊匹配。

问题台账的责任人字段存的就是顿号拼接的姓名串，短期内不会改成人员选择器，所以这条
由名字到账号的路必须存在；能做的是让它在有歧义时明确地失败，而不是悄悄推错人。

用的是单点登录那个应用的凭据（`DINGTALK_SSO_APP_*`），不是宜搭那套：
宜搭应用的通讯录授权范围只有五个研究室，而推送要覆盖全公司。反过来，SSO 应用没有
宜搭 API 权限——两套凭据各管各的，不能互换。
"""
from __future__ import annotations

import datetime as dt
import json
import time
from typing import Any, Iterable

from config import (
    DINGTALK_SSO_APP_KEY,
    DINGTALK_SSO_APP_SECRET,
    PUSH_INSTITUTE_DEPT_ID,
    ROSTER_CACHE_TTL,
)
from data.issue_departments import SNAPSHOT_KEY
from db import engine
from dingtalk.directory import DingTalkDirectoryClient, DingTalkDirectoryError


class RosterError(RuntimeError):
    """花名册取不到。不携带凭据或响应体。"""


# 解析结果的三种去向。调用方只需分辨「能不能直推」，但把原因分开记，
# 预演输出里才说得清某个人为什么进了兜底。
RESOLVED = "resolved"
AMBIGUOUS = "ambiguous"
UNKNOWN = "unknown"


class Roster:
    """一份{姓名 → 账号}索引的快照。"""

    def __init__(self, people: dict[str, dict[str, Any]], built_at: float,
                 memberships: list[tuple[str, str, int, str, bool]] | None = None,
                 department_paths: list[list[str]] | None = None):
        self.people = people
        self.built_at = built_at
        self.memberships = memberships
        self.department_paths = department_paths

    def __len__(self) -> int:
        return len(self.people)

    @property
    def ambiguous_names(self) -> list[str]:
        return sorted(n for n, v in self.people.items() if len(v.get("ids") or []) > 1)

    def resolve(self, name: str) -> tuple[str, str | None, str | None]:
        """姓名 → (状态, userid, 部门)。状态见 RESOLVED / AMBIGUOUS / UNKNOWN。"""
        key = str(name or "").strip()
        entry = self.people.get(key)
        if not entry:
            return UNKNOWN, None, None
        ids = list(entry.get("ids") or [])
        depts = list(entry.get("depts") or [])
        if len(ids) != 1:
            return AMBIGUOUS, None, "、".join(depts) or None
        return RESOLVED, ids[0], (depts[0] if depts else None)

    def inside(self, name: str) -> bool:
        """这个人在不在化学药物研究所。查不到的一律算不在。"""
        entry = self.people.get(str(name or "").strip())
        return bool(entry and entry.get("inside"))


def _read_directory(request, *args):
    """仅重试通讯录读取的暂时性网络失败，不重试授权拒绝和数据库写入。"""
    for attempt in range(3):
        try:
            return request(*args)
        except DingTalkDirectoryError as exc:
            cause = exc.__cause__
            if attempt == 2 or not isinstance(cause, OSError) or getattr(cause, 'code', 500) < 500:
                raise
            time.sleep(2 ** attempt)


def _authorized_roots(client: DingTalkDirectoryClient) -> list[int]:
    """应用的通讯录授权部门。根部门不在授权内时逐个部门拉会直接 50004，先问清楚。"""
    payload = _read_directory(client.get_json, "/auth/scopes")
    scopes = payload.get("auth_org_scopes") or {}
    roots = [int(x) for x in (scopes.get("authed_dept") or []) if str(x).strip()]
    if not roots:
        raise RosterError("应用没有任何通讯录授权部门，无法建立花名册。")
    return roots


def _walk_departments(client: DingTalkDirectoryClient, roots: Iterable[int]) -> dict[int, dict]:
    """部门树，带父子关系。父子关系是为了免掉第二趟接口——「所内」那棵子树可以直接算。"""
    out: dict[int, dict] = {}
    queue = [(int(r), None) for r in roots]
    while queue:
        dept_id, parent = queue.pop(0)
        if dept_id in out:
            continue
        detail = _read_directory(client.post_json, "/topapi/v2/department/get", {"dept_id": dept_id})
        result = detail.get("result") or {}
        out[dept_id] = {
            "name": str(result.get("name") or ""),
            "parent": int(result.get("parent_id")) if result.get("parent_id") is not None else parent,
        }
        subs = _read_directory(client.post_json, "/topapi/v2/department/listsub", {"dept_id": dept_id})
        for sub in (subs.get("result") or []):
            sub_id = sub.get("dept_id")
            if sub_id is not None and int(sub_id) not in out:
                queue.append((int(sub_id), dept_id))
    return out


def _department_paths(departments: dict[int, dict]) -> list[list[str]]:
    paths = []
    for dept_id in departments:
        branch = []
        seen = set()
        while dept_id in departments:
            name = departments[dept_id]["name"].strip()
            if dept_id in seen or not name:
                raise RosterError("部门层级不完整，保留上次通讯录。")
            seen.add(dept_id)
            branch.append(name)
            dept_id = departments[dept_id]["parent"]
        paths.append(branch[::-1])
    return paths


def subtree_ids(departments: dict[int, dict], root: int) -> set[int]:
    """root 及其全部后代。root 不在树里就回空集——调用方据此判断配错了部门 id。"""
    root = int(root)
    if root not in departments:
        return set()
    kept = {root}
    changed = True
    while changed:           # 部门表是扁平的父指针，反复扫到不再增长为止
        changed = False
        for dept_id, info in departments.items():
            if dept_id not in kept and info.get("parent") in kept:
                kept.add(dept_id)
                changed = True
    return kept


def _walk_members(
    client: DingTalkDirectoryClient,
    departments: dict[int, dict],
    inside_ids: set[int],
) -> tuple[dict[str, dict], list[tuple[str, str, int, str, bool]]]:
    people: dict[str, dict] = {}
    memberships: list[tuple[str, str, int, str, bool]] = []
    seen_memberships: set[tuple[str, int]] = set()
    for dept_id, info in departments.items():
        dept_name = info.get("name") or ""
        cursor: int | None = 0
        while cursor is not None:
            page = _read_directory(client.post_json,
                "/topapi/v2/user/list",
                {"dept_id": dept_id, "cursor": cursor, "size": 100},
            ).get("result") or {}
            for user in (page.get("list") or []):
                name = str(user.get("name") or "").strip()
                user_id = str(user.get("userid") or "").strip()
                if not name or not user_id:
                    continue
                membership_key = (user_id, dept_id)
                if membership_key not in seen_memberships:
                    seen_memberships.add(membership_key)
                    memberships.append((user_id, name, dept_id, dept_name, dept_id in inside_ids))
                entry = people.setdefault(name, {"ids": [], "depts": [], "inside": False})
                if user_id not in entry["ids"]:
                    entry["ids"].append(user_id)
                if dept_name and dept_name not in entry["depts"]:
                    entry["depts"].append(dept_name)
                # 一个人可能挂在多个部门下，只要有一个在研究所里就算所内。
                if dept_id in inside_ids:
                    entry["inside"] = True
            cursor = page.get("next_cursor") if page.get("has_more") else None
    return people, memberships


def build(client: DingTalkDirectoryClient | None = None) -> Roster:
    """现拉一份花名册。全公司近六百个部门，这一趟要几分钟，所以平时走缓存。"""
    client = client or DingTalkDirectoryClient(DINGTALK_SSO_APP_KEY, DINGTALK_SSO_APP_SECRET)
    if not client.configured:
        raise RosterError("推送应用的凭据没配置，无法建立花名册。")
    departments = _walk_departments(client, _authorized_roots(client))
    inside_ids = subtree_ids(departments, PUSH_INSTITUTE_DEPT_ID)
    if not inside_ids:
        raise RosterError(
            f"配置的研究所部门 {PUSH_INSTITUTE_DEPT_ID} 不在可见的部门树里，"
            "「所内」会判成空集、所有人涌向兜底。拒绝继续。")
    people, memberships = _walk_members(client, departments, inside_ids)
    if not people:
        # 空索引比拉取失败更危险：所有人都会被判成「查不到」而涌向兜底收件人，
        # 一条消息里塞进全部未闭环问题。宁可报错不发。
        raise RosterError("花名册是空的，拒绝按「全员查不到」继续。")
    return Roster(people, time.time(), memberships, _department_paths(departments))


def load_snapshot(ttl: float | None = None) -> Roster | None:
    """从数据库读取上一份完整花名册；无数据或过期返回 None。"""
    ttl = ROSTER_CACHE_TTL if ttl is None else ttl
    conn = engine.get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT `user_id`, `display_name`, `department_id`, `department_name`, "
                "`inside_institute`, `snapshot_at` FROM `board_roster_members` "
                "ORDER BY `department_id`, `user_id`"
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    if not rows:
        return None
    built_at = rows[0]["snapshot_at"].replace(tzinfo=dt.timezone.utc).timestamp()
    if ttl >= 0 and (time.time() - built_at) > ttl:
        return None
    people: dict[str, dict] = {}
    for row in rows:
        name = row["display_name"]
        entry = people.setdefault(name, {"ids": [], "depts": [], "inside": False})
        if row["user_id"] not in entry["ids"]:
            entry["ids"].append(row["user_id"])
        dept_name = row["department_name"]
        if dept_name and dept_name not in entry["depts"]:
            entry["depts"].append(dept_name)
        if row["inside_institute"]:
            entry["inside"] = True
    return Roster(people, built_at)


def save_snapshot(roster: Roster) -> None:
    """在一笔事务内替换全部部门归属，失败时旧快照仍可读。"""
    if not roster.memberships:
        raise RosterError("花名册没有部门归属记录，拒绝替换已保存的快照。")
    snapshot_at = dt.datetime.fromtimestamp(roster.built_at, dt.timezone.utc).replace(tzinfo=None)
    conn = engine.get_conn()
    locked = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK('board_roster_refresh', 0) AS acquired")
            locked = cur.fetchone()["acquired"] == 1
            if not locked:
                raise RosterError("已有花名册刷新正在写入，请稍后重试。")
            cur.execute("SELECT MAX(`snapshot_at`) AS snapshot_at FROM `board_roster_members`")
            latest = cur.fetchone()["snapshot_at"]
            if latest is not None and latest > snapshot_at:
                raise RosterError("数据库里已有更新的花名册快照，拒绝用旧快照覆盖。")
            cur.execute("DELETE FROM `board_roster_members`")
            cur.executemany(
                "INSERT INTO `board_roster_members` "
                "(`user_id`, `display_name`, `department_id`, `department_name`, "
                "`inside_institute`, `snapshot_at`) VALUES (%s, %s, %s, %s, %s, %s)",
                [(user_id, name, dept_id, dept_name, int(inside), snapshot_at)
                 for user_id, name, dept_id, dept_name, inside in roster.memberships],
            )
            if roster.department_paths:
                # 与成员快照共用上述刷新锁和事务，任一写入失败都保留旧版本。
                cur.execute(
                    "INSERT INTO `board_shared_state` (`k`, `payload`, `updated_by`) VALUES (%s, %s, 'roster') "
                    "ON DUPLICATE KEY UPDATE `payload` = VALUES(`payload`), `updated_by` = VALUES(`updated_by`)",
                    (SNAPSHOT_KEY, json.dumps(roster.department_paths, ensure_ascii=False)),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            if locked:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK('board_roster_refresh')")
        finally:
            conn.close()


def get(refresh: bool = False, client: DingTalkDirectoryClient | None = None) -> Roster:
    """拿一份可用的花名册：优先数据库快照，过期就重拉。

    重拉失败而快照还在（只是过期了）时用旧的——一份两天前的花名册，
    远好过因为拉不到而把所有人推给兜底。
    """
    if not refresh:
        cached = load_snapshot()
        if cached is not None:
            return cached
    try:
        roster = build(client)
    except (RosterError, DingTalkDirectoryError):
        stale = load_snapshot(ttl=-1)
        if stale is not None:
            return stale
        raise
    save_snapshot(roster)
    return roster
