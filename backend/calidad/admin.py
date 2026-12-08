"""Panel de administración de Django (solo perfil Administrador)."""

from django.contrib import admin

from .models import (
    Alerta,
    ConfiguracionSistema,
    LoteTurno,
    MedidaCorrectiva,
    RegistroFilete,
    SeguimientoDefecto,
    UsuarioRoles,
)


@admin.register(UsuarioRoles)
class UsuarioRolesAdmin(admin.ModelAdmin):
    list_display = ("id_usuario", "username", "rol", "activo", "fecha_creacion")
    list_filter = ("rol", "activo")
    search_fields = ("username",)
    exclude = ("password",)  # las contraseñas se gestionan desde /usuarios/


@admin.register(LoteTurno)
class LoteTurnoAdmin(admin.ModelAdmin):
    list_display = ("id_turno", "nombre_turno", "id_usuario", "fecha_inicio", "fecha_cierre", "total_filetes")
    list_filter = ("fecha_inicio",)
    readonly_fields = ("total_filetes",)


@admin.register(RegistroFilete)
class RegistroFileteAdmin(admin.ModelAdmin):
    list_display = (
        "id_filete",
        "id_turno",
        "timestamp_captura",
        "resultado",
        "clase_defecto",
        "confianza_yolo",
    )
    list_filter = ("resultado", "clase_defecto")
    # Registros de calidad inmutables desde el panel (trazabilidad ISO 9001).
    readonly_fields = [f.name for f in RegistroFilete._meta.fields]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Alerta)
class AlertaAdmin(admin.ModelAdmin):
    list_display = (
        "id_alerta",
        "id_turno",
        "tipo_alerta",
        "umbral_disparado",
        "id_usuario",
        "timestamp_alerta",
    )
    list_filter = ("tipo_alerta",)
    readonly_fields = [f.name for f in Alerta._meta.fields]

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(ConfiguracionSistema)
admin.site.register(MedidaCorrectiva)


@admin.register(SeguimientoDefecto)
class SeguimientoDefectoAdmin(admin.ModelAdmin):
    list_display = ("filete", "alerta", "latencia_ms", "retirado_en", "retirado_por", "tiempo_reaccion_ms")
    readonly_fields = [f.name for f in SeguimientoDefecto._meta.fields]

    def has_delete_permission(self, request, obj=None):
        return False
