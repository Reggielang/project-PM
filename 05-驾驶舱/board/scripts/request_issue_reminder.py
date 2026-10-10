# -*- coding: utf-8 -*-
"""向 PM 内部接口请求预演或发送周提醒，供 cron 调用。"""
import argparse
import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from dingtalk.roster_http import internal_token  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="请求 PM 内部周提醒接口")
    parser.add_argument("--commit", action="store_true", help="实际发送；不加则预演")
    parser.add_argument("--week", help="指定 ISO 周，默认本周")
    args = parser.parse_args()
    body = {"commit": args.commit}
    if args.week:
        body["week"] = args.week
    request = Request(
        config.BOARD_INTERNAL_URL.rstrip("/") + "/internal/issue-reminders",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "X-Board-Internal-Token": internal_token(config.BOARD_SESSION_SECRET)},
        method="POST",
    )
    try:
        with urlopen(request, timeout=930) as response:
            payload = json.load(response)
    except HTTPError as exc:
        print(f"周提醒接口失败：HTTP {exc.code}。", file=sys.stderr)
        try:
            detail = json.load(exc).get("detail")
        except (ValueError, AttributeError):
            detail = None
        if isinstance(detail, dict):
            print(detail.get("output", ""), file=sys.stderr)
            print(detail.get("error", ""), file=sys.stderr)
        elif detail:
            print(detail, file=sys.stderr)
        raise SystemExit(1) from exc
    except (URLError, OSError, ValueError) as exc:
        print(f"周提醒接口失败：{type(exc).__name__}。", file=sys.stderr)
        raise SystemExit(1) from exc
    print(payload["output"], end="")


if __name__ == "__main__":
    main()
