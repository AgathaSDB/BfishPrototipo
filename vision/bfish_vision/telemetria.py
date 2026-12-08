"""Telemetría del motor de visión en CSV (evidencia de la prueba de estrés, Tabla 16).

Cada segundo se escribe una fila con FPS, tiempo de inferencia por fotograma
(promedio y máximo), uso de CPU y memoria, memoria de GPU, fotogramas
perdidos y estado de la cola de envío al backend.

Uso:  python -m bfish_vision ... --telemetria logs/telemetria.csv
"""

from __future__ import annotations

import csv
import logging
import os
import time
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("bfish.vision")

COLUMNAS = [
    "timestamp",
    "fuente",
    "camara",
    "fps",
    "fotogramas",
    "fallos_lectura",
    "inferencia_ms_prom",
    "inferencia_ms_max",
    "cpu_pct",
    "ram_proceso_mb",
    "gpu_mem_mb",
    "filetes",
    "defectuosos",
    "cola_envio",
    "descartados",
]


def _psutil():
    try:
        import psutil  # incluido como dependencia de Ultralytics

        return psutil
    except ImportError:  # pragma: no cover - entorno mínimo
        return None


def _memoria_gpu_mb() -> float | None:
    try:
        import torch

        if torch.cuda.is_available():
            return round(torch.cuda.memory_allocated() / 1_048_576, 1)
    except Exception:  # noqa: BLE001 - la telemetría nunca debe detener el motor
        return None
    return None


class Telemetria:
    """Acumula métricas por fotograma y las vuelca a CSV a intervalos fijos."""

    def __init__(self, ruta: str | Path, intervalo_s: float = 1.0, reloj=time.monotonic) -> None:
        self.ruta = Path(ruta)
        self.intervalo_s = intervalo_s
        self.reloj = reloj
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        nuevo = not self.ruta.exists() or self.ruta.stat().st_size == 0
        self._archivo = self.ruta.open("a", newline="", encoding="utf-8")
        self._csv = csv.writer(self._archivo, delimiter=";")
        if nuevo:
            self._csv.writerow(COLUMNAS)
            self._archivo.flush()
        self._psutil = _psutil()
        self._proceso = self._psutil.Process(os.getpid()) if self._psutil else None
        if self._psutil:
            self._psutil.cpu_percent(None)  # la primera lectura inicializa el contador
        self._reiniciar()
        self._inicio = self.reloj()
        logger.info("Telemetría del motor en %s", self.ruta)

    def _reiniciar(self) -> None:
        self._fotogramas = 0
        self._fallos = 0
        self._inferencias: list[float] = []

    def registrar(self, ok: bool, inferencia_ms: float | None = None) -> None:
        if ok:
            self._fotogramas += 1
            if inferencia_ms is not None:
                self._inferencias.append(inferencia_ms)
        else:
            self._fallos += 1

    def tal_vez_escribir(self, **estado) -> bool:
        """Escribe una fila si pasó el intervalo. Devuelve True si escribió."""
        ahora = self.reloj()
        transcurrido = ahora - self._inicio
        if transcurrido < self.intervalo_s:
            return False
        inferencias = self._inferencias
        fila = [
            datetime.now().isoformat(timespec="seconds"),
            estado.get("fuente", ""),
            estado.get("camara", ""),
            round(self._fotogramas / transcurrido, 1),
            self._fotogramas,
            self._fallos,
            round(sum(inferencias) / len(inferencias), 1) if inferencias else "",
            round(max(inferencias), 1) if inferencias else "",
            self._psutil.cpu_percent(None) if self._psutil else "",
            round(self._proceso.memory_info().rss / 1_048_576, 1) if self._proceso else "",
            _memoria_gpu_mb() if estado.get("medir_gpu", True) else "",
            estado.get("filetes", ""),
            estado.get("defectuosos", ""),
            estado.get("cola_envio", ""),
            estado.get("descartados", ""),
        ]
        self._csv.writerow(fila)
        self._archivo.flush()
        self._reiniciar()
        self._inicio = ahora
        return True

    def cerrar(self) -> None:
        self._archivo.close()
