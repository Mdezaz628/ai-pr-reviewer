FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY scripts ./scripts
COPY tests ./tests
COPY pytest.ini README.md ./

EXPOSE 8000

CMD ["uvicorn", "pr_reviewer.api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
