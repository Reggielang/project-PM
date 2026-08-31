# Runtime image shared by the HTTP API, queue worker, bot, daily directory
# worker, and independent F7-to-F8 synchronization worker.
FROM python:3.12-slim

WORKDIR /app/pm
COPY 04-数据处理代码/pm/requirements.txt ./requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt

# .dockerignore excludes local credentials and Python cache files.
COPY 04-数据处理代码/pm/ ./
# The F7 workbook layout is embedded in the Python package. Exported files are
# generated in memory and persisted only through the artifact/delivery flow.

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
