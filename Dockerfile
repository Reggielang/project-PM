# Runtime image for both the HTTP API and the independent durable worker.
FROM python:3.12-slim

WORKDIR /app/pm
COPY 04-数据处理代码/pm/requirements.txt ./requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt

# .dockerignore excludes local credentials and Python cache files.
COPY 04-数据处理代码/pm/ ./
# The workbook is a read-only layout master; exported files are generated in
# memory and persisted only through the existing artifact/delivery workflow.
RUN mkdir -p /app/assets
COPY assets/新版F7模板.xlsx /app/assets/新版F7模板.xlsx

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
