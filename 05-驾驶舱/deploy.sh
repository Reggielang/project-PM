#!/usr/bin/env bash
# 驾驶舱部署脚本：在服务器仓库根目录执行 05-驾驶舱/deploy.sh。
# 只更新代码、构建镜像并重建 board-web 容器，不启动或重建 MySQL。
set -Eeuo pipefail

BOARD_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "$BOARD_DIR/.." && pwd)"
cd "$ROOT_DIR"

REMOTE="${DEPLOY_REMOTE:-origin}"
SKIP_SCHEMA="${SKIP_DB_MIGRATION:-0}"

fail() {
    printf '部署失败：%s\n' "$1" >&2
    exit 1
}

command -v git >/dev/null 2>&1 || fail "未找到 git"
command -v docker >/dev/null 2>&1 || fail "未找到 docker"
docker compose version >/dev/null 2>&1 || fail "当前 Docker 不支持 docker compose"

[[ -f "$ROOT_DIR/.env" ]] || fail "缺少项目根目录 .env；见 05-驾驶舱/.env.example"

TOP_LEVEL="$(git rev-parse --show-toplevel 2>/dev/null)" || fail "当前目录不是 Git 仓库"
[[ "$TOP_LEVEL" == "$ROOT_DIR" ]] || fail "脚本必须从 Git 仓库根目录的 05-驾驶舱/ 下执行"

BRANCH="${DEPLOY_BRANCH:-$(git symbolic-ref --quiet --short HEAD 2>/dev/null || true)}"
[[ -n "$BRANCH" ]] || fail "当前仓库处于 detached HEAD，请设置 DEPLOY_BRANCH 后重试"

# deploy.sh 本身可能是手工复制到服务器的未跟踪文件，忽略它自己；
# 其余任何未提交改动都拒绝自动部署，避免覆盖现场文件。
dirty() { git status --porcelain --untracked-files=all -- . ':(exclude)05-驾驶舱/deploy.sh'; }
[[ -z "$(dirty)" ]] || fail "工作区存在未提交修改；请先处理后再部署"

printf '[1/5] 拉取分支 %s 的最新代码\n' "$BRANCH"
git pull --ff-only "$REMOTE" "$BRANCH"
[[ -z "$(dirty)" ]] || fail "git pull 后工作区不是干净状态，已停止部署"

printf '[2/5] 当前版本：%s\n' "$(git rev-parse --short HEAD)"

cd "$BOARD_DIR"
printf '[3/5] 校验 Compose 配置并构建镜像\n'
docker compose --env-file ../.env config --quiet
docker compose --env-file ../.env build board-web

if [[ "$SKIP_SCHEMA" != "1" ]]; then
    printf '[4/5] 执行幂等建表（CREATE TABLE IF NOT EXISTS + 加列迁移）\n'
    docker compose --env-file ../.env run --rm --no-deps board-web python -c "from db import engine; engine.ensure_schema(); print('schema ok')"
else
    printf '[4/5] 已跳过建表（SKIP_DB_MIGRATION=1）\n'
fi

printf '[5/5] 重建并启动 board-web\n'
docker compose --env-file ../.env up -d --force-recreate board-web

printf '\n部署完成。健康检查：\n'
docker compose --env-file ../.env ps board-web
printf '首次部署还需装载底单：docker compose run --rm board-web python scripts/load_board_data.py --apply\n'
