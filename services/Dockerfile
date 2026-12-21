# The Python services share one image. Build from the repo folder: docker build -f services/Dockerfile .
FROM python:3.12-slim
WORKDIR /app
COPY prototype/requirements.txt prototype/
COPY services/requirements.txt services/
RUN pip install --no-cache-dir -r services/requirements.txt
COPY prototype prototype
COPY proto/python proto/python
COPY services/environment services/environment
COPY services/recommendation services/recommendation
RUN useradd --uid 10001 app && mkdir -p data/raw && chown -R app data
USER 10001
EXPOSE 8000
CMD ["uvicorn", "services.recommendation.app:app", "--host", "0.0.0.0", "--port", "8000"]
