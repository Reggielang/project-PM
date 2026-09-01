# Runtime image shared by the HTTP API, queue worker, bot, daily directory
# worker, and independent F7-to-F8 synchronization worker.
FROM python:3.12-slim

WORKDIR /app/pm

# 1. 替换 Debian 源为阿里云源
# 2. 安装字体
# 3. 复制依赖文件并安装 Python 包 (使用清华源)
# 4. 清理 apt 缓存，减小镜像体积
RUN sed -i 's|http://deb.debian.org|https://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖并安装 (将复制和安装分开，利用 Docker 缓存机制)
COPY 04-数据处理代码/pm/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# 复制应用程序源代码 (修改这里不会导致上面的包重新下载)
COPY 04-数据处理代码/pm/ ./

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]