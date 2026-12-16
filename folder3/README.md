# Лабораторная работа 3: Построение промышленных ETL и ELT пайплайнов

Проектирование, реализация и тестирование отказоустойчивого промышленного **ELT-пайплайна** для бизнес-сценария **«Прогнозирование спроса (Demand Forecasting)»** на базе стека **Prefect + DuckDB + DBT + Great Expectations + Pytest**.

## Бизнес-сценарий и требования
- **Выбранный сценарий:** **Сценарий №4 — Прогнозирование спроса (Demand Forecasting)**.
- **Бизнес-цель:** Ежедневный расчёт прогноза спроса на следующие **7 дней** по товарным категориям с интеграцией внешних факторов (погодные условия и календарь праздников) для сокращения избытка товарных запасов на 25%.
- **Ключевые требования (SLA и надёжность):**
  1. Готовность витрины прогноза ежедневно **до 06:00–08:00 утра**.
  2. Идемпотентность загрузки (`MD5 idempotency_key` + атомарный `MERGE / UPSERT` + версионирование снимков `Time Travel`).
  3. Многоуровневая обработка ошибок: `retries` с экспоненциальной задержкой в Prefect, карантин битых данных (`Dead-Letter Queue / DLQ`), защита от `Schema Drift` и автоматический **Fallback** на резервный прогноз (`T-1`).
- **Источник данных:** [eCommerce behavior data from multi category store (Kaggle)](https://kaggle.com) (`2019-Nov.csv`).

## Структура репозитория (`folder3/`)
```text
├── lab3_etl_elt_pipeline.ipynb          # Основной Jupyter Notebook с кодом, экспериментами, графиками и выводами (Части 1–6)
├── src_pipeline.py                      # Модуль с функциями валидации, DLQ и генерации idempotency_key
├── prefect/
│   └── flows/
│       └── demand_forecast_flow.py      # Сквозной пайплайн оркестрации Prefect с retries и Fallback
├── dbt/
│   ├── dbt_project.yml                  # Конфигурация проекта DBT
│   ├── profiles.yml                     # Профиль подключения DBT к DuckDB
│   ├── macros/
│   │   └── extract_root_category.sql    # Jinja-макрос выделения корневой категории
│   ├── models/
│   │   ├── staging/stg_events.sql       # Staging-модель очистки событий
│   │   └── marts/                       # Витрины fct_daily_demand, mart_demand_forecast_7d и schema.yml с тестами
│   └── tests/
│       └── assert_positive_forecast.sql # Кастомный SQL-тест проверки неотрицательности прогноза
├── great_expectations/
│   └── expectations/
│       └── clickstream_suite.json       # Набор правил контроля качества данных (Expectation Suite)
├── tests/
│   └── test_pipeline.py                 # Модульные и интеграционные автотесты на pytest
├── .github/
│   └── workflows/
│       └── ci.yml                       # Конфигурация CI/CD для автоматического прогона pytest и dbt compile
├── requirements.txt                     # Зависимости Python
└── README.md                            # Описание проекта и инструкция по запуску
```

## Инструкция по запуску
1. Клонируйте репозиторий и перейдите в директорию `folder3/`:
   ```bash
   git clone <URL-вашего-репозитория>
   cd Processing-Big-Data/folder3
   ```
2. Установите необходимые зависимости:
   ```bash
   pip install -r requirements.txt
   ```
3. Поместите файл `2019-Nov.csv` в текущую директорию и запустите Jupyter Notebook (**Kernel → Restart & Run All**):
   ```bash
   jupyter notebook lab3_etl_elt_pipeline.ipynb
   ```
4. Запуск автотестов и DBT из командной строки:
   ```bash
   pytest -v tests/test_pipeline.py
   dbt run --project-dir dbt --profiles-dir dbt
   dbt test --project-dir dbt --profiles-dir dbt
   ```

## Основные результаты
- **Выбор ELT vs ETL:** Применение ELT-подхода (`S3/Parquet + DuckDB + DBT`) снижает годовой TCO на **47.6%** (с ~629.6 до ~329.8 тыс. руб./год).
- **Идемпотентность:** Двойной прогон батча (`99 973` строк) и дозагрузка с перекрытием (`149 939` уникальных записей) подтвердили **0 дубликатов** и корректную работу версионных снимков (`Time Travel`).
- **Качество данных и DLQ:** Фильтр качества изолировал в карантин `Dead-Letter Queue` все **636** битых записей (**1.27%**), очищенный поток прошёл 100% проверок **Great Expectations**, а защита от **Schema Drift** заблокировала батч при удалении колонки `price`.
- **DBT и Prefect:** Собраны 3 модели и пройдены все 9 тестов качества DBT (`PASS=9`); сквозной пайплайн на **Prefect** отработал за **18.26 с** (с учётом ретрая при сбое API), а при критическом сбое схемы автоматически активировал **Fallback** на прогноз `T-1` за **0.32 с** (SLA < 08:00 выполнен).
