"""Fija la cámara del motor de visión desde la consola (lo usan los lanzadores de la demo).

Ejemplos:
    python manage.py configurar_camara --fuente iphone --direccion 192.168.0.10
    python manage.py configurar_camara --fuente webcam
"""

import logging

from django.core.management.base import BaseCommand, CommandError

from calidad import services
from calidad.models import ConfiguracionSistema, FuenteCamara

auditoria = logging.getLogger("bfish.auditoria")


class Command(BaseCommand):
    help = "Selecciona la cámara (webcam del computador o iPhone con DroidCam)."

    def add_arguments(self, parser):
        parser.add_argument("--fuente", required=True, choices=FuenteCamara.values)
        parser.add_argument("--direccion", default="", help="IP o URL de DroidCam en el iPhone")

    def handle(self, *args, **op):
        config = ConfiguracionSistema.actual()
        url = services.normalizar_direccion_iphone(op["direccion"])
        if op["fuente"] == FuenteCamara.IPHONE and not (url or config.iphone_direccion):
            raise CommandError("Indique --direccion con la IP que muestra DroidCam.")
        config.fuente_camara = op["fuente"]
        if url:
            config.iphone_direccion = url
        config.save()
        auditoria.info(
            "CAMBIO_CAMARA nueva=%s direccion=%s usuario=consola", op["fuente"], config.iphone_direccion
        )
        destino = config.iphone_direccion if op["fuente"] == FuenteCamara.IPHONE else "webcam del computador"
        self.stdout.write(self.style.SUCCESS(f"Cámara configurada: {destino}"))
