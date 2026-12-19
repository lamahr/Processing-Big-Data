#!/bin/bash
# Пример версионирования данных через DVC и ACID-таблиц Delta Lake
# 1. DVC
# dvc init
# dvc add data/raw/2019-Nov.csv
# dvc remote add -d s3storage s3://fraud-lakehouse/dvc
# dvc push

# 2. Delta Lake Time Travel SQL
# CREATE TABLE fraud_transactions USING DELTA LOCATION 's3://fraud-lakehouse/delta/transactions';
# SELECT * FROM fraud_transactions VERSION AS OF 10;
echo "DVC & Delta Lake versioning templates ready."
