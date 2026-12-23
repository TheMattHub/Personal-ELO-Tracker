FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY elo_club elo_club

RUN useradd --create-home club && mkdir -p instance && chown club instance
USER club

ENV DATABASE_PATH=/app/instance/elo-club.sqlite3

EXPOSE 5000
VOLUME /app/instance

HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/healthz')"

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "8", "app:app"]
