"""Fija la cámara del motor de visión desde la consola (lo usan los lanzadores de la demo).

Ejemplos:
    python manage.py configurar_camara --fuente telefono --direccion 192.168.0.10
    python manage.py configurar_camara --fuente webcam
"""

import logging

from django.core.management.base import BaseCommand, CommandError

from calidad import services
from calidad.models import ConfiguracionSistema, FuenteCamara

auditoria = logging.getLogger("bfish.auditoria")

# Nombre usado por versiones anteriores de los lanzadores.
ALIAS = {"iphone": FuenteCamara.TELEFONO}


class Command(BaseCommand):
    help = "Selecciona la cámara (webcam del computador o teléfono con DroidCam)."

    def add_arguments(self, parser):
        parser.add_argument("--fuente", required=True, choices=[*FuenteCamara.values, *ALIAS])
        parser.add_argument("--direccion", default="", help="IP o URL de DroidCam en el teléfono")

    def handle(self, *args, **op):
        fuente = ALIAS.get(op["fuente"], op["fuente"])
        config = ConfiguracionSistema.actual()
        url = services.normalizar_direccion_telefono(op["direccion"])
        if fuente == FuenteCamara.TELEFONO and not (url or config.telefono_direccion):
            raise CommandError("Indique --direccion con la IP que muestra DroidCam.")
        config.fuente_camara = fuente
        if url:
            config.telefono_direccion = url
        config.save()
        auditoria.info(
            "CAMBIO_CAMARA nueva=%s direccion=%s usuario=consola", fuente, config.telefono_direccion
        )
        destino = config.telefono_direccion if fuente == FuenteCamara.TELEFONO else "webcam del computador"
        self.stdout.write(self.style.SUCCESS(f"Cámara configurada: {destino}"))
