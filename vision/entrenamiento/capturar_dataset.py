"""Captura de imágenes para el dataset (p. ej., con la cámara del teléfono).

Guarda un fotograma cada N segundos en una carpeta por sesión de grabación,
lo que permite luego dividir train/valid/test por sesión y evitar data leakage.

Ejemplo:
    python entrenamiento/capturar_dataset.py --fuente 0 --intervalo 1.5 --lote L001
Teclas: [espacio] captura manual · [q] salir.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bfish_vision.fuentes import FuenteResiliente, crear_fuente  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description="Captura de imágenes para Roboflow")
    p.add_argument("--fuente", default="0")
    p.add_argument("--intervalo", type=float, default=2.0, help="Segundos entre capturas (0 = solo manual)")
    p.add_argument("--lote", default="sin_lote", help="Identificador de lote/sesión")
    p.add_argument("--destino", default="../datasets/capturas")
    args = p.parse_args()

    sesion = f"{args.lote}_{datetime.now():%Y%m%d_%H%M%S}"
    carpeta = Path(args.destino) / sesion
    carpeta.mkdir(parents=True, exist_ok=True)
    fuente = FuenteResiliente(crear_fuente(args.fuente))
    ultimo, n = 0.0, 0
    print(f"Guardando en {carpeta}. [espacio] captura manual, [q] salir.")
    try:
        while True:
            ok, frame, _ = fuente.leer()
            if not ok:
                continue
            tecla = -1
            cv2.imshow("Captura dataset Bfish", frame)
            tecla = cv2.waitKey(1) & 0xFF
            automatica = args.intervalo > 0 and time.monotonic() - ultimo >= args.intervalo
            if tecla == ord(" ") or automatica:
                n += 1
                cv2.imwrite(str(carpeta / f"{sesion}_{n:05d}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
                ultimo = time.monotonic()
            if tecla == ord("q"):
                break
    finally:
        fuente.cerrar()
        cv2.destroyAllWindows()
    print(f"{n} imágenes capturadas en {carpeta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
