"""Crea las tres cuentas de demostración (una por rol) y los umbrales iniciales."""

from django.core.management.base import BaseCommand
from django.db import transaction

from calidad import services
from calidad.models import NombreRol, ParametroOperacion, Rol, Usuario

USUARIOS_DEMO = [
    ("operario", "Operario de línea (demo)", NombreRol.OPERARIO),
    ("supervisor", "Supervisor de Calidad (demo)", NombreRol.SUPERVISOR),
    ("admin", "Administrador del sistema (demo)", NombreRol.ADMINISTRADOR),
]


class Command(BaseCommand):
    help = "Crea usuarios demo: operario, supervisor y admin (solo para pruebas)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default="Bfish2026!",
            help="Contraseña común para las cuentas demo (cámbiela en producción).",
        )

    @transaction.atomic
    def handle(self, *args, **opciones):
        ParametroOperacion.actual()
        for username, nombre, rol in USUARIOS_DEMO:
            usuario, creado = Usuario.objects.get_or_create(
                username=username,
                defaults={"id_rol": Rol.objects.de_nombre(rol), "nombre_completo": nombre},
            )
            if creado:
                usuario.set_password(opciones["password"])
                usuario.save()
                self.stdout.write(self.style.SUCCESS(f"Creado {username} ({rol})"))
            else:
                self.stdout.write(f"Ya existía {username}")
        if services.config_vigente().pk is None:
            admin = Usuario.objects.get(username="admin")
            config = services.config_vigente()
            config = services.nueva_config(admin, config.umbral_confianza, config.umbral_merma_pct)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Umbrales iniciales #{config.id_config}: confianza {config.umbral_confianza}, "
                    f"merma {config.umbral_merma_pct} %"
                )
            )
