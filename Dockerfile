FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY gunicorn.conf.py .

EXPOSE 8089

CMD ["gunicorn", "app.main:app", "-c", "gunicorn.conf.py"]
