FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY api ./api
COPY bot ./bot
COPY db ./db
COPY shared ./shared
COPY worker ./worker
COPY scripts ./scripts
RUN pip install --no-cache-dir .
RUN useradd --uid 10001 --create-home app && mkdir -p /data /app/data && chown -R app:app /app /data
USER app
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
