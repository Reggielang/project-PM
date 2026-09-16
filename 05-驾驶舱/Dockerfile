# 项目管理驾驶舱：单进程 Web 服务（钉钉登录 + 宜搭权限 + MySQL 底单）
FROM python:3.12-slim

WORKDIR /app/board

# 替换 Debian 官方源为阿里云源，构建更稳定
RUN sed -i 's|http://deb.debian.org|https://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./requirements.txt

RUN python -m pip install --no-cache-dir \
    --index-url https://pypi.org/simple \
    --timeout 60 \
    --retries 3 \
    -r requirements.txt

COPY board/ ./

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
