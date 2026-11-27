FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

WORKDIR /app

COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
COPY *.py /app/
COPY static/ /app/static/

# 固定 UID/GID，方便宿主机在不支持容器内 chown 的文件系统上手动授权。
RUN chmod +x /usr/local/bin/docker-entrypoint.sh \
    && groupadd -r -g 10001 appuser \
    && useradd -r -u 10001 -g 10001 -d /app appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app/data

# 以 root 启动，entrypoint 修正挂载目录权限后立即降权到 appuser。
EXPOSE 8765

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["python", "server.py"]
