# -*- coding: utf-8 -*-
"""集中配置：宜搭权限表凭据 + 钉钉登录 + MySQL 底单库"""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent          # 05-驾驶舱/board
WORK = BASE.parent                              # 05-驾驶舱
ROOT = WORK.parent                              # 项目根

ENV_FILE = ROOT / ".env"


def _load_env_file(path: Path):
    """Load simple KEY=VALUE settings without overwriting explicit env vars."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        if not separator or not key.strip():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


_load_env_file(ENV_FILE)

# ---- 宜搭应用凭证：只用于读权限表，不再读写任何业务表单 ----
APP_KEY = os.environ.get("DINGTALK_APP_KEY", "")
APP_SECRET = os.environ.get("DINGTALK_APP_SECRET", "")
APP_TYPE = os.environ.get("DINGTALK_APP_TYPE", "")
SYSTEM_TOKEN = os.environ.get("DINGTALK_SYSTEM_TOKEN", "")
# 宜搭 API 的调用者上下文（一个对权限表有权限的固定账号），与登录人无关。
USER_ID = os.environ.get("DINGTALK_USER_ID", "")
TOKEN_FILE = Path(os.environ.get("DINGTALK_TOKEN_FILE", str(ROOT / ".dingtalk_token.json")))

# ---- 钉钉登录 ----
DINGTALK_CORP_ID = os.environ.get("DINGTALK_CORP_ID", "").strip()
DINGTALK_SSO_API_BASE = os.environ.get(
    "DINGTALK_SSO_API_BASE", "https://api.dingtalk.com/v1.0"
).rstrip("/")
DINGTALK_SSO_LEGACY_API_BASE = os.environ.get(
    "DINGTALK_SSO_LEGACY_API_BASE", "https://oapi.dingtalk.com"
).rstrip("/")
DINGTALK_SSO_AUTHORIZE_URL = os.environ.get(
    "DINGTALK_SSO_AUTHORIZE_URL", "https://login.dingtalk.com/oauth2/auth"
).strip()
DINGTALK_SSO_REDIRECT_URI = os.environ.get("DINGTALK_SSO_REDIRECT_URI", "").strip()
DINGTALK_SSO_APP_KEY = os.environ.get("DINGTALK_SSO_APP_KEY", "").strip() or APP_KEY
DINGTALK_SSO_APP_SECRET = os.environ.get("DINGTALK_SSO_APP_SECRET", "").strip() or APP_SECRET

# ---- 对外推送（问题闭环周提醒）----
# 用的是单点登录那个应用：它的通讯录授权范围是全公司（592 个部门 / 1549 人），
# 而宜搭那个应用只授权了五个研究室。反过来 SSO 应用没有宜搭 API 权限，两者不能互换。
DINGTALK_AGENT_ID = os.environ.get("DINGTALK_AGENT_ID", "").strip()
# 「所内」= 化学药物研究所这棵子树。所内责任人推给本人，其余统一推给兜底收件人。
PUSH_INSTITUTE_DEPT_ID = os.environ.get("PUSH_INSTITUTE_DEPT_ID", "70254028").strip()
# 兜底收件人的 userid，逗号分隔。解析不到就没人兜底，脚本会拒绝发送而不是静默丢弃。
PUSH_FALLBACK_USER_IDS = tuple(
    x.strip() for x in os.environ.get("PUSH_FALLBACK_USER_IDS", "").split(",") if x.strip()
)
# 消息里回驾驶舱的链接。
PUSH_BOARD_URL = os.environ.get("PUSH_BOARD_URL", "").strip()
ROSTER_CACHE_TTL = float(os.environ.get("ROSTER_CACHE_TTL", 7 * 24 * 3600))
BOARD_INTERNAL_URL = os.environ.get("BOARD_INTERNAL_URL", "http://127.0.0.1:8000")
PM_API_KEY = os.environ.get("PM_API_KEY", "").strip()

# ---- 浏览器会话 ----
# Set false only for local HTTP development. Production must use HTTPS.
BOARD_AUTH_ENABLED = os.environ.get(
    "BOARD_AUTH_ENABLED", "true"
).strip().lower() in {"1", "true", "yes", "on"}
BOARD_SESSION_SECRET = os.environ.get("BOARD_SESSION_SECRET", "")
BOARD_SESSION_MAX_AGE_SECONDS = max(
    300, int(os.environ.get("BOARD_SESSION_MAX_AGE_SECONDS", str(8 * 60 * 60)))
)
BOARD_SESSION_SECURE = os.environ.get(
    "BOARD_SESSION_SECURE", "true"
).strip().lower() in {"1", "true", "yes", "on"}
# 权限表读取结果的缓存时长；宜搭改完权限最迟这么久生效。
BOARD_PERMISSION_CACHE_SECONDS = max(
    0, int(os.environ.get("BOARD_PERMISSION_CACHE_SECONDS", "60"))
)
# 登录留痕记来源 IP。默认只认 TCP 对端地址：X-Forwarded-For 是客户端可以随便写的头，
# 前面没有反向代理时认它，等于让人自己填一个假 IP 进审计日志。
# 确实挂了 nginx/SLB（它会覆写这个头）再打开，否则别开。
BOARD_TRUST_PROXY_IP = os.environ.get(
    "BOARD_TRUST_PROXY_IP", "false"
).strip().lower() in {"1", "true", "yes", "on"}

# ---- 日志 ----
# root logger 默认没有 handler、阈值是 WARNING，全项目的 LOGGER.info 一条都出不来；
# uvicorn 只配置自己那几个 logger，不管 root。入口 api/main.py 按这个级别配一次。
BOARD_LOG_LEVEL = os.environ.get("BOARD_LOG_LEVEL", "INFO").strip().upper()

# ---- 私有化大模型（AI 分析）----
# 只在内网调用，配置留在服务端：模型服务不返回 CORS 头，浏览器直连发不出去；
# 而且地址与 key 不该交给每个访问者。前端只调 /api/ai/analyze。
AI_URL = os.environ.get("BOARD_AI_URL", "").strip().rstrip("/")
AI_MODEL = os.environ.get("BOARD_AI_MODEL", "").strip()
AI_KEY = os.environ.get("BOARD_AI_KEY", "").strip()
AI_TIMEOUT_SECONDS = max(5, int(os.environ.get("BOARD_AI_TIMEOUT_SECONDS", "120")))

# ---- MySQL 底单库 ----
MYSQL = {
    "host": os.environ.get("PM_MYSQL_HOST", ""),
    "port": int(os.environ.get("PM_MYSQL_PORT", "3306")),
    "user": os.environ.get("PM_MYSQL_USER", ""),
    "password": os.environ.get("PM_MYSQL_PASS", ""),
    "db": os.environ.get("PM_MYSQL_DB", "project"),
    "charset": "utf8mb4",
}


def mysql_configured() -> bool:
    return bool(MYSQL["host"] and MYSQL["user"])


def ai_configured() -> bool:
    return bool(AI_URL and AI_MODEL)
