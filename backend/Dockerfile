FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client gnupg curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Librerías del frontend servidas localmente (la planta no tiene Internet).
RUN mkdir -p static/vendor \
    && curl -fsSL -o static/vendor/bootstrap.min.css https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css \
    && curl -fsSL -o static/vendor/bootstrap.bundle.min.js https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js \
    && curl -fsSL -o static/vendor/chart.umd.js https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.js \
    && mkdir -p static/vendor/fonts \
    && for f in barlow-latin-400-normal barlow-latin-500-normal barlow-latin-600-normal; do \
         curl -fsSL -o static/vendor/fonts/$f.woff2 https://cdn.jsdelivr.net/npm/@fontsource/barlow@5/files/$f.woff2; done \
    && curl -fsSL -o static/vendor/fonts/barlow-condensed-latin-600-normal.woff2 \
         https://cdn.jsdelivr.net/npm/@fontsource/barlow-condensed@5/files/barlow-condensed-latin-600-normal.woff2 \
    && DB_ENGINE=sqlite python manage.py collectstatic --noinput

RUN useradd --create-home bfish && mkdir -p /app/buffer /app/logs /app/media && chown -R bfish /app
USER bfish

EXPOSE 8000
ENTRYPOINT ["sh", "/app/entrypoint.sh"]
CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "bfish.asgi:application"]
