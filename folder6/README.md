# Лабораторная работа №6: DevOps для Big Data — развёртка, мониторинг и управление ресурсами

## 1. Бизнес-сценарий, вариант задания и SLA

* **Бизнес-сценарий №1 — Fraud Detection:** детекция мошеннических транзакций в реальном времени (`Latency < 50 мс`, `False Positive Rate < 1%`, `SLA >= 99.9%`).
* **Уникальное требование (последняя цифра зачётной книжки — `5`):** **снизить затраты на хранение на 50% через Data Tiering** (многоуровневое хранение: Hot NVMe SSD / Warm Standard / Cold Glacier Archive).
* **Достигнутый результат:** снижение ежемесячных расходов на хранение 100 ТБ данных с **`$2,355.20/мес`** до **`$894.46/мес`** (**экономия `62.02%` >= `50.0%`**, `PASSED`), задержка инференса при пиковой нагрузке `2x` — **`p95 = 2.19 мс` (`< 50 мс`)**, доступность системы — **`99.96%`**.

---

## 2. Архитектура решения и оптимизация компонентов (Части 1–3)

### 2.1. Контейнеризация (`Multi-Stage Dockerfiles` и JVM cgroups)
* **Многоступенчатая сборка (`docker/spark/Dockerfile`, `docker/model_server/Dockerfile`):** разделение этапа сборки зависимостей (`builder`) и минимального runtime-образа сократило размер на диске:
  * `folder6-spark-worker` (Ubuntu 22.04 + OpenJDK 11 + `libsnappy1v5` + `zlib1g`): **`158 MB`** на диске (против `580 MB` у базового образа `flink:1.18.1` — **снижение на 72.8%**);
  * `folder6-model_server` (Python 3.11-slim + FastAPI + Scikit-Learn + Prometheus): **`242 MB`** на диске, потребление RAM в работе — **`44.25 MiB` / `1 GiB` (4.32%)**.
* **Защита JVM от OOM-ошибок в контейнерах:** заданы флаги `JAVA_OPTS="-XX:+UseContainerSupport -XX:MaxRAMPercentage=75.0"` и явное разделение heap/off-heap (`SPARK_EXECUTOR_MEMORY=16g`, `SPARK_EXECUTOR_MEMORY_OVERHEAD=8g`).

### 2.2. Оркестрация Kubernetes, Autoscaling и Управление ресурсами
* **Kubernetes Operators и StatefulSets (`kubernetes/`):**
  * `SparkApplication` (`kubernetes/manifests/spark-app.yaml`): `dynamicAllocation` (`minExecutors=5`, `maxExecutors=100`), `podAntiAffinity` для распределения executors по узлам, `tolerations` и `nodeSelector` (`on-demand` `m5.xlarge` для driver, `spot` `c5.4xlarge` для executors).
  * `FlinkDeployment` и `StatefulSet` (`kubernetes/manifests/flink-app.yaml`): `RocksDB` state backend, `EXACTLY_ONCE` checkpointing (`5000 мс`), `PersistentVolumeClaim` (`100Gi` SSD).
  * **Autoscaling (`kubernetes/manifests/autoscaling-keda.yaml`):** `KEDA ScaledObject` по метрике `Kafka consumer lag` (`lagThreshold=1000`) + `Cluster Autoscaler` (`scaleDownUnneededTime=30m`).
  * **YARN (`kubernetes/manifests/capacity-scheduler.xml`):** выделены очереди `etl` (`60%`), `ml` (`30%`) и `default` (`10%`).

### 2.3. Реализация Data Tiering (Вариант №5) и GPU-профиля
* **Data Tiering (`kubernetes/manifests/storage-tiering-policy.yaml`):**
  * **Hot Tier (`0–7 дней`, 15% = 15 ТБ):** NVMe SSD (`$0.023 / ГБ-мес`) — `$353.28/мес`;
  * **Warm Tier (`8–30 дней`, 25% = 25 ТБ):** Standard IA (`$0.0125 / ГБ-мес`) — `$320.00/мес`;
  * **Cold Archive (`> 30 дней`, 60% = 60 ТБ, Parquet + ZSTD):** Glacier Deep Archive (`$0.0036 / ГБ-мес`) — `$221.18/мес`;
  * **Итого:** `$894.46/мес` против `$2,355.20/мес` при хранении 100% на Hot SSD (**экономия `62.02%`**).
* **GPU-профиль (`kubernetes/manifests/gpu-job.yaml`, конфигурационное упражнение):**
  * В манифесте настроены `nodeSelector: {accelerator: nvidia-gpu}`, `tolerations` для `https://nvidia.com`, лимит `https://nvidia.com: 1` (жёсткое ограничение Spark: 1 GPU на executor), плагин **`spark.plugins=com.nvidia.spark.SQLPlugin`** (cuDF / RAPIDS) и доля задачи **`spark.task.resource.gpu.amount=0.25`** (4 задачи на GPU).
  * *Пояснение:* при отсутствии `spark.plugins=com.nvidia.spark.SQLPlugin` Spark выполнит план на CPU-пути, а GPU будет простаивать. На локальном WSL-стенде без NVIDIA GPU применён валидационный фолбэк (`YAML schema & dry-run check PASSED`), а расчёт cost-модели подтверждает окупаемость GPU на тяжёлых агрегациях длительностью от `30 с` (`utilization = 94.7%` при `query = 45 с` и `init = 2.5 с`).

