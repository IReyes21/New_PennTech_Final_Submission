FROM python:3.12-slim
# Java (object-oriented engine) and Racket (functional DSL engine)
RUN apt-get update && apt-get install -y --no-install-recommends default-jdk-headless racket \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY penntech_finance.py .
COPY penntech ./penntech
COPY web ./web
COPY java ./java
COPY racket ./racket
COPY sql ./sql
RUN javac -d java/classes java/*.java
ENV PENNTECH_DB=/data/penntech.db HOST=0.0.0.0 PORT=8000
RUN useradd -m appuser && mkdir /data && chown appuser /data
USER appuser
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
# One worker: the paper-trading ledger is a single SQLite file.
CMD ["gunicorn", "--workers", "1", "--threads", "4", "--bind", "0.0.0.0:8000", "penntech_finance:app"]
