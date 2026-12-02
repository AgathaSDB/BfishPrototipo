"""Punto de entrada común para mensajes del motor de visión.

Lo usan tanto el servidor TCP local (I_Ingesta_Inferencias, modo planta)
como el endpoint HTTP (modo local simplificado). Implementa el buffer de
escritura local en disco ante bloqueos temporales de PostgreSQL
(Sección 6.2: RPO ≈ 0 ante fallas transitorias).
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import time
import uuid
from pathlib import Path

from django.conf import settings
from django.db import (
    DatabaseError,
    InterfaceError,
    OperationalError,
    close_old_connections,
    connection,
)

from . import services

logger = logging.getLogger("bfish")

ERRORES_BD = (OperationalError, InterfaceError, DatabaseError)


def reciclar_conexion() -> None:
    """Descarta conexiones caídas u obsoletas (procesos de larga duración).

    No actúa dentro de un bloque atómico para no invalidar la transacción
    en curso (por ejemplo, durante las pruebas automatizadas).
    """
    if not connection.in_atomic_block:
        close_old_connections()


def token_valido(token: str | None) -> bool:
    esperado = settings.BFISH["INGESTA_TOKEN"]
    return bool(token) and hmac.compare_digest(str(token), esperado)


def directorio_buffer() -> Path:
    ruta = Path(settings.BFISH["BUFFER_DIR"])
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def guardar_en_buffer(payload: dict) -> Path:
    """Escribe el payload en un archivo JSON temporal de forma atómica."""
    carpeta = directorio_buffer()
    nombre = f"{time.time_ns()}_{uuid.uuid4().hex[:8]}.json"
    temporal = carpeta / f".{nombre}.tmp"
    temporal.write_text(json.dumps(payload), encoding="utf-8")
    destino = carpeta / nombre
    os.replace(temporal, destino)
    logger.warning("PostgreSQL no disponible: inferencia guardada en buffer %s", destino.name)
    return destino


def pendientes_en_buffer() -> int:
    return len(list(directorio_buffer().glob("*.json")))


def sincronizar_buffer(limite: int = 500) -> int:
    """Reprocesa los payloads del buffer en orden cronológico.

    Se detiene en el primer error de base de datos (sigue caída) y devuelve
    la cantidad de archivos sincronizados.
    """
    sincronizados = 0
    for archivo in sorted(directorio_buffer().glob("*.json"))[:limite]:
        try:
            payload = json.loads(archivo.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.error("Archivo de buffer corrupto, se aparta: %s", archivo.name)
            archivo.rename(archivo.with_suffix(".corrupto"))
            continue
        try:
            services.procesar_inferencia(payload)
        except ERRORES_BD:
            reciclar_conexion()
            break
        except services.ErrorValidacion:
            logger.error("Payload inválido en buffer, se aparta: %s", archivo.name)
            archivo.rename(archivo.with_suffix(".invalido"))
            continue
        archivo.unlink(missing_ok=True)
        sincronizados += 1
    if sincronizados:
        logger.info("Buffer sincronizado: %s registros recuperados", sincronizados)
    return sincronizados


def ingerir(mensaje: dict) -> dict:
    """Procesa un mensaje JSON del motor de visión y devuelve el acuse.

    El acuse incluye siempre la configuración vigente para que el motor
    aplique el umbral de confianza ajustado por el Supervisor.
    """
    if not isinstance(mensaje, dict):
        return {"ok": False, "error": "mensaje_no_es_objeto"}
    if not token_valido(mensaje.get("token")):
        return {"ok": False, "error": "token_invalido"}

    tipo = mensaje.get("tipo", "inferencia")
    datos = {k: v for k, v in mensaje.items() if k != "token"}
    try:
        if tipo == "inferencia":
            resultado = services.procesar_inferencia(datos)
        elif tipo == "estado":
            resultado = services.registrar_estado_motor(datos)
        else:
            return {"ok": False, "error": f"tipo_desconocido:{tipo}"}
        config = services.configuracion_publica()
    except services.ErrorValidacion as exc:
        return {"ok": False, "error": str(exc)}
    except ERRORES_BD:
        reciclar_conexion()
        if tipo == "inferencia":
            guardar_en_buffer(datos)
            return {"ok": True, "buffer": True}
        return {"ok": False, "error": "bd_no_disponible"}
    return {"ok": True, "resultado": resultado, "config": config}
