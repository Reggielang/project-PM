# 项目管理驾驶舱：单进程 Web 服务（钉钉登录 + MySQL 授权与底单）
FROM node:22-alpine AS frontend

WORKDIR /app/frontend
RUN npm install --global npm@11.21.2
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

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
COPY --from=frontend /app/frontend/dist/ ./static/ui/

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
