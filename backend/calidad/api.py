"""API REST (interfaz I_Gestion_REST) y endpoint HTTP de ingesta."""

import time

from django.db import connection
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import ingesta, services


class SaludView(APIView):
    """Verificación de servicios para la prueba de humo (HTTP 200 < 200 ms)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        inicio = time.perf_counter()
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            bd = True
        except Exception:  # noqa: BLE001
            bd = False
        datos = {
            "estado": "ok" if bd else "degradado",
            "base_datos": bd,
            "buffer_pendiente": ingesta.pendientes_en_buffer(),
            "tiempo_ms": round((time.perf_counter() - inicio) * 1000, 2),
        }
        return Response(datos, status=status.HTTP_200_OK if bd else status.HTTP_503_SERVICE_UNAVAILABLE)


class IngestaHTTPView(APIView):
    """Alternativa HTTP al socket TCP (modo local). Autenticado por token."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        respuesta = ingesta.ingerir(request.data)
        if respuesta.get("error") == "token_invalido":
            return Response(respuesta, status=status.HTTP_403_FORBIDDEN)
        codigo = status.HTTP_200_OK if respuesta.get("ok") else status.HTTP_400_BAD_REQUEST
        return Response(respuesta, status=codigo)


class EstadoLineaView(APIView):
    """Estado del turno y alertas nuevas (respaldo por polling si cae el WebSocket)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            desde = int(request.query_params.get("desde_alerta", 0))
        except ValueError:
            desde = 0
        turno = services.obtener_turno_activo()
        return Response(
            {
                "evento": "estado_polling",
                **services.resumen_turno(turno),
                "config": services.configuracion_publica(),
                "alertas": services.alertas_recientes(turno, desde_id=desde),
            }
        )


class SesionView(APIView):
    """Usado por Nginx (auth_request) para proteger el streaming de video."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


class LatenciaView(APIView):
    """Registro del instante de renderizado de una alerta (KPI 2)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            latencia = services.registrar_latencia(
                str(request.data.get("id_filete", "")),
                float(request.data["ts_captura_ms"]),
                float(request.data["ts_render_ms"]),
            )
        except (KeyError, TypeError, ValueError):
            return Response({"error": "datos_invalidos"}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"latencia_ms": round(latencia, 1)})


class RetiroView(APIView):
    """El operario confirma el retiro de una pieza defectuosa (prueba UAT, Tabla 16)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            seguimiento = services.registrar_retiro(
                request.user, request.data.get("id_filete"), request.data.get("tiempo_reaccion_ms")
            )
        except services.ErrorNegocio as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except PermissionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        return Response(
            {
                "id_filete": str(seguimiento.filete_id),
                "retirado_en": seguimiento.retirado_en.isoformat(),
                "tiempo_reaccion_ms": seguimiento.tiempo_reaccion_ms,
            }
        )
