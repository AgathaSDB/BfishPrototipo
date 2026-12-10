"""Prepara la base de prueba para CP-06 (estrés): usuarios de sesión y un turno abierto.

Crea (o reactiva) dos supervisores y tres operarios con la contraseña indicada,
cierra los turnos abiertos y abre el turno "CP06-ESTRES". Usar solo con la base
de prueba, nunca con la de la demo.
"""

import json

from django.core.management.base import BaseCommand

from calidad import services
from calidad.models import LoteTurno, NombreRol, Rol, Usuario

USUARIOS = [
    ("cp06_sup1", NombreRol.SUPERVISOR),
    ("cp06_sup2", NombreRol.SUPERVISOR),
    ("cp06_op1", NombreRol.OPERARIO),
    ("cp06_op2", NombreRol.OPERARIO),
    ("cp06_op3", NombreRol.OPERARIO),
]


class Command(BaseCommand):
    help = "Usuarios y turno abierto para la prueba de estrés CP-06 (solo base de prueba)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="PruebaCP06#2026")
        parser.add_argument("--lote", default="CP06-ESTRES")

    def handle(self, *args, **op):
        usuarios = {}
        for username, rol in USUARIOS:
            usuario, _ = Usuario.objects.get_or_create(
                username=username,
                defaults={
                    "id_rol": Rol.objects.de_nombre(rol),
                    "nombre_completo": f"Sesión de prueba {username}",
                },
            )
            usuario.id_rol = Rol.objects.de_nombre(rol)
            usuario.activo = True
            usuario.set_password(op["password"])
            usuario.save()
            usuarios[username] = rol
        supervisor = Usuario.objects.get(username="cp06_sup1")
        for turno in LoteTurno.objects.activos():
            services.cerrar_turno(turno, supervisor)
        turno = services.abrir_turno(supervisor, "Turno A", op["lote"])
        self.stdout.write(json.dumps({"id_turno": turno.id_turno, "usuarios": usuarios}, ensure_ascii=False))
