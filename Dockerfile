FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY energy_hub ./energy_hub

RUN useradd --system --no-create-home app && mkdir /data && chown app /data
USER app
ENV DB_PATH=/data/energy_hub.db
VOLUME /data

EXPOSE 1883 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python", "-c", "import os,urllib.request as u; u.urlopen('http://127.0.0.1:'+os.environ.get('WEB_PORT','8080')+'/healthz', timeout=4)"]
CMD ["python", "-m", "energy_hub"]
