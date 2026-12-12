FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend

RUN DJANGO_SECRET_KEY=build-check python -m django check --settings=backend.settings

EXPOSE 8000
CMD python -m django migrate --settings=backend.settings --noinput && gunicorn backend.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 2