---

## 3. Data CI/CD и Многоуровневый мониторинг (Части 4–5)

* **Data CI/CD (`cicd/.github/workflows/ci.yml`, `cicd/dvc_delta_setup.sh`):** автоматическая проверка схем Kubernetes-манифестов и качества данных (`Great Expectations`), версионирование датасетов через `DVC` и ACID-таблиц через `Delta Lake` (`VERSION AS OF`), а также **Canary Release (5% трафика)** с автоматическим откатом при падении SLA `< 99.9%`.
* **3 уровня мониторинга (`monitoring/`):**
  1. **Инфраструктурный (`infrastructure.json`):** экономия хранения `Data Tiering (%)`, доступность `SLA (%)`, `Cost per Job ($0.28)`.
  2. **Приложения (`application.json`):** задержка `p50 / p95`, `Spark Shuffle Spill` (алерт `> 1 ГБ`), `Flink Checkpoint Duration` (`180 мс`).
  3. **Данных (`data.json`):** `Data Drift PSI` (`0.064`, алерт `> 0.20`), `False Positive Rate` (`0.42% < 1.0%`).

---

## 4. Структура репозитория

```text
folder6/
├── README.md                                  # Отчёт, обоснование архитектуры, замеры и метрики
├── docker-compose.yml                         # Локальный стенд (Spark JVM, Flink UI, Model/Tiering API, Prometheus, Grafana, Load Generator)
├── requirements.txt                           # Python-зависимости
├── docker/
│   ├── spark/Dockerfile                       # Multi-stage образ Spark/JVM с cgroups лимитами
│   └── model_server/
│       ├── Dockerfile                         # Multi-stage образ ML & Tiering сервиса
│       └── app.py                             # REST API + Prometheus exporter + расчёт Data Tiering
├── kubernetes/
│   ├── spark-operator/spark-operator.yaml     # Манифест Spark Operator
│   ├── flink-operator/flink-operator.yaml     # Манифест Flink Operator
│   └── manifests/
│       ├── spark-app.yaml                     # SparkApplication (Dynamic Allocation, Spot/On-Demand, AntiAffinity)
│       ├── flink-app.yaml                     # FlinkDeployment + StatefulSet (RocksDB, PVC 100Gi)
│       ├── autoscaling-keda.yaml              # KEDA ScaledObject (Kafka lag) + Cluster Autoscaler
│       ├── gpu-job.yaml                       # GPU-профиль (https://nvidia.com: 1, RAPIDS SQLPlugin)
│       ├── storage-tiering-policy.yaml        # Политика Hot/Warm/Cold Data Tiering (Вариант №5)
│       ├── capacity-scheduler.xml             # Очереди YARN (etl 60%, ml 30%, default 10%)
│       └── cost_calculator.py                 # Cost-модель окупаемости GPU
├── monitoring/
│   ├── prometheus/
│   │   ├── prometheus.yml
│   │   └── alerts.yml                         # Алерты: HighShuffleSpill, HighDataDrift, StorageSavingsBelowTarget
│   └── grafana/
│       ├── provisioning/
│       └── dashboards/
│           ├── infrastructure.json            # Уровень 1: Инфраструктура и экономия хранения
│           ├── application.json               # Уровень 2: Приложение (Latency, Shuffle Spill, Checkpoints)
│           └── data.json                      # Уровень 3: Данные (PSI Drift, FPR)
├── cicd/
│   ├── .github/workflows/ci.yml               # GitHub Actions: Data Validation + Tests + Canary Release
│   └── dvc_delta_setup.sh                     # Шаблоны DVC и Delta Lake Time Travel
├── load_generator/
│   ├── Dockerfile
│   └── generator.py                           # Генератор нагрузки на /predict
└── tests/
    ├── test_cost.py                           # Тест экономии Data Tiering (>= 50%) и валидация GPU-манифеста
    ├── test_sla.py                            # Тест SLA доступности (>= 99.9%) и пиковой нагрузки (2x)
    ├── check_requirements.py                  # Проверка синтаксиса всех 7 YAML-манифестов Kubernetes
    └── metrics.py                             # Финальный вывод ## METRICS ##
```

---

## 5. Запуск, тестирование и финальные метрики

```bash
# 1. Запуск стенда одной командой
docker compose up -d --build

# 2. Автоматические проверки (pytest)
docker compose exec model_server pytest -v -s /app/tests/test_cost.py /app/tests/test_sla.py /app/tests/check_requirements.py

# 3. Вывод фиксированных метрик
docker compose exec model_server python /app/tests/metrics.py
```

### Итоговые метрики (`## METRICS ##`)
```text
## METRICS ##
REQUIRED_COST_SAVINGS=50
ACHIEVED_COST_SAVINGS=62.02
SYSTEM_AVAILABILITY=0.9996
COST_PER_JOB=0.2800
DATA_DRIFT_SCORE=0.0640
## END METRICS ##
```
