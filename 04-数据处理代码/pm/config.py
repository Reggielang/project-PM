# -*- coding: utf-8 -*-
"""集中配置：宜搭应用凭证 + 数据库连接（DB 连接由部署方填环境变量或此处）"""
import os, json
from pathlib import Path

BASE = Path(__file__).resolve().parent          # 04-数据处理代码/pm
WORK = BASE.parent                              # 04-数据处理代码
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

# ---- 宜搭应用凭证（钉钉企业内部应用，凭据由用户提供） ----
APP_KEY = os.environ.get("DINGTALK_APP_KEY", "")
APP_SECRET = os.environ.get("DINGTALK_APP_SECRET", "")
APP_TYPE = os.environ.get("DINGTALK_APP_TYPE", "")
SYSTEM_TOKEN = os.environ.get("DINGTALK_SYSTEM_TOKEN", "")
USER_ID = os.environ.get("DINGTALK_USER_ID", "")
# Pipeline browser authentication uses the same internal DingTalk app but a
# user-scoped OAuth token.  USER_ID above remains the fixed YiDa API context.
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
# Optional dedicated H5 app credentials. Empty values deliberately fall back
# to the existing internal app so a second cockpit app is not required.
DINGTALK_SSO_APP_KEY = os.environ.get("DINGTALK_SSO_APP_KEY", "").strip() or APP_KEY
DINGTALK_SSO_APP_SECRET = os.environ.get("DINGTALK_SSO_APP_SECRET", "").strip() or APP_SECRET
# token 是运行时凭据缓存，默认放在根目录的忽略文件中，不再使用 Git 跟踪的旧文件。
TOKEN_FILE = Path(os.environ.get("DINGTALK_TOKEN_FILE", str(ROOT / ".dingtalk_token.json")))

API_BASE = os.environ.get("DINGTALK_API_BASE", "https://api.dingtalk.com/v1.0").rstrip("/")

# ---- 钉钉企业机器人（单聊主动推送；收件人名单来自宜搭表单）----
DINGTALK_ROBOT = {
    "app_key": APP_KEY,
    "app_secret": APP_SECRET,
    "robot_code": os.environ.get("DINGTALK_ROBOT_CODE", "").strip(),
    "api_base": API_BASE,
}

# Optional additional command allowlist. The project-level permission always
# comes from the YiDa "导出F7 + 项目" recipient route; this list narrows it
# further when operations wants a separate global allowlist.
DINGTALK_F7_COMMAND_USER_IDS = frozenset(
    item.strip() for item in os.environ.get("DINGTALK_F7_COMMAND_USER_IDS", "").split(",") if item.strip()
)


def _optional_int_env(name, default):
    """读取可选整数配置；空值表示由下游服务决定上限。"""
    raw = os.environ.get(name)
    if raw is None:
        return default
    raw = raw.strip()
    return None if raw == "" else int(raw)

# ---- 公司数据库（MySQL，部署时填） ----
# 优先环境变量，未设置则不落库（dump/dry-run 模式可用）
MYSQL = {
    "host": os.environ.get("PM_MYSQL_HOST", ""),
    "port": int(os.environ.get("PM_MYSQL_PORT", "3306")),
    "user": os.environ.get("PM_MYSQL_USER", ""),
    "password": os.environ.get("PM_MYSQL_PASS", ""),
    "db": os.environ.get("PM_MYSQL_DB", "pm_dashboard"),
    "charset": "utf8mb4",
}

# ---- KIMI（OpenAI 兼容协议，由部署环境在 .env 中配置）----
KIMI = {
    "base_url": os.environ.get("KIMI_BASE_URL", "").rstrip("/"),
    "model": os.environ.get("KIMI_MODEL", ""),
    "api_key": os.environ.get("KIMI_API_KEY", ""),
    "timeout_seconds": int(os.environ.get("KIMI_TIMEOUT_SECONDS", "90")),
    # 流式对话连接独立限时，避免单个浏览器请求长期占用 API 连接。
    "stream_timeout_seconds": int(os.environ.get("KIMI_STREAM_TIMEOUT_SECONDS", "60")),
    # 留空时不向 KIMI 发送 max_tokens，由 KIMI 网关/模型自身决定输出上限。
    "max_tokens": _optional_int_env("KIMI_MAX_TOKENS", 4096),
}

