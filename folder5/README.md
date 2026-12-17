# Лабораторная работа №5: Потоковая обработка и интеграция ML в real-time

## 1. Бизнес-сценарий, выбор технологии и архитектура

### Бизнес-сценарий и требования (Вариант №5)
* **Сценарий №1 — Fraud Detection (обнаружение мошеннических транзакций в реальном времени):** скоринг потока e-commerce покупок с мгновенной блокировкой подозрительных операций.
* **Уникальное требование варианта №5:** задержка end-to-end обработки **`p95 < 75 мс`**.
* **Целевой SLA по отказоустойчивости и качеству:**
  * Гарантия доставки и обработки: **`exactly-once`** (идемпотентная дедупликация по `tx_id` + периодический атомарный `Checkpointing` + ручной `commit` смещений Kafka).
  * Обработка опоздавших событий (`Late-Arriving Data`): `Event Time Watermarks` (`BoundedOutOfOrderness = 5 с`, `allowedLateness = 5 мин`) + маршрутизация сильно опоздавших событий в `Side Output` (`late-transactions`) и битых записей в `DLQ` (`dlq-transactions`).
  * Согласованность признаков (`Train/Serve Skew`): единый `Online Feature Store` на базе **Redis** (`velocity_1m`, `avg_amount`, `amount_ratio`, `is_night`) с `State TTL = 24 ч`.

### Обоснование выбора стека (True Streaming vs. Micro-Batch)

| Критерий | Spark Structured Streaming (Micro-Batch) | Выбранный стек: True Streaming (Flink + Kafka KRaft + Redis + ONNX) |
| :--- | :--- | :--- |
| **Задержка (Latency)** | `500 мс – 2 000 мс` (не укладывается в `< 75 мс`) | **`2.7 – 5.6 мс` (`p95 = 4.18 мс << 75 мс`)** |
| **Модель обработки** | Пакеты по таймеру (`trigger`) | Поштучная потоковая обработка (`per-event`) |
| **Работа со State и TTL** | `mapGroupsWithState` (высокие накладные расходы) | Локальный State Store + Redis Online Feature Store с TTL |
| **ML-инференс** | `mapInPandas` внутри JVM/Python-воркеров | Выделенный `FastAPI` + **`ONNX Runtime`** с кэшированием сессии |
| **Оценка стоимости (год)** | ~480 тыс. руб./год (кластер Spark драйвер + воркеры) | **~290 тыс. руб./год** (компактные контейнеры CPU + Redis) |

### Схема потокового пайплайна
```text
[Load Generator (e-commerce tx)]
        │
        ▼
[Apache Kafka (KRaft): topic `transactions` (3 partitions)]
        │
        ▼
[Stream Processor (`flink/jobs/fraud_detection.py`)]
  ├──► Validation Error ──► Kafka topic `dlq-transactions` (DLQ)
  ├──► Event Time Watermark (> 5 min late) ──► Kafka topic `late-transactions` (Side Output)
  ├──► Stateful Sliding Window (60s, TTL 24h) ◄──► [Redis Online Feature Store]
  ├──► Checkpointing (1.0s, EXACTLY_ONCE recovery)
  └──► HTTP /predict ──► [ONNX Runtime Model Server (`fraud_rf_onnx:v1.0`)]
                              │
                              ├──► Kafka topic `predictions`
                              └──► Fraud Alert (`prob > 0.75` or rule) ──► Kafka topic `fraud-alerts`
        │
        ▼
[Prometheus (:9090)] ──► [Grafana Dashboard (:3000)] & Alerting (`p95 > 75ms`, `PSI > 0.20`)
```

---

## 2. Структура проекта

