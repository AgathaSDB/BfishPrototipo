"""Deja la base de datos lista para la demo sin borrar nada.

Crea los usuarios demo y los umbrales iniciales si faltan, carga 20 turnos de
historial solo si la base no tiene turnos, e informa el motor de base de datos
y las filas de las ocho entidades del Anexo 8.
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection

from calidad.models import (
    Alerta,
    AuditoriaCambio,
    ConfiguracionUmbral,
    LoteTurno,
    MedidaCorrectiva,
    RegistroFilete,
    Rol,
    Usuario,
)

ENTIDADES = [
    Rol,
    Usuario,
    ConfiguracionUmbral,
    LoteTurno,
    RegistroFilete,
    Alerta,
    MedidaCorrectiva,
    AuditoriaCambio,
]


class Command(BaseCommand):
    help = "Crea usuarios demo e historial si la base está vacía y muestra el resumen de tablas."

    def add_arguments(self, parser):
        parser.add_argument("--turnos", type=int, default=20, help="Turnos de historial si no hay ninguno.")

    def handle(self, *args, **op):
        call_command("crear_usuarios_demo", stdout=self.stdout)
        if not LoteTurno.objects.exists() and op["turnos"] > 0:
            call_command("poblar_demo", turnos=op["turnos"], stdout=self.stdout)
        with connection.cursor() as cursor:
            if connection.vendor == "postgresql":
                cursor.execute("SELECT version()")
            else:
                cursor.execute("SELECT 'SQLite ' || sqlite_version()")
            version = cursor.fetchone()[0]
        self.stdout.write(f"Motor de base de datos: {version}")
        for modelo in ENTIDADES:
            self.stdout.write(f"  {modelo._meta.db_table}: {modelo.objects.count()} filas")
