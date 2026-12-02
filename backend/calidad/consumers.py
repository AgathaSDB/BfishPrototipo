"""Consumidor WebSocket (interfaz I_Alertas_TiempoReal hacia el Dashboard)."""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from . import services


class LineaPrimariaConsumer(AsyncJsonWebsocketConsumer):
    """Empuja alertas y telemetría a las estaciones de operario y supervisor."""

    async def connect(self):
        usuario = self.scope.get("user")
        if usuario is None or not usuario.is_authenticated or not usuario.activo:
            await self.close(code=4401)
            return
        await self.channel_layer.group_add(services.GRUPO_LINEA, self.channel_name)
        await self.accept()
        estado = await database_sync_to_async(self._estado_inicial)()
        await self.send_json(estado)

    async def disconnect(self, code):
        await self.channel_layer.group_discard(services.GRUPO_LINEA, self.channel_name)

    async def receive_json(self, content, **kwargs):
        # El cliente informa el instante de renderizado de una alerta (KPI 2).
        if content.get("accion") == "latencia":
            await database_sync_to_async(services.registrar_latencia)(
                content.get("id_filete", ""),
                content.get("ts_captura_ms", 0),
                content.get("ts_render_ms", 0),
            )
        elif content.get("accion") == "ping":
            await self.send_json({"evento": "pong"})

    async def evento_linea(self, mensaje):
        await self.send_json(mensaje["data"])

    @staticmethod
    def _estado_inicial() -> dict:
        turno = services.obtener_turno_activo()
        return {
            "evento": "estado_inicial",
            **services.resumen_turno(turno),
            "config": services.configuracion_publica(),
            "alertas": services.alertas_recientes(turno, limite=20),
        }
