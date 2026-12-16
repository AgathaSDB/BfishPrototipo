"""Lista las cámaras que Windows y OpenCV ven, para elegir el índice de la webcam.

Prueba los índices 0 a 5 con DirectShow (lo que usa el motor de visión) y con
Media Foundation,
guarda una foto de cada cámara que responde y escribe un resumen en
vision/logs/camaras/camaras.txt. Uso: LISTAR_CAMARAS.cmd
"""

from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = RAIZ / "vision" / "logs" / "camaras"


def dispositivos_windows() -> str:
    """Nombres de las cámaras según el Administrador de dispositivos."""
    comando = (
        "Get-PnpDevice -PresentOnly | Where-Object { $_.Class -in 'Camera','Image' } | "
        "Select-Object Status, Class, FriendlyName | Format-Table -AutoSize | Out-String -Width 200"
    )
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", comando],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return r.stdout.strip() or r.stderr.strip()
    except Exception as exc:  # noqa: BLE001 - solo diagnóstico
        return f"No se pudo consultar: {exc}"


def probar(indice: int, api: int, etiqueta: str) -> str:
    captura = cv2.VideoCapture(indice, api)
    if not captura.isOpened():
        captura.release()
        return "no abre"
    ok, cuadro = False, None
    inicio = time.monotonic()
    while time.monotonic() - inicio < 4:
        ok, cuadro = captura.read()
        if ok and cuadro is not None and cuadro.mean() > 1:
            break
    ancho = int(captura.get(cv2.CAP_PROP_FRAME_WIDTH))
    alto = int(captura.get(cv2.CAP_PROP_FRAME_HEIGHT))
    captura.release()
    if not ok or cuadro is None:
        return f"abre pero no entrega imagen ({ancho}x{alto})"
    foto = SALIDA / f"camara_{indice}_{etiqueta}.jpg"
    cv2.imwrite(str(foto), cuadro)
    return f"OK {ancho}x{alto}, brillo medio {cuadro.mean():.0f}, foto {foto.name}"


def main() -> int:
    SALIDA.mkdir(parents=True, exist_ok=True)
    lineas = [f"Cámaras detectadas el {datetime.now():%d/%m/%Y %H:%M:%S}", ""]
    lineas += ["Windows:", dispositivos_windows(), ""]
    for etiqueta, api in (("dshow", cv2.CAP_DSHOW), ("msmf", cv2.CAP_MSMF)):
        lineas.append(f"OpenCV ({etiqueta}), índices 0 a 5:")
        for indice in range(6):
            resultado = probar(indice, api, etiqueta)
            lineas.append(f"  índice {indice}: {resultado}")
            print(f"{etiqueta} índice {indice}: {resultado}", flush=True)
        lineas.append("")
    texto = "\n".join(lineas) + "\n"
    (SALIDA / "camaras.txt").write_text(texto, encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
