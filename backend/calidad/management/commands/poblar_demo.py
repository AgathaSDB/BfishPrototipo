"""Genera turnos históricos simulados para demostrar reportes y pruebas de carga.

Ejemplo: python manage.py poblar_demo --turnos 100 --filetes 300
"""

import random
import uuid
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from calidad import services
from calidad.models import (
    Alerta,
    ClaseDefecto,
    EstadoAlerta,
    EstadoTurno,
    LoteTurno,
    NombreRol,
    NombreTurno,
    RegistroFilete,
    ResultadoFilete,
    TipoAlerta,
    Usuario,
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
        responsable = Usuario.objects.filter(id_rol__nombre_rol=NombreRol.SUPERVISOR).first()
        config = services.config_vigente()
        if responsable is None or config.pk is None:
            raise CommandError("Ejecute primero: python manage.py crear_usuarios_demo")
        umbral_confianza = config.umbral_confianza * 100
        clases = list(ClaseDefecto.values)
        ahora = timezone.now()
        for i in range(op["turnos"]):
            inicio = ahora - timedelta(days=op["turnos"] - i, hours=rng.choice([0, 6]))
            manana = inicio.hour < 12
            turno = LoteTurno.objects.create(
                id_usuario=responsable,
                id_config=config,
                codigo_lote=f"L{timezone.localtime(inicio):%Y%m%d}-{'A' if manana else 'B'}",
                nombre_turno=NombreTurno.TURNO_A if manana else NombreTurno.TURNO_B,
                fecha_inicio=inicio,
                fecha_cierre=inicio + timedelta(hours=6),
                estado=EstadoTurno.CERRADO,
            )
            tasa_objetivo = rng.uniform(0.005, 0.045)
            registros, alertas = [], []
            for n in range(op["filetes"]):
                defectuoso = rng.random() < tasa_objetivo
                instante = inicio + timedelta(seconds=n * 6 + rng.random())
                filete = RegistroFilete(
                    id_filete=uuid.uuid4(),
                    id_turno=turno,
                    id_track=n + 1,
                    timestamp_captura=instante,
                    resultado=ResultadoFilete.DEFECTUOSO if defectuoso else ResultadoFilete.CONFORME,
                    clase_defecto=rng.choice(clases) if defectuoso else None,
                    confianza_yolo=Decimal(str(round(rng.uniform(0.55, 0.98), 3))),
                )
                registros.append(filete)
                if defectuoso:
                    alertas.append(
                        Alerta(
                            id_turno=turno,
                            id_filete=filete,
                            tipo_alerta=TipoAlerta.DEFECTO,
                            valor_detectado=(filete.confianza_yolo * 100).quantize(Decimal("0.01")),
                            umbral_disparado=umbral_confianza.quantize(Decimal("0.01")),
                            estado=EstadoAlerta.CERRADA,
                            timestamp_alerta=instante,
                        )
                    )
            RegistroFilete.objects.bulk_create(registros, batch_size=1000)
            if tasa_objetivo * 100 > config.umbral_merma_pct:
                alertas.append(
                    Alerta(
                        id_turno=turno,
                        tipo_alerta=TipoAlerta.MERMA,
                        valor_detectado=Decimal(str(round(tasa_objetivo * 100, 2))),
                        umbral_disparado=config.umbral_merma_pct,
                        estado=EstadoAlerta.CERRADA,
                        timestamp_alerta=inicio + timedelta(hours=3),
                    )
                )
            Alerta.objects.bulk_create(alertas, batch_size=1000)
        self.stdout.write(
            self.style.SUCCESS(f"Creados {op['turnos']} turnos con {op['filetes']} filetes cada uno.")
        )
