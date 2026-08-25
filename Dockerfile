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
# F7 Excel exporter reads the decrypted business template at runtime.
COPY assets/F7模板_1.xlsx /app/assets/F7模板_1.xlsx

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
