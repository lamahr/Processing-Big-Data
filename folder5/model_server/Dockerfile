FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn pydantic numpy scikit-learn skl2onnx onnxruntime prometheus-client
COPY model.py /app/model.py
EXPOSE 8000
CMD ["uvicorn", "model:app", "--host", "0.0.0.0", "--port", "8000"]
