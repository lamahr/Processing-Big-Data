FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir kafka-python numpy
COPY generator.py /app/generator.py
CMD ["python", "-u", "/app/generator.py"]
