FROM python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 dab
COPY --chown=dab:dab . .

# Prepare the static files directory for the non-root application user.
RUN mkdir -p /app/staticfiles && chown dab:dab /app/staticfiles

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Apply available operating system security updates.
RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Update pip and install application dependencies.
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 dab

COPY --chown=dab:dab . .

# Prepare static files directory for the non-root user.
RUN mkdir -p /app/staticfiles \
    && chown dab:dab /app/staticfiles

USER dab

RUN python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["sh", "-c", "gunicorn dab.wsgi:application --bind 0.0.0.0:${PORT:-8000}"]
