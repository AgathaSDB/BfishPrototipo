#!/usr/bin/env bash
# Restauración desde un respaldo cifrado (RTO objetivo ≤ 4 horas).
# Uso: scripts/restaurar_bd.sh /var/backups/bfish/bfish_YYYYMMDD_HHMMSS.sql.gz.gpg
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
docker compose start web ingesta
echo "Restauración completada."
