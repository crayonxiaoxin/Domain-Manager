#!/bin/sh
set -e

DATA_DIR=/app/data

mkdir -p "$DATA_DIR"

# 容器以 root 启动，仅用于修正挂载目录权限，随后立刻降权到 appuser。
# 这样即使用户直接挂载宿主机新建的 ./data（Docker 默认创建为 root 所有），
# 也能自动获得写权限，避免 sqlite3.OperationalError: unable to open database file。
if [ "$(id -u)" = "0" ]; then
  chown -R appuser:appuser "$DATA_DIR" 2>/dev/null || true
  chmod -R u+rwX "$DATA_DIR" 2>/dev/null || true
  exec setpriv --reuid=appuser --regid=appuser --init-groups -- "$@"
fi

exec "$@"
