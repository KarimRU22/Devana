FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY devana devana
ENV DEVANA_DB=/data/devana.db
VOLUME /data
EXPOSE 8888
CMD ["uvicorn", "devana.main:app", "--host", "0.0.0.0", "--port", "8888"]