# Pipeline AI 对话只读展示；更高配额需通过受控容量评估后再调整。
AI_CHAT_MAX_OUTPUT_CHARS = max(1000, int(os.environ.get("AI_CHAT_MAX_OUTPUT_CHARS", "12000")))
AI_CHAT_MAX_CONCURRENT_PER_USER = max(1, int(os.environ.get("AI_CHAT_MAX_CONCURRENT_PER_USER", "2")))

# Backend API credentials are independent from DingTalk and model credentials.
API_KEY = os.environ.get("PM_API_KEY", "")
DASHBOARD_AUTH_ENABLED = os.environ.get(
    "DASHBOARD_AUTH_ENABLED", "true"
).strip().lower() in {"1", "true", "yes", "on"}
DASHBOARD_SESSION_SECRET = os.environ.get("DASHBOARD_SESSION_SECRET", "")
DASHBOARD_SESSION_MAX_AGE_SECONDS = max(
    300, int(os.environ.get("DASHBOARD_SESSION_MAX_AGE_SECONDS", str(8 * 60 * 60)))
)
# Set false only for local HTTP development. Production must use HTTPS.
DASHBOARD_SESSION_SECURE = os.environ.get(
    "DASHBOARD_SESSION_SECURE", "true"
).strip().lower() in {"1", "true", "yes", "on"}
WORKER_POLL_SECONDS = max(1, int(os.environ.get("PM_WORKER_POLL_SECONDS", "2")))
# Keep this stable for one deployed worker so restart recovery can safely
# requeue only that worker's abandoned RUNNING jobs.
WORKER_ID = os.environ.get("PM_WORKER_ID", "pm-worker-1")

# Dashboard metrics are recalculated by a dedicated scheduler so the API job
# worker remains available for on-demand reports, exports, and deliveries.
DASHBOARD_REFRESH_INTERVAL_SECONDS = max(
    60, int(os.environ.get("PM_DASHBOARD_REFRESH_INTERVAL_SECONDS", "3600"))
)
DASHBOARD_REFRESH_ON_START = os.environ.get(
    "PM_DASHBOARD_REFRESH_ON_START", "true"
).strip().lower() in {"1", "true", "yes", "on"}

# DingTalk directory lookups run in a separate worker.  A daily interval is
# enough for department changes and keeps dashboard refreshes independent of
# the remote directory API.
DIRECTORY_SYNC_INTERVAL_SECONDS = max(
    60, int(os.environ.get("PM_DIRECTORY_SYNC_INTERVAL_SECONDS", "86400"))
)
DIRECTORY_SYNC_ON_START = os.environ.get(
    "PM_DIRECTORY_SYNC_ON_START", "true"
).strip().lower() in {"1", "true", "yes", "on"}

# F7/F8 is reconciled by its own container so dashboard/report workers stay
# responsive while YiDa rows are read and updated.
F7_SYNC_INTERVAL_SECONDS = max(
    60, int(os.environ.get("PM_F7_SYNC_INTERVAL_SECONDS", "1800"))
)
F7_SYNC_ON_START = os.environ.get(
    "PM_F7_SYNC_ON_START", "false"
).strip().lower() in {"1", "true", "yes", "on"}

def mysql_configured() -> bool:
    return bool(MYSQL["host"] and MYSQL["user"])


def kimi_configured() -> bool:
    """Return whether the OpenAI-compatible KIMI endpoint is configured."""
    return bool(KIMI["base_url"] and KIMI["model"])


def dingtalk_robot_configured() -> bool:
    """Return whether shared enterprise-robot credentials exist; audiences are checked per delivery type."""
    return bool(
        DINGTALK_ROBOT["app_key"]
        and DINGTALK_ROBOT["app_secret"]
        and DINGTALK_ROBOT["robot_code"]
    )
