FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LT_HOST=0.0.0.0 PORT=8000
COPY learntrace/ ./learntrace/
COPY web/ ./web/
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "learntrace.hosted"]
