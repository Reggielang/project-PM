"""PM 内部任务接口的凭证校验。"""
import hmac

from fastapi import HTTPException, Request

import config


def require_internal(request: Request) -> None:
    if not config.PM_API_KEY:
        raise HTTPException(status_code=503, detail="Internal task access is not configured.")
    supplied = request.headers.get("X-API-Key", "")
    if not hmac.compare_digest(supplied, config.PM_API_KEY):
        raise HTTPException(status_code=403, detail="Internal task access denied.")
