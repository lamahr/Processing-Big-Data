# Stage 1: Сборка зависимостей в wheel-пакеты
FROM python:3.11-slim AS builder
WORKDIR /wheels
RUN pip wheel --no-cache-dir --wheel-dir=/wheels fastapi uvicorn numpy pandas scikit-learn prometheus-client pyyaml

# Stage 2: Минимальный production-образ без компиляторов и кэша pip
FROM python:3.11-slim
WORKDIR /app
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/* && rm -rf /wheels
COPY app.py /app/app.py
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
