FROM python:3.12-slim

WORKDIR /app
COPY mc_notifier ./mc_notifier
COPY config.example.json ./config.example.json

ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-m", "mc_notifier"]
CMD ["--config", "/app/config.json"]