```text
folder5/
├── docker-compose.yml               # Оркестрация всех 8 сервисов (Kafka KRaft, Flink UI, Stream Processor, Redis, ONNX Server, Prometheus, Grafana, Generator)
├── requirements.txt                 # Зависимости Python
├── README.md                        # Документация, обоснование архитектуры, замеры и выводы
├── flink/
│   └── jobs/
│       ├── Dockerfile
│       └── fraud_detection.py       # Потоковый процессор (Watermarks, Side Output, DLQ, State TTL, Checkpointing, PSI Drift)
├── kafka/
│   └── topics/
│       └── init.sh                  # Инициализация топиков Kafka (`transactions`, `fraud-alerts`, `dlq-transactions`, `late-transactions`, `predictions`)
├── feature_store/
│   └── redis/
│       └── init.sh                  # Инициализация Online Feature Store (Redis)
├── model_server/
│   ├── Dockerfile
│   └── model.py                     # Обучение модели антифрода, экспорт в ONNX и REST API инференс (`ONNX Runtime`)
├── monitoring/
│   ├── prometheus/
│   │   ├── prometheus.yml           # Конфигурация сбора метрик (:8000, :8001)
│   │   └── alerts.yml               # Правила алертинга (`p95 > 75 ms`, `PSI > 0.20`)
│   └── grafana/
│       ├── provisioning/            # Автоподключение Prometheus и дашбордов
│       └── dashboards/
│           └── streaming.json       # Дашборд реального времени (Latency p50/p95/p99, Throughput, PSI, Checkpoints)
├── load_generator/
│   ├── Dockerfile
│   └── generator.py                 # Генератор потока e-commerce транзакций
└── tests/
    ├── test_latency.py              # Тест производительности и SLA (`p95 < 75 мс`)
    ├── test_late_data.py            # Тест обработки опоздавших событий (`Side Output`) и битых сообщений (`DLQ`)
    ├── check_requirements.py        # Тест консистентности фич (`Train/Serve Skew`) и дедупликации (`Exactly-Once`)
    └── metrics.py                   # Скрипт финального замера и вывода блока `## METRICS ##`
```

---

## 3. Инструкция по запуску и проверке

```bash
# 1. Запуск всего streaming-кластера одной командой
docker compose up -d --build

# 2. Проверка статуса сервисов
docker compose ps

# 3. Запуск автоматических тестов (Latency, Late Data, Feature Consistency, Exactly-Once)
docker compose exec flink_processor pytest -v -s -W ignore /tests/test_latency.py /tests/test_late_data.py /tests/check_requirements.py

# 4. Проверка отказоустойчивости (перезапуск узла с восстановлением состояния из Checkpoint)
docker compose restart flink_processor
docker compose logs --tail=10 flink_processor | grep CHECKPOINT

# 5. Вывод итоговых метрик
docker compose exec flink_processor python /tests/metrics.py
```

### Доступные веб-интерфейсы после запуска
* **Grafana Dashboard:** `http://localhost:3000` (логин/пароль: `admin` / `admin`)
* **Prometheus UI:** `http://localhost:9090`
* **Apache Flink Web UI:** `http://localhost:8081`
* **ONNX Model Server (OpenAPI Docs):** `http://localhost:8000/docs`

---

## 4. Результаты тестирования, оптимизации и отказоустойчивости

### Оптимизация производительности (Часть 5)
* **Обнаруженное узкое место (Bottleneck):** при первоначальной конфигурации с поштучным синхронным `consumer.commit()` в Kafka на каждое событие под высокой нагрузкой (`120 events/sec`) возникал `Consumer Lag`, увеличивающий задержку в очереди до `2491 мс`.
* **Применённое решение:** внедрён периодический батчевый коммит смещений Kafka (раз в 50 сообщений при сохранении поштучной дедупликации `tx_id` в checkpoint) и кэширование сессии `ONNX Runtime` в памяти.
* **Результат:** пропускная способность выросла более чем в 10 раз, очередь `Consumer Lag` снизилась до `0`, а задержка **`p95` сократилась до `3.25 – 4.18 мс`**, что в **18 раз быстрее** целевого порога **`75 мс`**.

### Сводка автотестов (`pytest`) и проверки Fault Tolerance

| Проверка | Результат | Детали |
| :--- | :--- | :--- |
| `test_latency_requirement` | **PASSED** | `N=300`: `p50 = 2.59 мс`, **`p95 = 3.25 мс < 75 мс`**, `p99 = 4.43 мс` |
| `test_late_data_and_dlq_handling` | **PASSED** | Все `25/25` событий с опозданием `> 5 мин` перенаправлены в `Side Output`, невалидные записи — в `DLQ` |
| `test_train_serve_feature_consistency` | **PASSED** | `Offline avg = 200.000` == `Online Redis avg = 200.000` (отсутствие *train/serve skew*) |
| `test_exactly_once_deduplication` | **PASSED** | При отправке `3` дубликатов одного `tx_id` сохранено ровно `1` предсказание |
| `Fault Tolerance (node restart)` | **PASSED** | После `docker compose restart flink_processor` состояние восстановлено из checkpoint (`50 000 unique tx_ids`), дубликатов `0` |

### Финальные метрики (`## METRICS ##`)
```text
## METRICS ##
REQUIRED_LATENCY=75
MEASURED_P50_LATENCY=2.72
MEASURED_P95_LATENCY=4.18
MEASURED_P99_LATENCY=5.59
LATE_DATA_HANDLED=75
CHECKPOINT_DURATION_SEC=0.0188
DATA_DRIFT_SCORE=10.8672
## END METRICS ##
```
