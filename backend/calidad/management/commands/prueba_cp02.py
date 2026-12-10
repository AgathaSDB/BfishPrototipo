"""CP-02: control de acceso por roles sobre el ajuste de umbrales.

Ejecuta el escenario contra la base de datos configurada (usar una base de
prueba, nunca la de la demo) y escribe la evidencia en --salida:

1. Un Operario intenta modificar la sensibilidad y el umbral de descarte:
   se espera HTTP 403 y que los umbrales no cambien.
2. Un Supervisor hace la misma modificación: se espera que se acepte, que
   quede persistida como nueva Configuracion_Umbral vigente y que quede una
   fila en Auditoria_Cambio con id_usuario, valor anterior, valor nuevo y
   fecha_hora (CU-15, control A.8.15). El comando consulta la tabla y la
   copia en logs/auditoria.log.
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
from calidad.models import NombreRol, ParametroOperacion, Rol, Usuario

CLAVE = "PruebaCP02#2026"


def usuario_prueba(username: str, rol: str) -> Usuario:
    usuario, _ = Usuario.objects.get_or_create(
        username=username,
        defaults={"id_rol": Rol.objects.de_nombre(rol), "nombre_completo": f"Usuario de prueba {rol}"},
    )
    usuario.id_rol = Rol.objects.de_nombre(rol)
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

        operario = usuario_prueba("cp02_operario", NombreRol.OPERARIO)
        supervisor = usuario_prueba("cp02_supervisor", NombreRol.SUPERVISOR)
        anotar(f"CP-02 ejecutado el {timezone.localtime():%d-%m-%Y %H:%M:%S}")
        anotar(f"Motor de base de datos: {connection.vendor} {connection.settings_dict['NAME']}")

        def vigente():
            c = services.config_vigente()
            return c, (float(c.umbral_confianza), float(c.umbral_merma_pct))

        config, inicial = vigente()
        nuevo = {
            "umbral_confianza": 0.61 if inicial[0] != 0.61 else 0.62,
            "umbral_merma_pct": 2.5 if inicial[1] != 2.5 else 2.4,
            "min_filetes_merma": ParametroOperacion.actual().min_filetes_merma,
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
            config_op, valores = vigente()
            sin_cambio = valores == inicial and config_op.id_config == config.id_config
            anotar(
                f"[Operario {operario.username}, id_usuario={operario.id_usuario}] "
                f"POST /umbrales/ -> HTTP {r.status_code}"
            )
            anotar(
                f"  Umbrales después del intento: id_config={config_op.id_config} "
                f"confianza={valores[0]} merma={valores[1]} %"
            )
            anotar(f"  ¿Sin cambios? {'Sí' if sin_cambio else 'No'}")
            resultado["operario"] = {"http": r.status_code, "sin_cambio": sin_cambio}

            # 2) Supervisor
            cliente = Client()
            assert cliente.login(username=supervisor.username, password=CLAVE)
            antes = timezone.now()
            r = cliente.post(reverse("umbrales"), nuevo)
            config_sup, valores = vigente()
            aplicado = valores == (nuevo["umbral_confianza"], nuevo["umbral_merma_pct"])
            anotar()
            anotar(
                f"[Supervisor {supervisor.username}, id_usuario={supervisor.id_usuario}] POST /umbrales/ -> "
                f"HTTP {r.status_code} (redirección a {r.get('Location', '-')})"
            )
            anotar(
                f"  Umbrales después: id_config={config_sup.id_config} confianza={valores[0]} "
                f"merma={valores[1]} %"
            )
            anotar(f"  ¿Persistido? {'Sí' if aplicado else 'No'}; id_usuario={config_sup.id_usuario_id}")
            resultado["supervisor"] = {"http": r.status_code, "persistido": aplicado}

        # 3) Registro en Auditoria_Cambio (consulta SQL)
        consulta = (
            "SELECT a.id_auditoria, a.fecha_hora, a.id_usuario, u.username, r.nombre_rol, "
            "a.entidad_afectada, a.id_registro, a.accion, a.valor_anterior, a.valor_nuevo "
            "FROM auditoria_cambio a JOIN usuario u ON u.id_usuario = a.id_usuario "
            "JOIN rol r ON r.id_rol = u.id_rol "
            "WHERE a.entidad_afectada = %s AND a.fecha_hora >= %s ORDER BY a.id_auditoria"
        )
        with connection.cursor() as cursor:
            cursor.execute(consulta, ["Configuracion_Umbral", antes])
            filas = cursor.fetchall()
        anotar()
        anotar("Consulta SQL sobre auditoria_cambio:")
        anotar(consulta.replace("%s", "?"))
        for fila in filas:
            anotar("  " + " | ".join(str(v) for v in fila))
        por_operario = [f for f in filas if f[2] == operario.id_usuario]
        por_supervisor = [f for f in filas if f[2] == supervisor.id_usuario]
        resultado["auditoria_bd"] = {
            "filas_supervisor": len(por_supervisor),
            "filas_operario": len(por_operario),
        }

        # 4) Copia en la bitácora de archivo
        bitacora = settings.BFISH["LOG_DIR"] / "auditoria.log"
        lineas_log = []
        if bitacora.exists():
            lineas_log = [
                linea
                for linea in bitacora.read_text(encoding="utf-8", errors="replace").splitlines()
                if "entidad=Configuracion_Umbral" in linea and f"usuario={supervisor.id_usuario}" in linea
            ][-2:]
        anotar()
        anotar(f"Bitácora {bitacora} (cambios de umbral del supervisor de prueba):")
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
