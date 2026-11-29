# syntax=docker/dockerfile:1.7

FROM python:3.13-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
COPY pyproject.toml .
RUN pip install --upgrade pip && pip install ".[dev]"


FROM python:3.13-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# Runtime libraries for psycopg3 & WeasyPrint PDF generation
RUN apt-get update  \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
    libpq5 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi8 \
    shared-mime-info \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y setuptools \
    && rm -rf /usr/local/lib/python3.12/ensurepip/_bundled/setuptools-*.whl \
#    && python -m pip install --no-cache-dir --upgrade "pip>=26.3" "setuptools>=78.1.1" \
    && groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid 10001 --shell /bin/false --create-home appuser

COPY --from=builder /opt/venv /opt/venv
RUN /opt/venv/bin/pip install --no-cache-dir --upgrade "pip>=26.3" "setuptools>=78.1.1"

WORKDIR /app
RUN chown -R appuser:appgroup /app
USER appuser
COPY --chown=appuser:appgroup . .

RUN DJANGO_SECRET_KEY=build-placeholder python manage.py collectstatic --noinput
EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "30"]
