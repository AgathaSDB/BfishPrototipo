"""Dibujo de cajas delimitadoras y HUD sobre el fotograma, e imagen de evidencia."""

from __future__ import annotations

import base64
import time
from datetime import datetime

import cv2
import numpy as np

from .modelos import CLASE_FILETE, MAPA_DEFECTOS, Deteccion, FileteInspeccionado

COLOR_FILETE = (80, 200, 80)
COLOR_DEFECTO = (40, 40, 230)
COLOR_DUDOSO = (0, 200, 255)
COLOR_LINEA = (255, 200, 0)


def anotar(
    frame: np.ndarray,
    detecciones: list[Deteccion],
    linea_x: float | None,
    umbral_confianza: float,
    recientes: dict[int, tuple[FileteInspeccionado, float]],
    hud: dict,
) -> np.ndarray:
    alto = frame.shape[0]
    if linea_x is not None:  # solo se dibuja si se pide explícitamente (--ver-linea)
        x = int(linea_x)
        cv2.line(frame, (x, 0), (x, alto), COLOR_LINEA, 2)

    ahora = time.monotonic()
    for d in detecciones:
        x1, y1, x2, y2 = (int(v) for v in d.bbox)
        if d.clase == CLASE_FILETE:
            color, grosor = COLOR_FILETE, 2
            resultado = recientes.get(d.track_id) if d.track_id is not None else None
            if resultado and resultado[0].resultado == "Defectuoso" and ahora - resultado[1] < 4:
                color, grosor = COLOR_DEFECTO, 4
            etiqueta = f"filete #{d.track_id} {d.confianza:.2f}"
        else:
            confiable = d.confianza >= umbral_confianza
            color = COLOR_DEFECTO if confiable else COLOR_DUDOSO
            grosor = 2
            nombre = MAPA_DEFECTOS.get(d.clase, d.clase)
            # Bajo el umbral del Supervisor la detección se muestra, pero no se cuenta.
            etiqueta = (
                f"{nombre} {d.confianza:.2f}" if confiable else f"posible {nombre.lower()} {d.confianza:.2f}"
            )
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, grosor)
        (tw, th), _ = cv2.getTextSize(etiqueta, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (x1, max(0, y1 - th - 6)), (x1 + tw + 6, y1), color, -1)
        cv2.putText(
            frame, etiqueta, (x1 + 3, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA
        )

    texto = (
        f"{hud.get('detector', '')} | {hud.get('fps', 0):.1f} FPS | "
        f"inferencia {hud.get('inferencia_ms', 0):.0f} ms | "
        f"filetes {hud.get('filetes', 0)} | defectuosos {hud.get('defectuosos', 0)}"
    )
    cv2.rectangle(frame, (0, alto - 30), (frame.shape[1], alto), (0, 0, 0), -1)
    cv2.putText(frame, texto, (10, alto - 9), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 230), 1, cv2.LINE_AA)
    return frame


ANCHO_EVIDENCIA = 960


def _etiqueta(frame: np.ndarray, texto: str, esquina: tuple[int, int]) -> None:
    """Texto blanco sobre fondo rojo, encima de la caja (o dentro si no cabe)."""
    (tw, th), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    x, y = esquina
    y_texto = y - 6 if y - th - 8 >= 0 else y + th + 6
    cv2.rectangle(frame, (x, y_texto - th - 4), (x + tw + 6, y_texto + 4), COLOR_DEFECTO, -1)
    blanco = (255, 255, 255)
    cv2.putText(frame, texto, (x + 3, y_texto), cv2.FONT_HERSHEY_SIMPLEX, 0.5, blanco, 1, cv2.LINE_AA)


def generar_evidencia(
    frame: np.ndarray,
    resultado: FileteInspeccionado,
    detecciones: list[Deteccion],
    umbral_confianza: float,
    calidad: int = 82,
) -> bytes | None:
    """JPEG del filete defectuoso: pieza y defectos marcados, con fecha y clase.

    Se genera sobre el fotograma original (sin el HUD del streaming) para que
    la evidencia sea legible en reportes y auditorías.
    """
    imagen = frame.copy()
    x1, y1, x2, y2 = (int(v) for v in resultado.bbox)
    if x2 > x1 and y2 > y1:
        cv2.rectangle(imagen, (x1, y1), (x2, y2), COLOR_DEFECTO, 4)
        for d in detecciones:
            if d.clase in MAPA_DEFECTOS and d.confianza >= umbral_confianza:
                cx, cy = d.centro
                if x1 <= cx <= x2 and y1 <= cy <= y2:
                    a1, b1, a2, b2 = (int(v) for v in d.bbox)
                    cv2.rectangle(imagen, (a1, b1), (a2, b2), (255, 255, 255), 2)
                    _etiqueta(imagen, f"{MAPA_DEFECTOS[d.clase]} {d.confianza:.2f}", (a1, b1))
    alto, ancho = imagen.shape[:2]
    if ancho > ANCHO_EVIDENCIA:
        escala = ANCHO_EVIDENCIA / ancho
        imagen = cv2.resize(imagen, (ANCHO_EVIDENCIA, int(alto * escala)), interpolation=cv2.INTER_AREA)
        alto, ancho = imagen.shape[:2]
    cv2.rectangle(imagen, (0, 0), (ancho, 34), (20, 20, 120), -1)
    fecha = datetime.fromtimestamp(resultado.timestamp_captura_ms / 1000).strftime("%d-%m-%Y %H:%M:%S")
    encabezado = (
        f"Bfish | {resultado.clase_defecto} {resultado.confianza_yolo * 100:.0f}% | "
        f"pieza #{resultado.id_track or resultado.track_id} | {fecha}"
    )
    cv2.putText(imagen, encabezado, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    ok, jpg = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, calidad])
    return jpg.tobytes() if ok else None


def evidencia_base64(*args, **kwargs) -> str | None:
    datos = generar_evidencia(*args, **kwargs)
    return base64.b64encode(datos).decode("ascii") if datos else None
