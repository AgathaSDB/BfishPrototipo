"""Sincroniza manualmente el buffer local de inferencias con PostgreSQL."""

from django.core.management.base import BaseCommand

from calidad import ingesta


class Command(BaseCommand):
    help = "Reprocesa los archivos JSON pendientes del buffer local."

    def handle(self, *args, **opciones):
        pendientes = ingesta.pendientes_en_buffer()
        sincronizados = ingesta.sincronizar_buffer(limite=100_000)
        self.stdout.write(self.style.SUCCESS(f"Sincronizados {sincronizados} de {pendientes} pendientes."))
