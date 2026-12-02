"""Dibujo de cajas delimitadoras, línea de decisión y HUD sobre el fotograma."""

from __future__ import annotations

import time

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
    linea_x: float,
    umbral_confianza: float,
    recientes: dict[int, tuple[FileteInspeccionado, float]],
    hud: dict,
) -> np.ndarray:
    alto = frame.shape[0]
    x = int(linea_x)
    cv2.line(frame, (x, 0), (x, alto), COLOR_LINEA, 2)
    cv2.putText(
        frame, "linea de decision", (x + 6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLOR_LINEA, 1, cv2.LINE_AA
    )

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
            etiqueta = f"{MAPA_DEFECTOS.get(d.clase, d.clase)} {d.confianza:.2f}"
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
