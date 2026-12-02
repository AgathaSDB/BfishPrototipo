"""Control de acceso basado en roles (ISO/IEC 27001:2022 A.5.15 y A.8.2)."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission

from .models import Rol


def rol_requerido(rol: str):
    """Decorador para vistas web: exige un rol mínimo (con herencia)."""

    def decorador(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.tiene_rol_minimo(rol):
                raise PermissionDenied("Su perfil no tiene acceso a esta función.")
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador


supervisor_requerido = rol_requerido(Rol.SUPERVISOR)
administrador_requerido = rol_requerido(Rol.ADMINISTRADOR)


class EsSupervisor(BasePermission):
    message = "Se requiere perfil Supervisor de Calidad o Administrador."

    def has_permission(self, request, view):
        usuario = request.user
        return bool(usuario and usuario.is_authenticated and usuario.es_supervisor)


class EsAdministrador(BasePermission):
    message = "Se requiere perfil Administrador."

    def has_permission(self, request, view):
        usuario = request.user
        return bool(usuario and usuario.is_authenticated and usuario.es_administrador)
