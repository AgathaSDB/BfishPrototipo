"""Pruebas de control de acceso por rol, vistas web, API y reportes."""

import time

import pytest
from django.core.management import call_command
from django.urls import reverse

from calidad import services
from calidad.models import (
    AccionAuditoria,
    Alerta,
    AuditoriaCambio,
    EntidadAuditada,
    NombreRol,
    Rol,
    TipoAlerta,
    Usuario,
)

pytestmark = pytest.mark.django_db
CLAVE = "ClaveSegura#2026"


def ingresar(client, usuario):
    assert client.login(username=usuario.username, password=CLAVE)
    return client


# ----------------------------------------------------------- autenticación y RBAC
def test_dashboard_exige_sesion(client, config):
    r = client.get(reverse("dashboard"))
    assert r.status_code == 302 and reverse("login") in r["Location"]


def test_login_con_cuenta_deshabilitada_falla(client, operario):
    operario.activo = False
    operario.save()
    assert not client.login(username="op1", password=CLAVE)


def test_operario_ve_el_dashboard(client, operario, turno):
    r = ingresar(client, operario).get(reverse("dashboard"))
    assert r.status_code == 200
    assert "Retirar pieza" in r.content.decode()
    assert b"Cerrar turno" not in r.content  # sin controles de supervisor


@pytest.mark.parametrize("nombre", ["umbrales", "reportes", "usuarios"])
def test_operario_no_accede_a_funciones_restringidas(client, operario, config, nombre):
    r = ingresar(client, operario).get(reverse(nombre))
    assert r.status_code == 403


def test_supervisor_accede_a_umbrales_y_reportes_pero_no_a_usuarios(client, supervisor, config):
    ingresar(client, supervisor)
    assert client.get(reverse("umbrales")).status_code == 200
    assert client.get(reverse("reportes")).status_code == 200
    assert client.get(reverse("usuarios")).status_code == 403


def test_administrador_gestiona_usuarios(client, administrador, config):
    ingresar(client, administrador)
    assert client.get(reverse("usuarios")).status_code == 200
    r = client.post(
        reverse("usuario_nuevo"),
        {
            "username": "Nuevo",
            "nombre_completo": "Juana Pérez",
            "id_rol": operario_rol().id_rol,
            "activo": "on",
            "password1": "OtraClave#2026",
            "password2": "OtraClave#2026",
        },
    )
    assert r.status_code == 302
    nuevo = Usuario.objects.get(username="nuevo")
    assert nuevo.check_password("OtraClave#2026") and nuevo.nombre_rol == NombreRol.OPERARIO
    alta = AuditoriaCambio.objects.get(entidad_afectada=EntidadAuditada.USUARIO)
    assert alta.accion == AccionAuditoria.CREAR and alta.id_registro == str(nuevo.id_usuario)
    assert "password_hash" not in alta.valor_nuevo and alta.valor_nuevo["contrasena"] == "cambiada"

    # Desactivar (nunca eliminar) queda como acción Desactivar.
    client.post(
        reverse("usuario_editar", args=[nuevo.id_usuario]),
        {"username": "nuevo", "nombre_completo": "Juana Pérez", "id_rol": operario_rol().id_rol},
    )
    nuevo.refresh_from_db()
    assert not nuevo.activo
    baja = AuditoriaCambio.objects.filter(entidad_afectada=EntidadAuditada.USUARIO).latest("id_auditoria")
    assert baja.accion == AccionAuditoria.DESACTIVAR
    assert baja.valor_anterior["activo"] is True and baja.valor_nuevo["activo"] is False


def operario_rol():
    return Rol.objects.de_nombre(NombreRol.OPERARIO)


def test_administrador_no_puede_desactivarse_a_si_mismo(client, administrador, config):
    ingresar(client, administrador)
    r = client.post(
        reverse("usuario_editar", args=[administrador.id_usuario]),
        {
            "username": "adm1",
            "nombre_completo": "adm1",
            "id_rol": Rol.objects.de_nombre(NombreRol.ADMINISTRADOR).id_rol,
        },
    )
    assert r.status_code == 403
    administrador.refresh_from_db()
    assert administrador.activo


def test_contrasenas_distintas_son_rechazadas(client, administrador, config):
    ingresar(client, administrador)
    r = client.post(
        reverse("usuario_nuevo"),
        {
            "username": "x",
            "nombre_completo": "X",
            "id_rol": operario_rol().id_rol,
            "activo": "on",
            "password1": "OtraClave#2026",
            "password2": "Distinta#2026",
        },
    )
    assert r.status_code == 200 and not Usuario.objects.filter(username="x").exists()


