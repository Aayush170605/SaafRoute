# Build from the repo folder: docker build -f services/environment/Dockerfile .
# One image, two programs: this web API, and the hourly worker (python -m services.environment.worker).
FROM python:3.12-slim
WORKDIR /app
COPY services/environment/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/environment services/environment
RUN useradd --uid 10001 app && mkdir -p data/raw && chown -R app data
USER 10001
EXPOSE 8002
CMD ["uvicorn", "services.environment.api:app", "--host", "0.0.0.0", "--port", "8002"]
