"""Panel de administración de Django (solo perfil Administrador)."""

from django.contrib import admin

from .models import (
    Alerta,
    AuditoriaCambio,
    ConfiguracionUmbral,
    LoteTurno,
    MedidaCorrectiva,
    ParametroOperacion,
    RegistroFilete,
    Rol,
    SeguimientoDefecto,
    Usuario,
)


class SoloLecturaAdmin(admin.ModelAdmin):
    """Registros de calidad inmutables desde el panel (trazabilidad ISO 9001)."""

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Rol)
class RolAdmin(SoloLecturaAdmin):
    list_display = ("id_rol", "nombre_rol", "descripcion")


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ("id_usuario", "username", "nombre_completo", "id_rol", "activo", "fecha_creacion")
    list_filter = ("id_rol", "activo")
    search_fields = ("username", "nombre_completo")
    exclude = ("password",)  # las contraseñas se gestionan desde /usuarios/

    def has_delete_permission(self, request, obj=None):
        return False  # las cuentas se desactivan, no se eliminan


@admin.register(ConfiguracionUmbral)
class ConfiguracionUmbralAdmin(SoloLecturaAdmin):
    list_display = (
        "id_config",
        "umbral_confianza",
        "umbral_merma_pct",
        "vigente",
        "vigente_desde",
        "id_usuario",
    )


@admin.register(LoteTurno)
class LoteTurnoAdmin(SoloLecturaAdmin):
    list_display = (
        "id_turno",
        "codigo_lote",
        "nombre_turno",
        "estado",
        "id_usuario",
        "fecha_inicio",
        "fecha_cierre",
        "merma_balanza_kg",
    )
    list_filter = ("estado", "nombre_turno")


@admin.register(RegistroFilete)
class RegistroFileteAdmin(SoloLecturaAdmin):
    list_display = (
        "id_filete",
        "id_turno",
        "id_track",
        "timestamp_captura",
        "resultado",
        "clase_defecto",
        "confianza_yolo",
    )
    list_filter = ("resultado", "clase_defecto")


@admin.register(Alerta)
class AlertaAdmin(SoloLecturaAdmin):
    list_display = (
        "id_alerta",
        "id_turno",
        "tipo_alerta",
        "valor_detectado",
        "umbral_disparado",
        "estado",
        "timestamp_alerta",
    )
    list_filter = ("tipo_alerta", "estado")


@admin.register(MedidaCorrectiva)
class MedidaCorrectivaAdmin(SoloLecturaAdmin):
    list_display = ("id_medida", "id_alerta", "id_usuario", "resultado", "fecha_registro")


@admin.register(AuditoriaCambio)
class AuditoriaCambioAdmin(SoloLecturaAdmin):
    list_display = ("id_auditoria", "fecha_hora", "id_usuario", "entidad_afectada", "id_registro", "accion")
    list_filter = ("entidad_afectada", "accion")


@admin.register(SeguimientoDefecto)
class SeguimientoDefectoAdmin(SoloLecturaAdmin):
    list_display = ("filete", "latencia_ms", "retirado_en", "retirado_por", "tiempo_reaccion_ms")


admin.site.register(ParametroOperacion)
