#!/usr/bin/env bash
# Scheduled directory-sync, dashboard-refresh, and F7-sync are rebuilt and
# restarted with the API, queue worker, and bot.
# PM 服务部署脚本：在服务器仓库根目录执行。
# 只更新代码、构建镜像并重建 API、任务和定时服务，不启动或重建 MySQL。
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

REMOTE="${DEPLOY_REMOTE:-origin}"
MIGRATE="${SKIP_DB_MIGRATION:-0}"

fail() {
    printf '部署失败：%s\n' "$1" >&2
    exit 1
}

command -v git >/dev/null 2>&1 || fail "未找到 git"
command -v docker >/dev/null 2>&1 || fail "未找到 docker"
docker compose version >/dev/null 2>&1 || fail "当前 Docker 不支持 docker compose"

[[ -f "$ROOT_DIR/.env" ]] || fail "缺少项目根目录 .env；请先配置数据库、宜搭、KIMI 和 PM_API_KEY"
[[ -f "$ROOT_DIR/docker-compose.yml" ]] || fail "当前目录不是项目仓库根目录"

TOP_LEVEL="$(git rev-parse --show-toplevel 2>/dev/null)" || fail "当前目录不是 Git 仓库"
[[ "$TOP_LEVEL" == "$ROOT_DIR" ]] || fail "脚本必须从 Git 仓库根目录执行"

BRANCH="${DEPLOY_BRANCH:-$(git symbolic-ref --quiet --short HEAD 2>/dev/null || true)}"
[[ -n "$BRANCH" ]] || fail "当前仓库处于 detached HEAD，请设置 DEPLOY_BRANCH 后重试"

# deploy.sh 可能是首次手工复制到服务器的未跟踪文件；忽略它自身，
# 但仍然阻止任何业务代码、配置或其他未跟踪文件进入自动部署。
WORKTREE_STATUS="$(git status --porcelain --untracked-files=all -- . ':(exclude)deploy.sh')"
if [[ -n "$WORKTREE_STATUS" ]]; then
    fail "工作区存在未提交修改；请先处理后再部署，不会自动覆盖现场文件"
fi

printf '[1/6] 拉取分支 %s 的最新代码\n' "$BRANCH"
git pull --ff-only "$REMOTE" "$BRANCH"

WORKTREE_STATUS="$(git status --porcelain --untracked-files=all -- . ':(exclude)deploy.sh')"
if [[ -n "$WORKTREE_STATUS" ]]; then
    fail "git pull 后工作区不是干净状态，已停止部署"
fi

printf '[2/6] 当前版本：%s\n' "$(git rev-parse --short HEAD)"
printf '[3/6] 校验 Compose 配置\n'
docker compose config --quiet

printf '[4/6] 构建 api、worker、dashboard-refresh、directory-sync、f7-sync 和 bot 镜像\n'
docker compose build api worker dashboard-refresh directory-sync f7-sync bot

if [[ "$MIGRATE" != "1" ]]; then
    printf '[5/6] 执行幂等数据库迁移\n'
    # --no-deps 不会启动或重建 mysql；要求现有 MySQL 容器已经运行。
    docker compose run --rm --no-deps api python cli.py init-db
else
    printf '[5/6] 已跳过数据库迁移（SKIP_DB_MIGRATION=1）\n'
fi

printf '[6/6] 只重建 api、worker、dashboard-refresh、directory-sync、f7-sync 和 bot\n'
docker compose up -d --no-deps --force-recreate api worker dashboard-refresh directory-sync f7-sync bot
docker compose ps

printf '部署完成：%s\n' "$(git rev-parse --short HEAD)"
