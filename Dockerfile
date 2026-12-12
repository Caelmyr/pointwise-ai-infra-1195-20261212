FROM python:3.11-slim
WORKDIR /app
COPY src /app/src
COPY data /app/data
ENV PYTHONPATH=/app/src
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8080
CMD ["python3", "-m", "dedup_scope", "--db", "/state/rollout.db", "serve", "--host", "0.0.0.0", "--port", "8080"]
