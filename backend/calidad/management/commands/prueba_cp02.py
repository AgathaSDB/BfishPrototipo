"""CP-02: control de acceso por roles sobre el ajuste de umbrales.

Ejecuta el escenario contra la base de datos configurada (usar una base de
prueba, nunca la de la demo) y escribe la evidencia en --salida:

1. Un Operario intenta modificar la sensibilidad y el umbral de descarte:
   se espera HTTP 403 y que los umbrales no cambien.
2. Un Supervisor hace la misma modificación: se espera que se acepte, que
   quede persistida y que quede registro con id_usuario y marca de tiempo.

En el prototipo no existe la tabla Auditoria_Cambio del informe: el registro
queda como fila de `alerta` (tipo "Ajuste de Umbral", con id_usuario y
timestamp_alerta) y como línea AJUSTE_UMBRAL en logs/auditoria.log con los
valores anterior y nuevo. El comando consulta ambos.
"""

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.test import Client
from django.test.utils import override_settings
from django.urls import reverse
from django.utils import timezone

from calidad import services
from calidad.models import ConfiguracionSistema, LoteTurno, Rol, UsuarioRoles

CLAVE = "PruebaCP02#2026"


def usuario_prueba(username: str, rol: str) -> UsuarioRoles:
    usuario, _ = UsuarioRoles.objects.get_or_create(username=username, defaults={"rol": rol})
    usuario.rol = rol
    usuario.activo = True
    usuario.set_password(CLAVE)
    usuario.save()
    return usuario


class Command(BaseCommand):
    help = "Ejecuta el caso de prueba CP-02 (RBAC de umbrales) y guarda la evidencia."

    def add_arguments(self, parser):
        parser.add_argument("--salida", default="evidencias/CP-02")

    def handle(self, *args, **op):
        salida = Path(op["salida"])
        salida.mkdir(parents=True, exist_ok=True)
        lineas: list[str] = []

        def anotar(texto: str = "") -> None:
            lineas.append(texto)
            self.stdout.write(texto)

        operario = usuario_prueba("cp02_operario", Rol.OPERARIO)
        supervisor = usuario_prueba("cp02_supervisor", Rol.SUPERVISOR)
        # Turno de prueba abierto: el registro en `alerta` necesita un turno activo.
        turno = LoteTurno.objects.activos().first() or services.abrir_turno(supervisor, "Turno A")
        anotar(f"CP-02 ejecutado el {timezone.localtime():%d-%m-%Y %H:%M:%S}")
        anotar(f"Motor de base de datos: {connection.vendor} {connection.settings_dict['NAME']}")
        anotar(f"Turno de prueba: #{turno.id_turno}")

        config = ConfiguracionSistema.actual()
        inicial = (config.umbral_confianza, config.umbral_merma, config.min_filetes_merma)
        nuevo = {
            "umbral_confianza": round(0.61 if inicial[0] != 0.61 else 0.62, 2),
            "umbral_merma": 2.5 if inicial[1] != 2.5 else 2.4,
            "min_filetes_merma": inicial[2],
        }
        anotar(f"Umbrales iniciales: confianza={inicial[0]} merma={inicial[1]} %")
        anotar(f"Modificación solicitada: {json.dumps(nuevo)}")
        anotar()

        resultado = {}
        with override_settings(ALLOWED_HOSTS=[*settings.ALLOWED_HOSTS, "testserver"]):
            # 1) Operario
            cliente = Client()
            assert cliente.login(username=operario.username, password=CLAVE)
            r = cliente.post(reverse("umbrales"), nuevo)
            config.refresh_from_db()
            sin_cambio = (config.umbral_confianza, config.umbral_merma) == inicial[:2]
            anotar(
                f"[Operario {operario.username}, id_usuario={operario.id_usuario}] "
                f"POST /umbrales/ -> HTTP {r.status_code}"
            )
            anotar(
                f"  Umbrales después del intento: confianza={config.umbral_confianza} "
                f"merma={config.umbral_merma} %"
            )
            anotar(f"  ¿Sin cambios? {'Sí' if sin_cambio else 'No'}")
            resultado["operario"] = {"http": r.status_code, "sin_cambio": sin_cambio}

            # 2) Supervisor
            cliente = Client()
            assert cliente.login(username=supervisor.username, password=CLAVE)
            antes = timezone.now()
            r = cliente.post(reverse("umbrales"), nuevo)
            config.refresh_from_db()
            aplicado = (config.umbral_confianza, config.umbral_merma) == (
                nuevo["umbral_confianza"],
                nuevo["umbral_merma"],
            )
            anotar()
            anotar(
                f"[Supervisor {supervisor.username}, id_usuario={supervisor.id_usuario}] POST /umbrales/ -> "
                f"HTTP {r.status_code} (redirección a {r.get('Location', '-')})"
            )
            anotar(f"  Umbrales después: confianza={config.umbral_confianza} merma={config.umbral_merma} %")
            anotar(
                f"  ¿Persistido? {'Sí' if aplicado else 'No'}; actualizado_por={config.actualizado_por_id}"
            )
            resultado["supervisor"] = {"http": r.status_code, "persistido": aplicado}

        # 3) Registro de auditoría en la base de datos (consulta SQL)
        consulta = (
            "SELECT a.id_alerta, a.tipo_alerta, a.id_usuario, u.username, a.umbral_disparado, "
            "a.timestamp_alerta "
            "FROM alerta a JOIN usuario_roles u ON u.id_usuario = a.id_usuario "
            "WHERE a.tipo_alerta = %s AND a.timestamp_alerta >= %s ORDER BY a.id_alerta"
        )
        with connection.cursor() as cursor:
            cursor.execute(consulta, ["Ajuste de Umbral", antes])
            filas = cursor.fetchall()
        anotar()
        anotar("Consulta SQL de auditoría (en el prototipo, tabla alerta):")
        anotar(consulta.replace("%s", "?"))
        for fila in filas:
            anotar("  " + " | ".join(str(v) for v in fila))
        por_operario = [f for f in filas if f[2] == operario.id_usuario]
        por_supervisor = [f for f in filas if f[2] == supervisor.id_usuario]
        resultado["auditoria_bd"] = {
            "filas_supervisor": len(por_supervisor),
            "filas_operario": len(por_operario),
        }

        # 4) Bitácora con valor anterior y nuevo
        bitacora = settings.BFISH["LOG_DIR"] / "auditoria.log"
        lineas_log = []
        if bitacora.exists():
            lineas_log = [
                linea
                for linea in bitacora.read_text(encoding="utf-8", errors="replace").splitlines()
                if "AJUSTE_UMBRAL" in linea and f"usuario={supervisor.id_usuario}" in linea
            ][-4:]
        anotar()
        anotar(f"Bitácora {bitacora} (AJUSTE_UMBRAL del supervisor de prueba):")
        for linea in lineas_log:
            anotar("  " + linea)
        resultado["auditoria_log"] = len(lineas_log)

        cumple = (
            resultado["operario"]["http"] == 403
            and resultado["operario"]["sin_cambio"]
            and resultado["supervisor"]["persistido"]
            and len(por_supervisor) >= 1
            and not por_operario
        )
        resultado["cumple"] = cumple
        anotar()
        anotar(f"Resultado CP-02 (escenario RBAC): {'CUMPLE' if cumple else 'NO CUMPLE'}")
        (salida / "escenario_rbac.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
        (salida / "escenario_rbac.json").write_text(
            json.dumps(resultado, indent=2, default=str), encoding="utf-8"
        )
