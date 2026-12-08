"""Detectores: YOLOv8 + ByteTrack (Ultralytics) y un simulador para demostración."""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass

import cv2
import numpy as np

from .modelos import CLASE_FILETE, MAPA_DEFECTOS, Deteccion

logger = logging.getLogger("bfish.vision")


class DetectorYOLO:
    """Inferencia YOLOv8 acelerada por GPU con seguimiento ByteTrack integrado."""

    nombre = "yolov8"

    def __init__(
        self,
        pesos: str,
        dispositivo: str | None = None,
        imgsz: int = 640,
        confianza_minima: float = 0.25,
        tracker: str = "bytetrack.yaml",
    ) -> None:
        from ultralytics import YOLO

        self.modelo = YOLO(pesos)
        self.dispositivo = dispositivo
        self.imgsz = imgsz
        self.confianza_minima = confianza_minima
        self.tracker = tracker
        self.nombres = self.modelo.names  # {indice: "nombre_clase"}
        desconocidas = set(self.nombres.values()) - {CLASE_FILETE, *MAPA_DEFECTOS}
        if desconocidas:
            logger.warning("Clases del modelo no reconocidas por Bfish: %s", desconocidas)
        self.nombre = f"yolov8:{pesos}"

    def detectar(self, frame: np.ndarray) -> list[Deteccion]:
        resultados = self.modelo.track(
            frame,
            persist=True,
            tracker=self.tracker,
            conf=self.confianza_minima,
            imgsz=self.imgsz,
            device=self.dispositivo,
            verbose=False,
        )
        cajas = resultados[0].boxes
        if cajas is None or len(cajas) == 0:
            return []
        ids = cajas.id.int().tolist() if cajas.id is not None else [None] * len(cajas)
        xyxy = cajas.xyxy.tolist()
        clases = cajas.cls.int().tolist()
        confs = cajas.conf.tolist()
        return [
            Deteccion(self.nombres[c], float(p), tuple(b), t)
            for b, c, p, t in zip(xyxy, clases, confs, ids, strict=True)
        ]


@dataclass
class _FileteSimulado:
    track_id: int
    x: float
    y: float
    ancho: float
    alto: float
    defecto: str | None
    conf_defecto: float
    pos_defecto: tuple[float, float]


class DetectorSimulado:
    """Genera filetes y defectos sintéticos que avanzan por la cinta.

    Permite demostrar el sistema completo (tracking, alertas, merma, latencia)
    mientras el modelo YOLOv8 propio no esté entrenado. Los filetes se dibujan
    sobre el fotograma real (p. ej., la cámara del teléfono) para la demo.
    """

    nombre = "simulado"

    def __init__(
        self,
        ancho: int,
        alto: int,
        prob_defecto: float = 0.05,
        velocidad_px_s: float = 320.0,
        intervalo_s: float = 1.6,
        dibujar: bool = True,
        semilla: int | None = None,
    ) -> None:
        self.ancho, self.alto = ancho, alto
        self.prob_defecto = prob_defecto
        self.velocidad = velocidad_px_s
        self.intervalo = intervalo_s
        self.dibujar = dibujar
        self.rng = random.Random(semilla)
        self.filetes: list[_FileteSimulado] = []
        self._siguiente_id = 1
        self._ultimo_t = time.monotonic()
        self._proxima_aparicion = 0.0

    def _nuevo_filete(self) -> _FileteSimulado:
        ancho = self.rng.uniform(0.16, 0.22) * self.ancho
        alto = self.rng.uniform(0.22, 0.30) * self.alto
        defecto, conf = None, 0.0
        sorteo = self.rng.random()
        if sorteo < self.prob_defecto:
            defecto = self.rng.choice(list(MAPA_DEFECTOS))
            conf = self.rng.uniform(0.62, 0.97)
        elif sorteo < self.prob_defecto * 1.6:
            # Defecto dudoso con baja confianza: permite demostrar el umbral.
            defecto = self.rng.choice(list(MAPA_DEFECTOS))
            conf = self.rng.uniform(0.28, 0.48)
        filete = _FileteSimulado(
            track_id=self._siguiente_id,
            x=-ancho,
            y=self.rng.uniform(0.30, 0.55) * self.alto,
            ancho=ancho,
            alto=alto,
            defecto=defecto,
            conf_defecto=conf,
            pos_defecto=(self.rng.uniform(0.25, 0.75), self.rng.uniform(0.25, 0.75)),
        )
        self._siguiente_id += 1
        return filete

    def detectar(self, frame: np.ndarray) -> list[Deteccion]:
        ahora = time.monotonic()
        dt = min(0.2, ahora - self._ultimo_t)
        self._ultimo_t = ahora
        if ahora >= self._proxima_aparicion:
            self.filetes.append(self._nuevo_filete())
            self._proxima_aparicion = ahora + self.intervalo * self.rng.uniform(0.7, 1.3)

        detecciones: list[Deteccion] = []
        for f in self.filetes:
            f.x += self.velocidad * dt
        self.filetes = [f for f in self.filetes if f.x < self.ancho]
        for f in self.filetes:
            bbox = (f.x, f.y, f.x + f.ancho, f.y + f.alto)
            if self.dibujar:
                self._pintar(frame, f)
            detecciones.append(Deteccion(CLASE_FILETE, self.rng.uniform(0.90, 0.99), bbox, f.track_id))
            if f.defecto:
                dx = f.x + f.ancho * f.pos_defecto[0]
                dy = f.y + f.alto * f.pos_defecto[1]
                tam = 0.035 * self.ancho
                detecciones.append(
                    Deteccion(f.defecto, f.conf_defecto, (dx - tam, dy - tam, dx + tam, dy + tam), None)
                )
        return detecciones

    @staticmethod
    def _pintar(frame: np.ndarray, f: _FileteSimulado) -> None:
        centro = (int(f.x + f.ancho / 2), int(f.y + f.alto / 2))
        ejes = (int(f.ancho / 2), int(f.alto / 2))
        cv2.ellipse(frame, centro, ejes, 0, 0, 360, (114, 128, 250), -1)  # salmón (BGR)
        for k in range(1, 5):
            x = int(f.x + f.ancho * k / 5)
            cv2.line(frame, (x, int(f.y + f.alto * 0.15)), (x, int(f.y + f.alto * 0.85)), (170, 190, 255), 2)
        if f.defecto:
            dx = int(f.x + f.ancho * f.pos_defecto[0])
            dy = int(f.y + f.alto * f.pos_defecto[1])
            color = {
                "hematoma": (40, 20, 140),
                "espina": (235, 235, 235),
                "anomalia_corte": (60, 60, 60),
                "descoloracion": (150, 170, 190),
            }[f.defecto]
            cv2.circle(frame, (dx, dy), int(0.02 * frame.shape[1]), color, -1)