# ----------------------------------------------------------- flujos del supervisor
def test_abrir_turno_exige_verificacion_optica(client, supervisor, config):
    ingresar(client, supervisor)
    client.post(reverse("abrir_turno"), {"nombre_turno": "Turno A", "codigo_lote": "L1"})
    assert services.obtener_turno_activo() is None
    client.post(
        reverse("abrir_turno"),
        {"nombre_turno": "Turno A", "codigo_lote": "L1", "calibracion_verificada": "on"},
    )
    turno = services.obtener_turno_activo()
    assert turno.nombre_turno == "Turno A" and turno.codigo_lote == "L1"


def test_abrir_turno_exige_codigo_de_lote(client, supervisor, config):
    ingresar(client, supervisor)
    datos = {"nombre_turno": "Turno A", "calibracion_verificada": "on"}
    client.post(reverse("abrir_turno"), datos)
    client.post(reverse("abrir_turno"), {**datos, "codigo_lote": "lote con espacios"})
    assert services.obtener_turno_activo() is None


def test_no_se_puede_escribir_otro_nombre_de_turno(client, supervisor, config):
    ingresar(client, supervisor)
    client.post(
        reverse("abrir_turno"),
        {"nombre_turno": "Turno inventado", "codigo_lote": "L1", "calibracion_verificada": "on"},
    )
    assert services.obtener_turno_activo() is None


def test_dashboard_ofrece_solo_turno_a_y_b(client, supervisor, config):
    html = ingresar(client, supervisor).get(reverse("dashboard")).content.decode()
    assert 'value="Turno A"' in html and 'value="Turno B"' in html
    assert 'name="nombre_turno" maxlength' not in html
    assert 'name="codigo_lote"' in html


def test_operario_no_puede_abrir_turno_por_post(client, operario, config):
    r = ingresar(client, operario).post(
        reverse("abrir_turno"),
        {"nombre_turno": "Turno A", "codigo_lote": "L1", "calibracion_verificada": "on"},
    )
    assert r.status_code == 403


def test_cerrar_turno_desde_la_web(client, supervisor, turno):
    ingresar(client, supervisor).post(
        reverse("cerrar_turno", args=[turno.id_turno]), {"merma_balanza_kg": "4.5"}
    )
    turno.refresh_from_db()
    assert turno.fecha_cierre is not None and turno.estado == "Cerrado"
    assert str(turno.merma_balanza_kg) == "4.50"


def test_pesaje_de_merma_desde_la_trazabilidad(client, supervisor, turno):
    services.cerrar_turno(turno, supervisor)
    ingresar(client, supervisor)
    url = reverse("registrar_merma_balanza", args=[turno.id_turno])
    assert client.post(url, {"merma_balanza_kg": ""}).status_code == 302
    turno.refresh_from_db()
    assert turno.merma_balanza_kg is None
    client.post(url, {"merma_balanza_kg": "7.25"})
    turno.refresh_from_db()
    assert str(turno.merma_balanza_kg) == "7.25"
    html = client.get(reverse("detalle_turno", args=[turno.id_turno])).content.decode()
    assert "Cambios auditados" in html and "merma_balanza_kg" in html


def test_ajuste_de_umbrales_desde_la_web(client, supervisor, turno):
    ingresar(client, supervisor).post(
        reverse("umbrales"),
        {
            "umbral_confianza": "0.7",
            "umbral_merma_pct": "2.5",
            "min_filetes_merma": "30",
        },
    )
    publica = services.configuracion_publica()
    assert {k: publica[k] for k in ("umbral_confianza", "umbral_merma", "min_filetes_merma")} == {
        "umbral_confianza": 0.7,
        "umbral_merma": 2.5,
        "min_filetes_merma": 30,
    }
    assert AuditoriaCambio.objects.filter(
        entidad_afectada=EntidadAuditada.CONFIGURACION_UMBRAL, accion=AccionAuditoria.MODIFICAR
    ).exists()


def test_registrar_medida_desde_la_web(client, supervisor, turno, cargar_filetes):
    cargar_filetes(30, 5)
    alerta = Alerta.objects.get(tipo_alerta=TipoAlerta.MERMA)
    ingresar(client, supervisor).post(
        reverse("registrar_medida", args=[alerta.id_alerta]),
        {
            "causa": "Cuchilla desafilada",
            "accion_aplicada": "Se ajustó la fileteadora",
            "resultado": "Normalizada",
        },
    )
    alerta.refresh_from_db()
    assert alerta.medida_correctiva.accion_aplicada == "Se ajustó la fileteadora"
    assert alerta.estado == "Atendida"


