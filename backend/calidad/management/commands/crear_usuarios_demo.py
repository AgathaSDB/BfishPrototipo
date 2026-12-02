"""Crea las tres cuentas de demostración (una por rol) y la configuración base."""

from django.core.management.base import BaseCommand

from calidad.models import ConfiguracionSistema, Rol, UsuarioRoles

USUARIOS_DEMO = [
    ("operario", Rol.OPERARIO),
    ("supervisor", Rol.SUPERVISOR),
    ("admin", Rol.ADMINISTRADOR),
]


class Command(BaseCommand):
    help = "Crea usuarios demo: operario, supervisor y admin (solo para pruebas)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default="Bfish2026!",
            help="Contraseña común para las cuentas demo (cámbiela en producción).",
        )

    def handle(self, *args, **opciones):
        ConfiguracionSistema.actual()
        for username, rol in USUARIOS_DEMO:
            usuario, creado = UsuarioRoles.objects.get_or_create(username=username, defaults={"rol": rol})
            if creado:
                usuario.set_password(opciones["password"])
                usuario.save()
                self.stdout.write(self.style.SUCCESS(f"Creado {username} ({rol.label})"))
            else:
                self.stdout.write(f"Ya existía {username}")
