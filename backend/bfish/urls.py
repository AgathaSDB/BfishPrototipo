from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Sistema Bfish — Administración"
admin.site.site_title = "Bfish"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("calidad.urls")),
]
