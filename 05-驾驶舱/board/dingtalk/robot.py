"""钉钉工作通知发送。

和 :mod:`dingtalk.directory` 刻意分开——那边的注释已经写明这条边界：读组织架构和发消息
的失败语义不一样。读失败可以重试、可以退回缓存；**消息发出去收不回**，所以这里的每一个
调用都要能单独记结果，不能包在一个「要么全成要么全败」的事务里。

用的是单点登录那个应用的凭据 + 它的数字 AgentId。注意 AgentId 不是 AppKey：
AppKey 长 ``dingxxxxxxxx`` 这样，AgentId 是一串数字，两者在开发者后台是两个字段。

**异步接口**：``asyncsend_v2`` 返回 task_id 就算受理，不代表已送达。所以本模块的
「成功」只能理解为「钉钉收下了」，投递失败（比如对方停用）不会在这里体现。
"""
from __future__ import annotations

import json
from typing import Any, Callable, Iterable, Mapping, Sequence
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import DINGTALK_AGENT_ID, DINGTALK_SSO_APP_KEY, DINGTALK_SSO_APP_SECRET
from dingtalk.directory import DingTalkDirectoryClient, DingTalkDirectoryError

LEGACY_API_BASE = "https://oapi.dingtalk.com"
SEND_PATH = "/topapi/message/corpconversation/asyncsend_v2"
# 钉钉单次工作通知最多 100 个接收人。本功能是一人一条，正常到不了，兜底合并时可能。
MAX_RECIPIENTS = 100


class RobotError(RuntimeError):
    """发送失败。不携带凭据。"""


def _default_transport(url: str, body: Mapping[str, Any]) -> dict[str, Any]:
    request = Request(
        url,
        data=json.dumps(dict(body), ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RobotError("DingTalk work-notification request failed.") from exc


class WorkNotifier:
    """把 markdown 工作通知发给指定 userid。

    ``transport`` 只为测试而存在：用例不该真的往人手机上发东西。
    """

    def __init__(
        self,
        agent_id: str = DINGTALK_AGENT_ID,
        app_key: str = DINGTALK_SSO_APP_KEY,
        app_secret: str = DINGTALK_SSO_APP_SECRET,
        transport: Callable[[str, Mapping[str, Any]], dict[str, Any]] | None = None,
    ):
        self.agent_id = str(agent_id or "").strip()
        self._client = DingTalkDirectoryClient(app_key, app_secret)
        self._transport = transport or _default_transport

    @property
    def configured(self) -> bool:
        return bool(self.agent_id and self._client.configured)

    def send_markdown(self, user_ids: Sequence[str], title: str, text: str) -> str:
        """发一条，返回 task_id。失败抛 RobotError——由调用方决定怎么记。"""
        targets = [str(u).strip() for u in user_ids if str(u).strip()]
        if not targets:
            raise RobotError("没有接收人。")
        if len(targets) > MAX_RECIPIENTS:
            raise RobotError(f"一次最多 {MAX_RECIPIENTS} 个接收人，给了 {len(targets)} 个。")
        if not self.configured:
            raise RobotError("推送应用的 AgentId 或凭据没配置。")
        try:
            token = self._client.access_token()
        except DingTalkDirectoryError as exc:
            raise RobotError("取 access_token 失败。") from exc
        url = f"{LEGACY_API_BASE}{SEND_PATH}?{urlencode({'access_token': token})}"
        payload = self._transport(url, {
            "agent_id": self.agent_id,
            "userid_list": ",".join(targets),
            "msg": {"msgtype": "markdown", "markdown": {"title": title, "text": text}},
        })
        if not isinstance(payload, dict) or payload.get("errcode") not in (None, 0):
            # errmsg 是钉钉给的说明（比如「应用尚未开通权限」），对排查有用且不含凭据。
            raise RobotError(f"钉钉拒绝了这条消息：{payload.get('errmsg') if isinstance(payload, dict) else payload}")
        return str(payload.get("task_id") or "")


def send_many(
    notifier: WorkNotifier,
    batches: Iterable[tuple[Sequence[str], str, str]],
) -> list[dict[str, Any]]:
    """逐条发，逐条记结果。

    **不抛异常、不中断。** 第 15 条失败时前 14 条已经在人家手机上了，抛出去只会让调用方
    以为整批没发、下次重跑再发一遍。所以失败也返回一行结果，由调用方汇总。
    """
    results: list[dict[str, Any]] = []
    for user_ids, title, text in batches:
        row: dict[str, Any] = {"user_ids": list(user_ids), "title": title, "ok": False}
        try:
            row["task_id"] = notifier.send_markdown(user_ids, title, text)
            row["ok"] = True
        except RobotError as exc:
            row["error"] = str(exc)[:240]
        results.append(row)
    return results
