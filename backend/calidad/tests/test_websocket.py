"""Pruebas de la interfaz I_Alertas_TiempoReal (Django Channels)."""

import time
import uuid

import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser

from calidad import services
from calidad.consumers import LineaPrimariaConsumer

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.asyncio]


async def conectar(usuario):
    comunicador = WebsocketCommunicator(LineaPrimariaConsumer.as_asgi(), "/ws/linea/")
    comunicador.scope["user"] = usuario
    conectado, _ = await comunicador.connect()
    return comunicador, conectado


async def test_usuario_anonimo_es_rechazado():
    comunicador, conectado = await conectar(AnonymousUser())
    assert not conectado
    await comunicador.disconnect()


async def test_defecto_llega_en_tiempo_real(operario, turno):
    comunicador, conectado = await conectar(operario)
    assert conectado
    inicial = await comunicador.receive_json_from()
    assert inicial["evento"] == "estado_inicial"
    assert inicial["turno"]["id_turno"] == turno.id_turno

    await database_sync_to_async(services.procesar_inferencia)(
        {
            "id_filete": str(uuid.uuid4()),
            "timestamp_captura": time.time() * 1000,
            "resultado": "Defectuoso",
            "clase_defecto": "Hematoma",
            "confianza_yolo": 0.91,
            "track_id": 4,
        }
    )
    evento = await comunicador.receive_json_from(timeout=3)
    assert evento["evento"] == "defecto"
    assert evento["clase_defecto"] == "Hematoma" and evento["track_id"] == 4
    assert evento["stats"]["defectuosos"] == 1

    await comunicador.send_json_to({"accion": "ping"})
    assert (await comunicador.receive_json_from())["evento"] == "pong"
    await comunicador.disconnect()
