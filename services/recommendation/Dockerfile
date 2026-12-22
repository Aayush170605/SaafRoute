# Build from the repo folder: docker build -f services/recommendation/Dockerfile .
FROM python:3.12-slim
WORKDIR /app
COPY services/recommendation/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY proto/python proto/python
COPY services/shared services/shared
COPY services/recommendation services/recommendation
RUN useradd --uid 10001 app
USER 10001
EXPOSE 8001
# Keep unused connections open longer than the gateway does (30 s), so we never hang up while it sends. On a stop, finish
# the requests we have first.
CMD ["uvicorn", "services.recommendation.app:app", "--host", "0.0.0.0", "--port", "8001", "--log-level", "warning", "--no-access-log", \
     "--timeout-keep-alive", "75", "--timeout-graceful-shutdown", "15"]
