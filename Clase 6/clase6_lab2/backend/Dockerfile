FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
COPY bootstrap_iam.py .
COPY tests/ ./tests/
RUN python -c 'import urllib.request; urllib.request.urlretrieve("https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem", "/etc/ssl/certs/rds-global-bundle.pem")'
RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
