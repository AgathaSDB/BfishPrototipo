"""Servidor de socket TCP local (interfaz I_Ingesta_Inferencias).

Recibe del motor YOLOv8 mensajes JSON delimitados por salto de línea,
los persiste mediante el ORM y responde un acuse por cada mensaje.
Uso: python manage.py ingesta_tcp
"""

import asyncio
import json
import logging

from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management.base import BaseCommand

from calidad import ingesta

logger = logging.getLogger("bfish")

TAMANO_MAXIMO_LINEA = 64 * 1024
INTERVALO_BUFFER_S = 10


def _procesar(linea: bytes) -> dict:
    ingesta.reciclar_conexion()
    try:
        mensaje = json.loads(linea.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"ok": False, "error": "json_invalido"}
    return ingesta.ingerir(mensaje)


def _sincronizar() -> int:
    ingesta.reciclar_conexion()
    try:
        return ingesta.sincronizar_buffer()
    except Exception:  # noqa: BLE001 - el ciclo de sincronización nunca debe morir
        logger.exception("Error sincronizando el buffer local")
        return 0


procesar = sync_to_async(_procesar, thread_sensitive=True)
sincronizar = sync_to_async(_sincronizar, thread_sensitive=True)


async def atender_cliente(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    origen = writer.get_extra_info("peername")
    logger.info("Motor de visión conectado desde %s", origen)
    try:
        while True:
            linea = await reader.readline()
            if not linea:
                break
            if len(linea) > TAMANO_MAXIMO_LINEA:
                respuesta = {"ok": False, "error": "mensaje_demasiado_grande"}
            elif not linea.strip():
                continue
            else:
                respuesta = await procesar(linea)
            writer.write((json.dumps(respuesta, default=str) + "\n").encode("utf-8"))
            await writer.drain()
    except (ConnectionResetError, asyncio.IncompleteReadError):
        pass
    finally:
        logger.info("Motor de visión desconectado (%s)", origen)
        writer.close()


async def ciclo_buffer():
    while True:
        await asyncio.sleep(INTERVALO_BUFFER_S)
        await sincronizar()


async def servir(host: str, puerto: int):
    servidor = await asyncio.start_server(atender_cliente, host, puerto, limit=TAMANO_MAXIMO_LINEA * 2)
    logger.info("Ingesta TCP escuchando en %s:%s", host, puerto)
    async with servidor:
        await asyncio.gather(servidor.serve_forever(), ciclo_buffer())


class Command(BaseCommand):
    help = "Inicia el servidor TCP de ingesta de inferencias del motor YOLOv8."

    def add_arguments(self, parser):
        parser.add_argument("--host", default=settings.BFISH["INGESTA_TCP_HOST"])
        parser.add_argument("--puerto", type=int, default=settings.BFISH["INGESTA_TCP_PUERTO"])

    def handle(self, *args, **opciones):
        try:
            asyncio.run(servir(opciones["host"], opciones["puerto"]))
        except KeyboardInterrupt:
            self.stdout.write("Ingesta TCP detenida.")
