#!/usr/bin/env bash
# Restauración desde un respaldo cifrado (RTO objetivo ≤ 4 horas).
# Uso: scripts/restaurar_bd.sh /var/backups/bfish/bfish_YYYYMMDD_HHMMSS.sql.gz.gpg
# Si existe bfish_evidencias_YYYYMMDD_HHMMSS.tar.gz.gpg del mismo respaldo,
# también se restauran las imágenes de evidencia.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$RAIZ/.env" ] && set -a && . "$RAIZ/.env" && set +a
ARCHIVO="${1:?Indique el archivo .sql.gz.gpg a restaurar}"
CLAVE="${RESPALDO_CLAVE_ARCHIVO:-/etc/bfish/respaldo.clave}"

if [ -f "$ARCHIVO.sha256" ]; then
  sha256sum -c "$ARCHIVO.sha256"
fi

read -r -p "Esto REEMPLAZA la base de datos actual. Escriba RESTAURAR para continuar: " CONFIRMA
[ "$CONFIRMA" = "RESTAURAR" ] || { echo "Cancelado."; exit 1; }

cd "$RAIZ"
docker compose stop web ingesta
docker compose exec -T db psql -U "${POSTGRES_USER:-bfish}" -d postgres \
  -c "DROP DATABASE IF EXISTS ${POSTGRES_DB:-bfish};" \
  -c "CREATE DATABASE ${POSTGRES_DB:-bfish} OWNER ${POSTGRES_USER:-bfish};"
gpg --batch --decrypt --passphrase-file "$CLAVE" "$ARCHIVO" \
  | gunzip \
  | docker compose exec -T db psql -U "${POSTGRES_USER:-bfish}" -d "${POSTGRES_DB:-bfish}" -q
EVIDENCIAS="$(dirname "$ARCHIVO")/$(basename "$ARCHIVO" | sed 's/^bfish_/bfish_evidencias_/; s/\.sql\.gz\.gpg$/.tar.gz.gpg/')"
docker compose start web ingesta
if [ -f "$EVIDENCIAS" ]; then
  [ -f "$EVIDENCIAS.sha256" ] && sha256sum -c "$EVIDENCIAS.sha256"
  gpg --batch --decrypt --passphrase-file "$CLAVE" "$EVIDENCIAS" \
    | docker compose exec -T web sh -c 'tar -C /app -xzf -'
  echo "Evidencias restauradas."
fi
echo "Restauración completada."
