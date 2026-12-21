FROM python:3.13-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Apply available operating system security updates.
RUN apk upgrade --no-cache

COPY requirements.txt .

# Install and validate application dependencies.
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip check \
    && python -m pip uninstall -y pip

# Create a dedicated non-root application user.
RUN addgroup -S -g 10001 dab \
    && adduser -S -D -u 10001 -G dab -h /home/dab dab

COPY --chown=dab:dab . .

# Prepare the static files directory.
RUN mkdir -p /app/staticfiles \
    && chown dab:dab /app/staticfiles

USER dab

RUN python manage.py collectstatic --noinput

EXPOSE 8000

# Apply migrations in production before starting Gunicorn.
CMD ["sh", "-c", "set -e; if [ \"${DAB_ENV:-}\" = \"production\" ]; then python manage.py migrate --noinput; fi; exec gunicorn dab.wsgi:application --bind \"0.0.0.0:${PORT:-8000}\""]
