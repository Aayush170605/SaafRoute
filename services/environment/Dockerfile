# Build from the repo folder: docker build -f services/environment/Dockerfile .
# One image, three programs: this web API, the worker that makes road costs (python -m services.environment.worker), and
# the hourly look for a new air reading (python -m services.environment.fetch).
FROM python:3.12-slim
WORKDIR /app
COPY services/environment/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/shared services/shared
COPY services/environment services/environment
RUN useradd --uid 10001 app && mkdir -p data/raw && chown -R app data
USER 10001
EXPOSE 8002
CMD ["uvicorn", "services.environment.api:app", "--host", "0.0.0.0", "--port", "8002", "--log-level", "warning", "--no-access-log", \
     "--timeout-keep-alive", "75", "--timeout-graceful-shutdown", "15"]
