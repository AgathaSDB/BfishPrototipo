#!/bin/sh
# Arranque de los contenedores del backend (web e ingesta).
set -e

echo "Esperando a PostgreSQL en ${POSTGRES_HOST:-db}:${POSTGRES_PORT:-5432}..."
until pg_isready -h "${POSTGRES_HOST:-db}" -p "${POSTGRES_PORT:-5432}" -U "${POSTGRES_USER:-bfish}" >/dev/null 2>&1; do
  sleep 1
done

# Solo el contenedor web aplica migraciones y publica los estáticos.
if [ "${EJECUTAR_MIGRACIONES:-false}" = "true" ]; then
  python manage.py migrate --noinput
  python manage.py collectstatic --noinput >/dev/null
  if [ "${CREAR_USUARIOS_DEMO:-false}" = "true" ]; then
    python manage.py crear_usuarios_demo
  fi
fi

exec "$@"