# ----------------------------------------------------------- reportes (< 3 s)
def test_reportes_csv_y_pdf_en_menos_de_3_segundos(client, supervisor, config):
    call_command("poblar_demo", turnos=100, filetes=30, semilla=1)
    ingresar(client, supervisor)
    for formato, tipo in [("csv", "text/csv"), ("pdf", "application/pdf")]:
        inicio = time.perf_counter()
        r = client.get(reverse("reportes"), {"formato": formato})
        duracion = time.perf_counter() - inicio
        assert r.status_code == 200 and r["Content-Type"].startswith(tipo)
        assert duracion < 3.0, f"{formato} tardó {duracion:.2f} s"
    contenido = client.get(reverse("reportes"), {"formato": "csv"}).content.decode()
    assert len(contenido.strip().splitlines()) == 101  # encabezado + 100 turnos


def test_reporte_html_y_filtro_de_fechas(client, supervisor, turno, cargar_filetes):
    cargar_filetes(10, 1)
    ingresar(client, supervisor)
    r = client.get(reverse("reportes"))
    assert r.status_code == 200 and r.context["resumen"]["total"] == 10
    r = client.get(reverse("reportes"), {"desde": "2030-01-01", "hasta": "2020-01-01"})
    assert r.status_code == 200 and r.context["form"].errors


def test_detalle_csv_de_trazabilidad(client, supervisor, turno, cargar_filetes):
    cargar_filetes(5, 2)
    r = ingresar(client, supervisor).get(reverse("detalle_turno_csv", args=[turno.id_turno]))
    lineas = r.content.decode().strip().splitlines()
    assert lineas[0].startswith("id_filete;id_turno") and len(lineas) == 6


# ----------------------------------------------------------- API
def test_api_salud_rapida(client, db):
    r = client.get("/api/salud/")
    assert r.status_code == 200 and r.json()["base_datos"] is True
    assert r.json()["tiempo_ms"] < 200


def test_api_estado_para_polling(client, operario, turno, payload):
    services.procesar_inferencia(payload("Defectuoso", "Hematoma", 0.9))
    ingresar(client, operario)
    datos = client.get("/api/estado/").json()
    assert datos["turno"]["id_turno"] == turno.id_turno
    assert datos["stats"]["defectuosos"] == 1
    ultimo = datos["alertas"][0]["id_alerta"]
    assert client.get(f"/api/estado/?desde_alerta={ultimo}").json()["alertas"] == []


def test_api_estado_requiere_sesion(client, config):
    assert client.get("/api/estado/").status_code == 403


def test_api_sesion_para_nginx(client, operario):
    assert client.get("/api/sesion/").status_code == 403
    assert ingresar(client, operario).get("/api/sesion/").status_code == 204


def test_api_latencia(client, operario):
    ingresar(client, operario)
    r = client.post(
        "/api/latencia/",
        {"id_filete": "x", "ts_captura_ms": 1000, "ts_render_ms": 1800},
        content_type="application/json",
    )
    assert r.json()["latencia_ms"] == 800.0
    r = client.post("/api/latencia/", {}, content_type="application/json")
    assert r.status_code == 400


# ----------------------------------------------------------- cámara
def test_supervisor_cambia_la_camara_desde_el_dashboard(client, supervisor, config):
    ingresar(client, supervisor)
    r = client.post(
        reverse("cambiar_camara"), {"fuente_camara": "telefono", "telefono_direccion": "192.168.0.10"}
    )
    assert r.status_code == 302
    assert services.configuracion_publica()["telefono_url"] == "http://192.168.0.10:4747/video"
    client.post(reverse("cambiar_camara"), {"fuente_camara": "webcam", "telefono_direccion": ""})
    assert services.configuracion_publica()["fuente_camara"] == "webcam"


def test_operario_ve_y_cambia_la_camara(client, operario, config):
    ingresar(client, operario)
    html = client.get(reverse("dashboard")).content.decode()
    assert "Usar esta cámara" in html and "Webcam del computador" in html
    assert "Abrir turno" not in html, "el operario no gestiona turnos"
    r = client.post(reverse("cambiar_camara"), {"fuente_camara": "webcam", "telefono_direccion": ""})
    assert r.status_code == 302
    assert services.configuracion_publica()["fuente_camara"] == "webcam"


def test_cambiar_camara_exige_sesion(client, config):
    r = client.post(reverse("cambiar_camara"), {"fuente_camara": "webcam"})
    assert r.status_code == 302 and reverse("login") in r["Location"]


def test_el_acuse_al_motor_incluye_la_camara(client, supervisor, turno, payload):
    services.cambiar_camara(supervisor, "webcam")
    r = client.post("/api/ingesta/", {**payload(), "token": "tok"}, content_type="application/json")
    assert r.json()["config"]["fuente_camara"] == "webcam"
