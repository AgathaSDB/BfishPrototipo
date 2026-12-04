"""Descarga Bootstrap 5.3, Chart.js 4 y la tipografía Barlow a backend/static/vendor/.

La planta opera sin Internet (red aislada 192.168.10.0/24), por lo que las
librerías del frontend se sirven localmente. Ejecutar una vez con conexión:

    python scripts/descargar_estaticos.py
"""

import sys
import urllib.request
from pathlib import Path

DESTINO = Path(__file__).resolve().parent.parent / "backend" / "static" / "vendor"

ARCHIVOS = {
    "bootstrap.min.css": "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css",
    "bootstrap.bundle.min.js": "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js",
    "chart.umd.js": "https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.js",
    # Tipografía Barlow (SIL Open Font License) servida localmente.
    "fonts/barlow-latin-400-normal.woff2": "https://cdn.jsdelivr.net/npm/@fontsource/barlow@5/files/barlow-latin-400-normal.woff2",
    "fonts/barlow-latin-500-normal.woff2": "https://cdn.jsdelivr.net/npm/@fontsource/barlow@5/files/barlow-latin-500-normal.woff2",
    "fonts/barlow-latin-600-normal.woff2": "https://cdn.jsdelivr.net/npm/@fontsource/barlow@5/files/barlow-latin-600-normal.woff2",
    "fonts/barlow-condensed-latin-600-normal.woff2": "https://cdn.jsdelivr.net/npm/@fontsource/barlow-condensed@5/files/barlow-condensed-latin-600-normal.woff2",
}


def main() -> int:
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nombre, url in ARCHIVOS.items():
        ruta = DESTINO / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if ruta.exists() and ruta.stat().st_size > 0:
            print(f"[ok] {nombre} ya existe")
            continue
        print(f"[descargando] {nombre}")
        with urllib.request.urlopen(url, timeout=30) as respuesta:  # noqa: S310 - URL fija
            ruta.write_bytes(respuesta.read())
    print(f"Listo: {DESTINO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
