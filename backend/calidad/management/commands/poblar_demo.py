"""Genera turnos históricos simulados para demostrar reportes y pruebas de carga.

Ejemplo: python manage.py poblar_demo --turnos 100 --filetes 300
"""

import random
import uuid
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from calidad.models import (
    Alerta,
    ClaseDefecto,
    LoteTurno,
    NombreTurno,
    RegistroFilete,
    ResultadoFilete,
    Rol,
    TipoAlerta,
    UsuarioRoles,
)


class Command(BaseCommand):
    help = "Crea turnos cerrados con filetes y alertas simuladas (solo demostración)."

    def add_arguments(self, parser):
        parser.add_argument("--turnos", type=int, default=20)
        parser.add_argument("--filetes", type=int, default=300, help="Filetes por turno.")
        parser.add_argument("--semilla", type=int, default=42)

    @transaction.atomic
    def handle(self, *args, **op):
        rng = random.Random(op["semilla"])
        responsable = UsuarioRoles.objects.filter(rol=Rol.SUPERVISOR).first()
        if responsable is None:
            raise CommandError("Ejecute primero: python manage.py crear_usuarios_demo")
        clases = list(ClaseDefecto.values)
        ahora = timezone.now()
        for i in range(op["turnos"]):
            inicio = ahora - timedelta(days=op["turnos"] - i, hours=rng.choice([0, 6]))
            manana = inicio.hour < 12
            turno = LoteTurno.objects.create(
                id_usuario=responsable,
                nombre_turno=NombreTurno.TURNO_A if manana else NombreTurno.TURNO_B,
                fecha_inicio=inicio,
                fecha_cierre=inicio + timedelta(hours=6),
                total_filetes=op["filetes"],
            )
            tasa_objetivo = rng.uniform(0.005, 0.045)
            registros, alertas = [], []
            for n in range(op["filetes"]):
                defectuoso = rng.random() < tasa_objetivo
                instante = inicio + timedelta(seconds=n * 6 + rng.random())
                registros.append(
                    RegistroFilete(
                        id_filete=uuid.uuid4(),
                        id_turno=turno,
                        timestamp_captura=instante,
                        resultado=ResultadoFilete.DEFECTUOSO if defectuoso else ResultadoFilete.CONFORME,
                        clase_defecto=rng.choice(clases) if defectuoso else None,
                        confianza_yolo=round(rng.uniform(0.55, 0.98), 4),
                    )
                )
                if defectuoso:
                    alertas.append(
                        Alerta(
                            id_turno=turno,
                            tipo_alerta=TipoAlerta.DEFECTO_UNITARIO,
                            umbral_disparado=registros[-1].confianza_yolo,
                            timestamp_alerta=instante,
                        )
                    )
            RegistroFilete.objects.bulk_create(registros, batch_size=1000)
            if tasa_objetivo > 0.02:
                alertas.append(
                    Alerta(
                        id_turno=turno,
                        tipo_alerta=TipoAlerta.MERMA_CRITICA,
                        umbral_disparado=round(tasa_objetivo * 100, 2),
                        timestamp_alerta=inicio + timedelta(hours=3),
                    )
                )
            Alerta.objects.bulk_create(alertas, batch_size=1000)
        self.stdout.write(
            self.style.SUCCESS(f"Creados {op['turnos']} turnos con {op['filetes']} filetes cada uno.")
        )
