"""PM 内部任务接口的凭证校验。"""
import hmac

from fastapi import HTTPException, Request

import config
from dingtalk.roster_http import internal_token


def require_internal(request: Request) -> None:
    if not config.BOARD_SESSION_SECRET:
        raise HTTPException(status_code=503, detail="Internal task access is not configured.")
    expected = internal_token(config.BOARD_SESSION_SECRET)
    supplied = request.headers.get("X-Board-Internal-Token", "")
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Internal task access denied.")
