#!/usr/bin/env bash
# Respaldo nocturno cifrado de PostgreSQL y de las imágenes de evidencia
# (ISO/IEC 27001 A.8.13 y A.8.24).
# Ventana programada: 02:00–02:30 (ver deploy/systemd/bfish-respaldo.timer).
#
# Uso: scripts/respaldo_bd.sh
# Requiere: docker compose levantado, gpg y un archivo con la clave simétrica.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$RAIZ/.env" ] && set -a && . "$RAIZ/.env" && set +a

CLAVE="${RESPALDO_CLAVE_ARCHIVO:-/etc/bfish/respaldo.clave}"
DESTINO="${RESPALDO_DIRECTORIO:-/var/backups/bfish}"
RETENCION="${RESPALDO_RETENCION_DIAS:-30}"
SELLO="$(date +%Y%m%d_%H%M%S)"
ARCHIVO="$DESTINO/bfish_${SELLO}.sql.gz.gpg"
EVIDENCIAS="$DESTINO/bfish_evidencias_${SELLO}.tar.gz.gpg"

if [ ! -s "$CLAVE" ]; then
  echo "ERROR: no existe el archivo de clave $CLAVE" >&2
  echo "Créelo con: sudo mkdir -p /etc/bfish && openssl rand -base64 48 | sudo tee $CLAVE && sudo chmod 600 $CLAVE" >&2
  exit 1
fi
mkdir -p "$DESTINO"

cd "$RAIZ"
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-bfish}" -d "${POSTGRES_DB:-bfish}" --no-owner \
  | gzip -9 \
  | gpg --batch --yes --symmetric --cipher-algo AES256 --passphrase-file "$CLAVE" -o "$ARCHIVO"

# Evidencias de defectos (fotogramas JPEG): mismo cifrado y retención.
docker compose exec -T web sh -c 'mkdir -p /app/media && tar -C /app -czf - media' \
  | gpg --batch --yes --symmetric --cipher-algo AES256 --passphrase-file "$CLAVE" -o "$EVIDENCIAS"

sha256sum "$ARCHIVO" > "$ARCHIVO.sha256"
sha256sum "$EVIDENCIAS" > "$EVIDENCIAS.sha256"
find "$DESTINO" \( -name 'bfish_*.sql.gz.gpg*' -o -name 'bfish_evidencias_*.tar.gz.gpg*' \) \
  -mtime +"$RETENCION" -delete
logger -t bfish-respaldo "Respaldo cifrado generado: $ARCHIVO ($(du -h "$ARCHIVO" | cut -f1))" || true
echo "Respaldo cifrado generado: $ARCHIVO"
