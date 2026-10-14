#!/usr/bin/env bash
# 备份驾驶舱使用的 mysql-dev 容器；不操作 RagFlow 的 MySQL。
set -Eeuo pipefail

PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
umask 077

CONTAINER=mysql-dev
EXPECTED_VOLUME=docker_mysql-data
BACKUP_DIR=/home/hy/backups/mysql-dev

fail() {
    printf 'MySQL 备份失败：%s\n' "$1" >&2
    exit 1
}

command -v docker >/dev/null 2>&1 || fail "未找到 docker"
command -v gzip >/dev/null 2>&1 || fail "未找到 gzip"
command -v flock >/dev/null 2>&1 || fail "未找到 flock"
mkdir -p -- "$BACKUP_DIR"
chmod 700 -- "$BACKUP_DIR"

# 防止手动执行与定时任务重叠。
exec 9>"$BACKUP_DIR/.backup.lock"
flock -n 9 || fail "已有备份任务正在运行"

mounted_volume="$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/mysql"}}{{.Name}}{{end}}{{end}}' "$CONTAINER")" \
    || fail "无法检查 $CONTAINER 的数据卷"
[[ "$mounted_volume" == "$EXPECTED_VOLUME" ]] \
    || fail "$CONTAINER 的数据卷是 ${mounted_volume:-空}，预期为 $EXPECTED_VOLUME；已停止，避免备份错库"

docker exec "$CONTAINER" sh -c \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql --user=root --batch --skip-column-names -e "SHOW DATABASES"' \
    | grep -Fx project >/dev/null \
    || fail "$CONTAINER 无法读取 project 数据库；已停止"

timestamp="$(date +%Y%m%d_%H%M%S)"
backup_file="$BACKUP_DIR/mysql-dev_${timestamp}_$$.sql.gz"
partial_file="$(mktemp "$BACKUP_DIR/.mysql-dev_XXXXXXXX.sql.gz")"
trap 'rm -f -- "$partial_file"' EXIT

if ! docker exec "$CONTAINER" sh -c \
    'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump --user=root --all-databases --single-transaction --quick --routines --events --triggers --hex-blob' \
    | gzip -c > "$partial_file"; then
    fail "mysqldump 或压缩失败"
fi
[[ -s "$partial_file" ]] || fail "备份文件为空"
gzip -t "$partial_file" || fail "压缩文件校验失败"
mv -- "$partial_file" "$backup_file"
trap - EXIT

printf '备份完成：%s\n' "$backup_file"
