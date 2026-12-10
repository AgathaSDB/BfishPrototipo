from django.contrib.auth import views as auth_views
from django.urls import path

from . import api, views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html", redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("turnos/abrir/", views.abrir_turno, name="abrir_turno"),
    path("camara/", views.cambiar_camara, name="cambiar_camara"),
    path("turnos/<int:id_turno>/cerrar/", views.cerrar_turno, name="cerrar_turno"),
    path("turnos/<int:id_turno>/", views.detalle_turno, name="detalle_turno"),
    path("turnos/<int:id_turno>/balanza/", views.registrar_merma_balanza, name="registrar_merma_balanza"),
    path("turnos/<int:id_turno>/filetes.csv", views.detalle_turno_csv, name="detalle_turno_csv"),
    path("evidencias/<uuid:id_filete>.jpg", views.evidencia, name="evidencia"),
    path("alertas/<int:id_alerta>/medida/", views.registrar_medida, name="registrar_medida"),
    path("umbrales/", views.umbrales, name="umbrales"),
    path("reportes/", views.reportes_view, name="reportes"),
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/nuevo/", views.usuario_form, name="usuario_nuevo"),
    path("usuarios/<int:id_usuario>/", views.usuario_form, name="usuario_editar"),
    # API REST
    path("api/salud/", api.SaludView.as_view(), name="api_salud"),
    path("api/ingesta/", api.IngestaHTTPView.as_view(), name="api_ingesta"),
    path("api/estado/", api.EstadoLineaView.as_view(), name="api_estado"),
    path("api/latencia/", api.LatenciaView.as_view(), name="api_latencia"),
    path("api/retiro/", api.RetiroView.as_view(), name="api_retiro"),
    path("api/sesion/", api.SesionView.as_view(), name="api_sesion"),
]
