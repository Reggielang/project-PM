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
APP_KEY = "dingjlsz2ww1kcuhp0rt"
APP_SECRET = "dwb5-QMSfkgQTRQBd-XkXl-8Dbb18EygFjs0IjcMZuiun2Tq4uWjJlsFM_H6umdY"
APP_TYPE = "APP_Z82Q76RIM52DIQE84XEB"           # 宜搭应用 ID
SYSTEM_TOKEN = "6F766QB1TS88ISCLONLO87TO0VXD3QQN3COSM9D2"
USER_ID = "17830685584775497"                   # 操作用户（表单权限按此人）
TOKEN_FILE = WORK / "token.json"                # token 缓存（兼容旧文件，无时间戳按 mtime 判断）

API_BASE = "https://api.dingtalk.com/v1.0"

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
    "max_tokens": int(os.environ.get("KIMI_MAX_TOKENS", "4096")),
}

def mysql_configured() -> bool:
    return bool(MYSQL["host"] and MYSQL["user"])


def kimi_configured() -> bool:
    """Return whether the OpenAI-compatible KIMI endpoint is configured."""
    return bool(KIMI["base_url"] and KIMI["model"])
