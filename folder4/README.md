# Лабораторная работа №4: Интеграция ML-моделей в production

## Описание проекта
End-to-end MLOps-пайплайн для **бизнес-сценария №3 («Прогнозирование спроса»)** на датасете `2019-Nov.csv` (вариант зачётной книжки: **5 — обработка холодных стартеров**) и система раннего предупреждения перегрева сенсора (**Numenta Anomaly Benchmark — NAB**).

## Структура репозитория
* `lab4_ml_production.ipynb` — основной Jupyter Notebook со всеми 8 частями исследования, графиками и метриками.
* `feast/` — декларативное описание сущностей и признаков (`feature_store.yaml`, `features.py`).
* `api/main.py` — production REST API сервис на `FastAPI` (`/health`, `/predict`) с выгрузкой признаков из `Feast Online Store` и модели из `MLflow Model Registry`.
* `training/` — модули пакетного (`batch_training.py`) и потокового онлайн-обучения (`online_training.py` на базе `River`).
* `monitoring/drift_detection.py` — расчёт `Data Drift` (PSI, KS-тест), контроль пропусков и диапазонов.
* `tests/test_pipeline.py` — модульные и интеграционные автотесты (`pytest`).
* `requirements.txt` — список зависимостей.

## Запуск тестов и API
```bash
pytest -v
uvicorn api.main:app --host 0.0.0.0 --port 8000
```
