"""CP-03: lógica de descarte y alerta acumulativa de merma.

Abre un turno de prueba e inyecta 100 registros por la misma vía que usa el
sistema (`services.procesar_inferencia`, la función que llaman la ingesta TCP
y la ingesta HTTP): 97 conformes y 3 defectuosos al final de la secuencia.
Mide el tiempo de cada llamada (validación, escritura transaccional, cálculo
de la tasa, evaluación de la alerta y despacho al canal WebSocket), registra
en qué registro se emite la alerta de merma y escucha el grupo de Channels al
que se suscribe el Dashboard para comprobar que el evento sale por WSS.

Usar siempre con una base de datos de prueba.
"""

import asyncio
import csv
import json
import statistics
import time
import uuid
from decimal import Decimal
from pathlib import Path

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone

from calidad import services
from calidad.models import Alerta, LoteTurno, NombreRol, ParametroOperacion, Rol, TipoAlerta, Usuario


def percentil(valores: list[float], p: float) -> float:
    orden = sorted(valores)
    return orden[min(len(orden) - 1, round(p / 100 * (len(orden) - 1)))]


class Command(BaseCommand):
    help = "Ejecuta el caso de prueba CP-03 (100 registros, 3 defectuosos al final)."

    def add_arguments(self, parser):
        parser.add_argument("--salida", default="evidencias/CP-03")
        parser.add_argument(
            "--lotes", type=int, default=1, help="Repeticiones con turnos nuevos (informe: 100)"
        )
        parser.add_argument("--registros", type=int, default=100)
        parser.add_argument("--defectuosos", type=int, default=3)
        parser.add_argument(
            "--umbral-merma", default="2.0", help="Umbral de merma del informe (precondición, %%)."
        )
        parser.add_argument("--min-filetes", type=int, default=20)

    def handle(self, *args, **op):
        salida = Path(op["salida"])
        salida.mkdir(parents=True, exist_ok=True)
        n, d, lotes = op["registros"], op["defectuosos"], op["lotes"]
        supervisor, _ = Usuario.objects.get_or_create(
            username="cp03_supervisor",
            defaults={
                "id_rol": Rol.objects.de_nombre(NombreRol.SUPERVISOR),
                "nombre_completo": "Supervisor de prueba CP-03",
            },
        )
        # Precondición del informe: umbral acumulativo de 2,0 %. Si otra prueba (por
        # ejemplo CP-02) dejó otro valor vigente, se fija explícitamente y queda auditado.
        vigente = services.config_vigente()
        objetivo = Decimal(str(op["umbral_merma"])).quantize(Decimal("0.01"))
        if vigente.pk is None or vigente.umbral_merma_pct != objetivo:
            services.nueva_config(supervisor, vigente.umbral_confianza, objetivo)
        parametros = ParametroOperacion.actual()
        if parametros.min_filetes_merma != op["min_filetes"]:
            parametros.min_filetes_merma = op["min_filetes"]
            parametros.save()
        umbral_merma = float(services.config_vigente().umbral_merma_pct)
        capa = get_channel_layer()
        canal = async_to_sync(capa.new_channel)()
        async_to_sync(capa.group_add)(services.GRUPO_LINEA, canal)

        async def _drenar():
            eventos = []
            while True:
                try:
                    mensaje = await asyncio.wait_for(capa.receive(canal), timeout=0.01)
                except TimeoutError:
                    return eventos
                eventos.append(mensaje.get("data", {}))

        drenar = async_to_sync(_drenar)
        sufijo = "" if lotes == 1 else "_lotes"
        tiempos_csv = (salida / f"tiempos_escritura{sufijo}.csv").open("w", newline="", encoding="utf-8")
        escritor = csv.writer(tiempos_csv, delimiter=";")
        escritor.writerow(
            [
                "lote",
                "id_turno",
                "registro",
                "resultado",
                "ms",
                "tasa_merma_pct",
                "alerta_merma_emitida",
                "evento_ws",
            ]
        )
        resumen_lotes, todos_ms = [], []
        for lote in range(1, lotes + 1):
            for activo in LoteTurno.objects.activos():
                services.cerrar_turno(activo, supervisor)
            turno = services.abrir_turno(supervisor, "Turno A", f"CP03-L{lote:03d}")
            drenar()
            registro_alerta, evento_alerta, ms_lote = None, None, []
            base_ms = time.time() * 1000
            for i in range(1, n + 1):
                defectuoso = i > n - d
                payload = {
                    "id_filete": str(uuid.uuid4()),
                    "timestamp_captura": base_ms + i,
                    "resultado": "Defectuoso" if defectuoso else "Conforme",
                    "clase_defecto": "Hematoma" if defectuoso else None,
                    "confianza_yolo": 0.91 if defectuoso else 0.95,
                    "id_track": i,
                }
                antes_alertas = Alerta.objects.filter(id_turno=turno, tipo_alerta=TipoAlerta.MERMA).count()
                t0 = time.perf_counter()
                resultado = services.procesar_inferencia(payload)
                ms = (time.perf_counter() - t0) * 1000
                eventos = drenar()
                merma_ws = [e for e in eventos if e.get("evento") == "merma_critica"]
                emitida = (
                    Alerta.objects.filter(id_turno=turno, tipo_alerta=TipoAlerta.MERMA).count()
                    > antes_alertas
                )
                if emitida and registro_alerta is None:
                    registro_alerta = i
                if merma_ws and evento_alerta is None:
                    evento_alerta = merma_ws[0]
                ms_lote.append(ms)
                escritor.writerow(
                    [
                        lote,
                        turno.id_turno,
                        i,
                        payload["resultado"],
                        f"{ms:.3f}",
                        f"{resultado['stats']['tasa_merma']:.2f}" if "stats" in resultado else "",
                        "si" if emitida else "no",
                        ",".join(sorted({e.get("evento", "") for e in eventos})),
                    ]
                )
            todos_ms.extend(ms_lote)
            resumen_lotes.append(
                {
                    "lote": lote,
                    "id_turno": turno.id_turno,
                    "registro_alerta": registro_alerta,
                    "evento_ws_merma": evento_alerta is not None,
                    "ms_promedio": round(statistics.mean(ms_lote), 3),
                    "ms_max": round(max(ms_lote), 3),
                }
            )
            if lote == 1:
                self._evidencia_alerta(salida / f"alerta_merma{sufijo}.txt", turno, evento_alerta)
            services.cerrar_turno(turno, supervisor)
        tiempos_csv.close()
        async_to_sync(capa.group_discard)(services.GRUPO_LINEA, canal)

        sobre_50 = sum(1 for ms in todos_ms if ms > 50)
        resumen = {
            "fecha": timezone.localtime().isoformat(timespec="seconds"),
            "motor_bd": f"{connection.vendor} {connection.settings_dict['NAME']}",
            "lotes": lotes,
            "registros_por_lote": n,
            "defectuosos_por_lote": d,
            "posicion_defectuosos": f"{n - d + 1} a {n}",
            "umbral_merma_pct": umbral_merma,
            "min_filetes_merma": ParametroOperacion.actual().min_filetes_merma,
            "ms_promedio": round(statistics.mean(todos_ms), 3),
            "ms_p95": round(percentil(todos_ms, 95), 3),
            "ms_max": round(max(todos_ms), 3),
            "registros_sobre_50ms": sobre_50,
            "registros_totales": len(todos_ms),
            "lotes_con_alerta": sum(1 for r in resumen_lotes if r["registro_alerta"]),
            "lotes_con_evento_ws": sum(1 for r in resumen_lotes if r["evento_ws_merma"]),
            "registro_alerta_por_lote": sorted(
                {r["registro_alerta"] for r in resumen_lotes}, key=lambda v: v or 0
            ),
            "detalle_lotes": resumen_lotes if lotes <= 10 else f"ver tiempos_escritura{sufijo}.csv",
        }
        (salida / f"resumen{sufijo}.json").write_text(
            json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        self.stdout.write(
            json.dumps({k: v for k, v in resumen.items() if k != "detalle_lotes"}, ensure_ascii=False)
        )

    def _evidencia_alerta(self, archivo: Path, turno: LoteTurno, evento: dict | None) -> None:
        consulta = (
            "SELECT id_alerta, id_turno, id_filete, tipo_alerta, valor_detectado, umbral_disparado, "
            "estado, timestamp_alerta "
            "FROM alerta WHERE id_turno = %s AND tipo_alerta = %s ORDER BY id_alerta"
        )
        with connection.cursor() as cursor:
            cursor.execute(consulta, [turno.id_turno, "Merma"])
            filas = cursor.fetchall()
        texto = [
            "Consulta SQL:",
            consulta.replace("%s", "?"),
            "Filas:",
            *("  " + " | ".join(str(v) for v in fila) for fila in filas),
            "",
            "Evento recibido en el grupo de Channels del Dashboard (I_Alertas_TiempoReal):",
            json.dumps(evento, indent=2, ensure_ascii=False, default=str) if evento else "  (ninguno)",
        ]
        archivo.write_text("\n".join(texto) + "\n", encoding="utf-8")
