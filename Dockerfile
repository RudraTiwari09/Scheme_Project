FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY src ./src
COPY i18n ./i18n
COPY data ./data
COPY scheme_db/config.json ./scheme_db/config.json
COPY scheme_db/variables.json ./scheme_db/variables.json
COPY scheme_db/data/schemes.db ./scheme_db/data/schemes.db

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
