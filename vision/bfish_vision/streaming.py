"""Servidor MJPEG liviano para el streaming en vivo hacia el Dashboard Web."""

from __future__ import annotations

import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

logger = logging.getLogger("bfish.vision")

LIMITE = b"--frame"


class BufferFotograma:
    """Último fotograma anotado, compartido entre el bucle de visión y los clientes."""

    def __init__(self, calidad_jpeg: int = 75, ancho_max: int = 1280) -> None:
        self.calidad = calidad_jpeg
        self.ancho_max = ancho_max
        self._jpeg: bytes | None = None
        self._condicion = threading.Condition()
        self._version = 0

    def publicar(self, frame: np.ndarray) -> None:
        alto, ancho = frame.shape[:2]
        if ancho > self.ancho_max:
            escala = self.ancho_max / ancho
            frame = cv2.resize(frame, (self.ancho_max, int(alto * escala)))
        ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.calidad])
        if not ok:
            return
        with self._condicion:
            self._jpeg = jpeg.tobytes()
            self._version += 1
            self._condicion.notify_all()

    def esperar(self, version_previa: int, timeout: float = 2.0) -> tuple[int, bytes | None]:
        with self._condicion:
            self._condicion.wait_for(lambda: self._version != version_previa, timeout=timeout)
            return self._version, self._jpeg


def crear_servidor(buffer: BufferFotograma, host: str, puerto: int) -> ThreadingHTTPServer:
    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, formato, *args):  # silencia el log por petición
            return

        def do_GET(self):  # noqa: N802 - nombre exigido por BaseHTTPRequestHandler
            ruta = self.path.split("?")[0].rstrip("/")
            if ruta in ("", "/stream", "/stream.mjpg", "/stream/stream.mjpg"):
                self._mjpeg()
            elif ruta.endswith("/salud"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            else:
                self.send_error(404)

        def _mjpeg(self):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-cache, private")
            self.send_header("Pragma", "no-cache")
            self.end_headers()
            version = 0
            try:
                while True:
                    version, jpeg = buffer.esperar(version)
                    if jpeg is None:
                        continue
                    self.wfile.write(
                        LIMITE
                        + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(jpeg)).encode()
                        + b"\r\n\r\n"
                        + jpeg
                        + b"\r\n"
                    )
            except (BrokenPipeError, ConnectionResetError):
                pass

    servidor = ThreadingHTTPServer((host, puerto), Manejador)
    servidor.daemon_threads = True
    return servidor


def iniciar_en_hilo(buffer: BufferFotograma, host: str, puerto: int) -> ThreadingHTTPServer:
    servidor = crear_servidor(buffer, host, puerto)
    threading.Thread(target=servidor.serve_forever, name="mjpeg", daemon=True).start()
    logger.info("Streaming MJPEG disponible en http://%s:%s/stream.mjpg", host, puerto)
    return servidor
