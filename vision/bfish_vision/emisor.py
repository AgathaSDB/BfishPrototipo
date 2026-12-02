"""Envío de resultados al backend Django sin bloquear la captura.

* EmisorTCP: socket TCP local con JSON por línea (interfaz I_Ingesta_Inferencias).
* EmisorHTTP: POST a /api/ingesta/ (modo local simplificado).

Ambos usan un hilo y una cola en memoria; si el backend no responde, los
mensajes se conservan y se reintentan (no se pierden filetes inspeccionados).
"""

from __future__ import annotations

import json
import logging
import queue
import socket
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable

logger = logging.getLogger("bfish.vision")

CallbackAcuse = Callable[[dict], None]


class EmisorBase:
    def __init__(
        self, token: str, al_recibir_acuse: CallbackAcuse | None = None, capacidad: int = 10_000
    ) -> None:
        self.token = token
        self.al_recibir_acuse = al_recibir_acuse
        self.cola: queue.Queue[dict] = queue.Queue(maxsize=capacidad)
        self._activo = threading.Event()
        self._hilo: threading.Thread | None = None
        self.enviados = 0
        self.descartados = 0

    def iniciar(self) -> None:
        self._activo.set()
        self._hilo = threading.Thread(target=self._bucle, name=type(self).__name__, daemon=True)
        self._hilo.start()

    def detener(self) -> None:
        self._activo.clear()

    def enviar(self, mensaje: dict) -> None:
        mensaje = {**mensaje, "token": self.token}
        try:
            self.cola.put_nowait(mensaje)
        except queue.Full:
            self.descartados += 1
            logger.error("Cola de envío llena: mensaje descartado")

    def _procesar_acuse(self, acuse: dict) -> None:
        if not acuse.get("ok"):
            logger.warning("Backend rechazó el mensaje: %s", acuse.get("error"))
        if self.al_recibir_acuse is not None:
            self.al_recibir_acuse(acuse)

    def _bucle(self) -> None:  # pragma: no cover - implementado por subclases
        raise NotImplementedError


class EmisorTCP(EmisorBase):
    def __init__(self, host: str, puerto: int, token: str, **kwargs) -> None:
        super().__init__(token, **kwargs)
        self.host, self.puerto = host, puerto
        self._sock: socket.socket | None = None
        self._lector = None

    def _conectar(self) -> bool:
        try:
            self._sock = socket.create_connection((self.host, self.puerto), timeout=3)
            self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self._sock.settimeout(5)
            self._lector = self._sock.makefile("rb")
            logger.info("Conectado al backend TCP %s:%s", self.host, self.puerto)
            return True
        except OSError as exc:
            logger.warning("Backend TCP no disponible (%s). Reintento en 3 s", exc)
            self._sock = None
            return False

    def _cerrar(self) -> None:
        try:
            if self._sock:
                self._sock.close()
        finally:
            self._sock = None

    def _bucle(self) -> None:
        pendiente: dict | None = None
        while self._activo.is_set():
            if self._sock is None and not self._conectar():
                time.sleep(3)
                continue
            if pendiente is None:
                try:
                    pendiente = self.cola.get(timeout=0.5)
                except queue.Empty:
                    continue
            try:
                self._sock.sendall((json.dumps(pendiente) + "\n").encode("utf-8"))
                linea = self._lector.readline()
                if not linea:
                    raise ConnectionError("conexión cerrada por el backend")
                self._procesar_acuse(json.loads(linea))
                self.enviados += 1
                pendiente = None
            except (OSError, ConnectionError, json.JSONDecodeError) as exc:
                logger.warning("Fallo de envío TCP (%s); se reintentará", exc)
                self._cerrar()


class EmisorHTTP(EmisorBase):
    def __init__(self, url: str, token: str, **kwargs) -> None:
        super().__init__(token, **kwargs)
        self.url = url

    def _bucle(self) -> None:
        pendiente: dict | None = None
        while self._activo.is_set():
            if pendiente is None:
                try:
                    pendiente = self.cola.get(timeout=0.5)
                except queue.Empty:
                    continue
            solicitud = urllib.request.Request(  # noqa: S310 - URL configurada por el operador
                self.url,
                data=json.dumps(pendiente).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(solicitud, timeout=5) as respuesta:  # noqa: S310
                    self._procesar_acuse(json.loads(respuesta.read()))
                self.enviados += 1
                pendiente = None
            except urllib.error.HTTPError as exc:
                # Errores 4xx no se reintentan (payload o token inválido).
                cuerpo = exc.read().decode("utf-8", "replace")
                logger.error("HTTP %s del backend: %s", exc.code, cuerpo[:200])
                if 400 <= exc.code < 500:
                    pendiente = None
                else:
                    time.sleep(3)
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Backend HTTP no disponible (%s). Reintento en 3 s", exc)
                time.sleep(3)
