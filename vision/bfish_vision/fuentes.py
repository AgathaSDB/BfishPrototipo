"""Fuentes de video intercambiables con reconexión automática.

* Basler GigE Vision (pypylon): cámara industrial definitiva de la planta.
* OpenCV: webcam/índice de dispositivo (p. ej., teléfono como cámara de continuidad en Mac),
  URL de red (RTSP/MJPEG/HTTP desde una app de cámara en el teléfono) o archivo.
* Sintética: cinta transportadora generada, para demostraciones sin cámara.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger("bfish.vision")


def ahora_ms() -> float:
    return time.time() * 1000.0


class FuenteVideo(ABC):
    nombre = "fuente"

    @abstractmethod
    def abrir(self) -> bool:
        """Intenta abrir el dispositivo. Devuelve True si quedó operativo."""

    @abstractmethod
    def leer(self) -> tuple[bool, np.ndarray | None, float]:
        """Devuelve (ok, fotograma BGR, marca temporal de captura en ms)."""

    @abstractmethod
    def cerrar(self) -> None: ...


class FuenteOpenCV(FuenteVideo):
    """Webcam, teléfono (cámara de continuidad o app de streaming) o archivo de video."""

    def __init__(
        self, origen: str, ancho: int | None = None, alto: int | None = None, repetir: bool = True
    ) -> None:
        self.origen = origen
        self.ancho = ancho
        self.alto = alto
        self.es_archivo = Path(origen).is_file()
        self.repetir = repetir
        self.captura: cv2.VideoCapture | None = None
        if self.es_archivo:
            self.nombre = f"archivo:{Path(origen).name}"
        elif origen.isdigit():
            self.nombre = f"webcam:{origen}"
        else:
            self.nombre = f"red:{origen}"
        self._periodo_archivo = 0.0
        self._ultimo = 0.0

    def abrir(self) -> bool:
        self.cerrar()
        if self.origen.isdigit():
            # DirectShow abre la webcam mucho más rápido que MSMF en Windows.
            api = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
            self.captura = cv2.VideoCapture(int(self.origen), api)
        elif "://" in self.origen:
            # Tiempos de espera acotados: si el teléfono no responde, no se bloquea el motor.
            parametros = []
            for nombre in ("CAP_PROP_OPEN_TIMEOUT_MSEC", "CAP_PROP_READ_TIMEOUT_MSEC"):
                if hasattr(cv2, nombre):
                    parametros += [getattr(cv2, nombre), 5000]
            if parametros:
                self.captura = cv2.VideoCapture(self.origen, cv2.CAP_FFMPEG, parametros)
            else:
                self.captura = cv2.VideoCapture(self.origen)
        else:
            self.captura = cv2.VideoCapture(self.origen)
        if self.ancho and self.alto:
            self.captura.set(cv2.CAP_PROP_FRAME_WIDTH, self.ancho)
            self.captura.set(cv2.CAP_PROP_FRAME_HEIGHT, self.alto)
        if not self.es_archivo:
            # Minimiza el buffer interno para reducir latencia en vivo.
            self.captura.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        else:
            fps = self.captura.get(cv2.CAP_PROP_FPS) or 30.0
            self._periodo_archivo = 1.0 / fps
        return bool(self.captura.isOpened())

    def leer(self):
        if self.captura is None:
            return False, None, 0.0
        if self.es_archivo:
            # Respeta la cadencia original del video para simular tiempo real.
            espera = self._periodo_archivo - (time.perf_counter() - self._ultimo)
            if espera > 0:
                time.sleep(espera)
            self._ultimo = time.perf_counter()
        ok, frame = self.captura.read()
        if not ok and self.es_archivo and self.repetir:
            self.captura.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.captura.read()
        return ok, frame if ok else None, ahora_ms()

    def cerrar(self) -> None:
        if self.captura is not None:
            self.captura.release()
            self.captura = None


class FuenteBasler(FuenteVideo):
    """Cámara Basler ace 2 GigE Vision mediante pypylon (sin compresión)."""

    nombre = "basler-gige"

    def __init__(self, ip: str | None = None, exposicion_us: float | None = None) -> None:
        self.ip = ip
        self.exposicion_us = exposicion_us
        self.camara = None
        self.convertidor = None

    def abrir(self) -> bool:
        try:
            from pypylon import pylon
        except ImportError:
            logger.error("pypylon no instalado: pip install -r requirements-basler.txt")
            return False
        self.cerrar()
        try:
            fabrica = pylon.TlFactory.GetInstance()
            if self.ip:
                info = pylon.DeviceInfo()
                info.SetIpAddress(self.ip)
                dispositivo = fabrica.CreateDevice(info)
            else:
                dispositivo = fabrica.CreateFirstDevice()
            self.camara = pylon.InstantCamera(dispositivo)
            self.camara.Open()
            if self.exposicion_us:
                self.camara.ExposureTime.SetValue(self.exposicion_us)
            self.camara.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
            self.convertidor = pylon.ImageFormatConverter()
            self.convertidor.OutputPixelFormat = pylon.PixelType_BGR8packed
            self.convertidor.OutputBitAlignment = pylon.OutputBitAlignment_MsbAligned
            self.nombre = f"basler:{self.camara.GetDeviceInfo().GetModelName()}"
            return True
        except Exception:  # noqa: BLE001 - errores del SDK de pylon
            logger.exception("No fue posible abrir la cámara Basler")
            self.cerrar()
            return False

    def leer(self):
        from pypylon import pylon

        if self.camara is None or not self.camara.IsGrabbing():
            return False, None, 0.0
        try:
            resultado = self.camara.RetrieveResult(2000, pylon.TimeoutHandling_Return)
        except Exception:  # noqa: BLE001
            return False, None, 0.0
        if resultado is None or not resultado.GrabSucceeded():
            return False, None, 0.0
        ts = ahora_ms()
        frame = self.convertidor.Convert(resultado).GetArray()
        resultado.Release()
        return True, frame, ts

    def cerrar(self) -> None:
        if self.camara is not None:
            try:
                self.camara.StopGrabbing()
                self.camara.Close()
            except Exception:  # noqa: BLE001
                logger.debug("Error al cerrar la cámara Basler", exc_info=True)
            self.camara = None


class FuenteSintetica(FuenteVideo):
    """Fondo de cinta transportadora en movimiento (sin cámara física)."""

    nombre = "sintetica"

    def __init__(self, ancho: int = 1280, alto: int = 720, fps: float = 30.0) -> None:
        self.ancho, self.alto, self.fps = ancho, alto, fps
        self.desplazamiento = 0
        self._ultimo = 0.0

    def abrir(self) -> bool:
        return True

    def leer(self):
        espera = 1.0 / self.fps - (time.perf_counter() - self._ultimo)
        if espera > 0:
            time.sleep(espera)
        self._ultimo = time.perf_counter()
        frame = np.full((self.alto, self.ancho, 3), (58, 60, 62), dtype=np.uint8)
        y1, y2 = int(self.alto * 0.18), int(self.alto * 0.82)
        cv2.rectangle(frame, (0, y1), (self.ancho, y2), (88, 92, 96), -1)
        self.desplazamiento = (self.desplazamiento + 6) % 80
        for x in range(-80 + self.desplazamiento, self.ancho, 80):
            cv2.line(frame, (x, y1), (x, y2), (76, 80, 84), 2)
        return True, frame, ahora_ms()

    def cerrar(self) -> None:
        pass


def crear_fuente(especificacion: str, **kwargs) -> FuenteVideo:
    """Fábrica de fuentes a partir de un texto de configuración.

    Ejemplos: "0" (webcam/teléfono), "basler", "basler:192.168.10.2",
    "http://192.168.1.20:4747/video", "rtsp://...", "videos/cinta.mp4", "sintetica".
    """
    if especificacion == "sintetica":
        return FuenteSintetica()
    if especificacion.startswith("basler"):
        _, _, ip = especificacion.partition(":")
        return FuenteBasler(ip=ip or None, exposicion_us=kwargs.get("exposicion_us"))
    return FuenteOpenCV(especificacion, kwargs.get("ancho"), kwargs.get("alto"))


class FuenteResiliente:
    """Envuelve una fuente y reintenta la conexión cada N segundos sin bloquear.

    Implementa la resiliencia de la Sección 6.2: ante cortes de señal se
    notifica la desconexión y se reintenta cada 3 segundos.
    """

    def __init__(
        self, fuente: FuenteVideo, intervalo_reintento: float = 3.0, fallos_tolerados: int = 30
    ) -> None:
        self.fuente = fuente
        self.intervalo = intervalo_reintento
        self.fallos_tolerados = fallos_tolerados
        self.conectada = False
        self._fallos = 0
        self._proximo_intento = 0.0

    @property
    def nombre(self) -> str:
        return self.fuente.nombre

    def leer(self) -> tuple[bool, np.ndarray | None, float]:
        if not self.conectada:
            if time.monotonic() < self._proximo_intento:
                time.sleep(0.05)
                return False, None, 0.0
            self.conectada = self.fuente.abrir()
            self._fallos = 0
            if not self.conectada:
                logger.warning(
                    "Cámara no disponible (%s). Reintento en %.0f s", self.fuente.nombre, self.intervalo
                )
                self._proximo_intento = time.monotonic() + self.intervalo
                return False, None, 0.0
            logger.info("Cámara conectada: %s", self.fuente.nombre)

        ok, frame, ts = self.fuente.leer()
        if ok:
            self._fallos = 0
            return ok, frame, ts
        self._fallos += 1
        if self._fallos >= self.fallos_tolerados:
            logger.error("Señal perdida en %s. Reintentando conexión.", self.fuente.nombre)
            self.fuente.cerrar()
            self.conectada = False
            self._proximo_intento = time.monotonic() + self.intervalo
        return False, None, 0.0

    def cerrar(self) -> None:
        self.fuente.cerrar()


class FuenteConmutable:
    """Fuente que se puede cambiar en caliente (p. ej., teléfono <-> webcam).

    El cambio lo solicita otro hilo (el acuse del backend) y se aplica en el
    bucle de captura, para no cerrar la cámara mientras se está leyendo.
    """

    SEGUNDOS_CONECTANDO = 15.0

    def __init__(self, intervalo_reintento: float = 3.0) -> None:
        self.intervalo = intervalo_reintento
        self._candado = threading.Lock()
        self._pendiente: str | None = None
        self._actual: FuenteResiliente | None = None
        self.especificacion: str | None = None
        self.cambios = 0
        self._cambiada_en = 0.0

    def solicitar(self, especificacion: str) -> bool:
        """Pide usar otra cámara. Devuelve True si implica un cambio."""
        with self._candado:
            vigente = self._pendiente or self.especificacion
            if not especificacion or especificacion == vigente:
                return False
            self._pendiente = especificacion
            return True

    def _aplicar_pendiente(self) -> None:
        with self._candado:
            pendiente, self._pendiente = self._pendiente, None
        if pendiente is None:
            return
        if self._actual is not None:
            self._actual.cerrar()
        logger.info("Cambiando a la cámara: %s", pendiente)
        self._actual = FuenteResiliente(crear_fuente(pendiente), self.intervalo)
        self.especificacion = pendiente
        self.cambios += 1
        self._cambiada_en = time.monotonic()

    def leer(self) -> tuple[bool, np.ndarray | None, float]:
        self._aplicar_pendiente()
        if self._actual is None:
            time.sleep(0.1)
            return False, None, 0.0
        return self._actual.leer()

    @property
    def conectada(self) -> bool:
        return self._actual is not None and self._actual.conectada

    @property
    def estado(self) -> str:
        """'conectada', 'conectando' (recién cambiada) o 'desconectada'."""
        if self.conectada:
            return "conectada"
        if self._actual is None or time.monotonic() - self._cambiada_en < self.SEGUNDOS_CONECTANDO:
            return "conectando"
        return "desconectada"

    @property
    def nombre(self) -> str:
        return self._actual.nombre if self._actual is not None else "sin cámara seleccionada"

    def cerrar(self) -> None:
        if self._actual is not None:
            self._actual.cerrar()


def especificacion_desde_config(config: dict, indice_webcam: int | str = 0) -> str | None:
    """Traduce la cámara elegida en el Dashboard a una fuente de OpenCV."""
    if config.get("fuente_camara") == "webcam":
        return str(indice_webcam)
    if config.get("fuente_camara") in ("telefono", "iphone"):
        return config.get("telefono_url") or config.get("iphone_url") or None
    return None
