# Build from the repo folder: docker build -f services/recommendation/Dockerfile .
FROM python:3.12-slim
WORKDIR /app
COPY services/recommendation/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY proto/python proto/python
COPY services/recommendation services/recommendation
RUN useradd --uid 10001 app
USER 10001
EXPOSE 8001
CMD ["uvicorn", "services.recommendation.app:app", "--host", "0.0.0.0", "--port", "8001"]
