FROM python:3.13-slim

WORKDIR /app

COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir \
    boto3 \
    fastapi \
    jinja2 \
    juriscraper \
    python-multipart \
    requests \
    'uvicorn[standard]'

COPY . .

EXPOSE 8080

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
