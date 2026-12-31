FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

WORKDIR /app
COPY backend ./backend
COPY docs ./docs

EXPOSE 8787
VOLUME ["/app/data"]

CMD ["python3", "-m", "backend.server"]
