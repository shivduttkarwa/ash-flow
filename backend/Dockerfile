# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------------------
# Base: shared runtime for every stage.
# ---------------------------------------------------------------------------------------
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
    && apt-get install --no-install-recommends -y \
        build-essential \
        libpq5 \
        curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-dev.txt ./


# ---------------------------------------------------------------------------------------
# Development: dev dependencies, source mounted as a volume by compose.
# ---------------------------------------------------------------------------------------
FROM base AS development

RUN pip install -r requirements-dev.txt

COPY . .

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]


# ---------------------------------------------------------------------------------------
# Production: runtime dependencies only, non-root, static files collected at build time.
# ---------------------------------------------------------------------------------------
FROM base AS production

RUN pip install -r requirements.txt

COPY . .

# A build-time key is enough for collectstatic; the real one comes from the environment.
RUN SECRET_KEY=build-only DJANGO_SETTINGS_MODULE=config.settings.prod \
    ALLOWED_HOSTS=localhost CSRF_TRUSTED_ORIGINS=https://localhost \
    CORS_ALLOWED_ORIGINS=https://localhost \
    python manage.py collectstatic --no-input --clear

RUN useradd --create-home --uid 10001 ashflow \
    && chown -R ashflow:ashflow /app
USER ashflow

ENV DJANGO_SETTINGS_MODULE=config.settings.prod

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/health/ || exit 1

# 2 workers per core is a starting point; tune with real traffic.
CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "4", \
     "--worker-class", "gthread", \
     "--threads", "4", \
     "--timeout", "60", \
     "--graceful-timeout", "30", \
     "--max-requests", "1000", \
     "--max-requests-jitter", "100", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
