"""Detecta una base de datos creada con el modelo anterior al Anexo 8.

Hasta el 10-12-2026 el prototipo usaba la tabla `usuario_roles` y no tenía
`rol` ni `auditoria_cambio`. Esa base no se puede migrar en el lugar: hay que
recrearla con REINICIAR_DATOS_DEMO.cmd (solo contiene datos de demostración).
"""

import sys

from django.core.management.base import BaseCommand
from django.db import connection

TABLA_ANTERIOR = "usuario_roles"


class Command(BaseCommand):
    help = "Termina con código 3 si la base de datos tiene el modelo anterior al Anexo 8."

    def handle(self, *args, **opciones):
        tablas = set(connection.introspection.table_names())
        if TABLA_ANTERIOR in tablas and "auditoria_cambio" not in tablas:
            self.stderr.write(
                "La base de datos de la demo tiene el modelo de datos anterior.\n"
                "Ejecute scripts\\windows\\REINICIAR_DATOS_DEMO.cmd para recrearla con las 8 entidades "
                "del Anexo 8 (se borran solo los datos de demostración)."
            )
            sys.exit(3)
        self.stdout.write("Esquema al día.")
