# Runtime image shared by the HTTP API, queue worker, bot, daily directory
# worker, and independent F7-to-F8 synchronization worker.
FROM python:3.12-slim

WORKDIR /app/pm

# 替换 Debian 官方源为阿里云源并安装系统级依赖 (如字体)
RUN sed -i 's|http://deb.debian.org|https://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# 复制 Python 依赖文件
COPY 04-数据处理代码/pm/requirements.txt ./requirements.txt

# 使用 Python 官方 PyPI 源安装依赖包
RUN python -m pip install --no-cache-dir \
    --index-url https://pypi.org/simple \
    --timeout 60 \
    --retries 3 \
    -r requirements.txt

# 复制应用程序源代码
COPY 04-数据处理代码/pm/ ./

# 设置环境变量和暴露端口
ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai
EXPOSE 8000

# 启动命令
CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
