# Build from the repo folder: docker build -f services/agents/Dockerfile .
# One image, two programs: this web API (notices and the trip assistant) and the worker that reads the notices
# (python -m services.agents.worker).
FROM python:3.12-slim
WORKDIR /app
COPY services/agents/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/shared services/shared
COPY services/agents services/agents
RUN useradd --uid 10001 app
USER 10001
EXPOSE 8004
CMD ["uvicorn", "services.agents.api:app", "--host", "0.0.0.0", "--port", "8004", "--log-level", "warning", "--no-access-log", \
     "--timeout-keep-alive", "75", "--timeout-graceful-shutdown", "20"]
