FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir kafka-python redis numpy requests prometheus-client pytest
COPY fraud_detection.py /app/fraud_detection.py
EXPOSE 8001
CMD ["python", "-u", "/app/fraud_detection.py"]
