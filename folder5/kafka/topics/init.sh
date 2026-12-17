#!/bin/bash
set -e
echo "Waiting for Kafka KRaft broker..."
sleep 6
for topic in transactions fraud-alerts dlq-transactions late-transactions predictions; do
  kafka-topics --bootstrap-server kafka:9092 --create --if-not-exists --topic "$topic" --partitions 3 --replication-factor 1
done
echo "All Kafka topics created successfully."
