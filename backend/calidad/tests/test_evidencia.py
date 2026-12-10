"""Evidencia de defectos, confirmación de retiro e indicadores de aceptación (Tabla 16)."""

import base64
from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from calidad import services
from calidad.models import (
    Alerta,
    EstadoAlerta,
    ParametroOperacion,
    RegistroFilete,
    SeguimientoDefecto,
    TipoAlerta,
)

pytestmark = pytest.mark.django_db
CLAVE = "ClaveSegura#2026"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200 + b"\xff\xd9"
JPEG_B64 = base64.b64encode(JPEG).decode()


def ingresar(client, usuario):
    assert client.login(username=usuario.username, password=CLAVE)
    return client


def defectuoso(payload, **extra):
    datos = payload("Defectuoso", "Hematoma", 0.88, evidencia_jpg=JPEG_B64, **extra)
    services.procesar_inferencia(datos)
    return RegistroFilete.objects.get(pk=datos["id_filete"])


def seguimiento(filete):
    return SeguimientoDefecto.objects.get(filete=filete)


# ----------------------------------------------------------- evidencia
def test_defectuoso_guarda_evidencia_y_la_vincula_a_la_alerta(turno, payload, settings):
    filete = defectuoso(payload)
    nombre = seguimiento(filete).evidencia.name
    assert nombre.startswith("evidencias/") and nombre.endswith(f"{filete.id_filete}.jpg")
    assert (settings.MEDIA_ROOT / nombre).read_bytes() == JPEG
    alerta = Alerta.objects.get(tipo_alerta=TipoAlerta.DEFECTO)
    assert alerta.id_filete_id == filete.id_filete
    datos = services.serializar_alerta(alerta)
    assert datos["filete"]["evidencia_url"] == reverse("evidencia", args=[filete.id_filete])
    assert datos["filete"]["retirado"] is False


@pytest.mark.parametrize(
    "evidencia",
    ["no-es-base64!!", base64.b64encode(b"GIF89a....").decode(), ""],
)
def test_evidencia_invalida_no_impide_registrar_el_filete(turno, payload, evidencia):
    datos = payload("Defectuoso", "Espina o agalla", 0.8, evidencia_jpg=evidencia)
    assert services.procesar_inferencia(datos)["registrado"] is True
    filete = RegistroFilete.objects.get(pk=datos["id_filete"])
    assert not seguimiento(filete).evidencia, "la alerta y su seguimiento se registran igual"
    assert services.url_evidencia(seguimiento(filete)) is None


def test_evidencia_demasiado_grande_se_descarta(turno, payload, settings):
    settings.BFISH = {**settings.BFISH, "EVIDENCIA_MAX_BYTES": 100}
    assert not seguimiento(defectuoso(payload)).evidencia


def test_filete_conforme_no_guarda_evidencia(turno, payload):
    datos = payload(evidencia_jpg=JPEG_B64)
    services.procesar_inferencia(datos)
    assert not SeguimientoDefecto.objects.filter(filete_id=datos["id_filete"]).exists()


def test_evento_de_defecto_lleva_la_url_de_la_evidencia(turno, payload, monkeypatch):
    eventos = []
    monkeypatch.setattr(services, "notificar_al_confirmar", eventos.append)
    filete = defectuoso(payload)
    evento = next(e for e in eventos if e["evento"] == "defecto")
    assert evento["evidencia_url"] == reverse("evidencia", args=[filete.id_filete])
    assert evento["id_filete"] == str(filete.id_filete)


def test_vista_de_evidencia_exige_sesion_y_entrega_jpeg(client, operario, turno, payload):
    filete = defectuoso(payload)
    url = reverse("evidencia", args=[filete.id_filete])
    r = client.get(url)
    assert r.status_code == 302 and reverse("login") in r["Location"]
    r = ingresar(client, operario).get(url)
    assert r.status_code == 200 and r["Content-Type"] == "image/jpeg"
    assert b"".join(r.streaming_content) == JPEG


def test_vista_de_evidencia_sin_imagen_responde_404(client, operario, turno, payload):
    datos = payload("Defectuoso", "Espina o agalla", 0.8)
    services.procesar_inferencia(datos)
    r = ingresar(client, operario).get(reverse("evidencia", args=[datos["id_filete"]]))
    assert r.status_code == 404


def test_dashboard_muestra_la_galeria_de_evidencias(client, operario, turno, payload):
    filete = defectuoso(payload)
    html = ingresar(client, operario).get(reverse("dashboard")).content.decode()
    assert "Evidencia de defectos" in html
    assert reverse("evidencia", args=[filete.id_filete]) in html
    assert "Confirmar retiro" in html


def test_polling_entrega_el_filete_de_la_alerta(client, operario, turno, payload):
    filete = defectuoso(payload)
    alertas = ingresar(client, operario).get("/api/estado/").json()["alertas"]
    unitaria = next(a for a in alertas if a["tipo_alerta"] == TipoAlerta.DEFECTO)
    assert unitaria["filete"]["id_filete"] == str(filete.id_filete)
    assert unitaria["filete"]["clase_defecto"] == "Hematoma"


# ----------------------------------------------------------- retiro de la pieza
def test_operario_confirma_el_retiro_con_su_tiempo_de_reaccion(client, operario, turno, payload):
    filete = defectuoso(payload)
    ingresar(client, operario)
    r = client.post(
        reverse("api_retiro"),
        {"id_filete": str(filete.id_filete), "tiempo_reaccion_ms": 1450},
        content_type="application/json",
    )
    assert r.status_code == 200 and r.json()["tiempo_reaccion_ms"] == 1450.0
    s = seguimiento(filete)
    assert s.retirado_en is not None and s.retirado_por == operario
    assert filete.alertas.get().estado == EstadoAlerta.ATENDIDA
    # Confirmar de nuevo no cambia el primer registro.
    client.post(
        reverse("api_retiro"),
        {"id_filete": str(filete.id_filete), "tiempo_reaccion_ms": 9000},
        content_type="application/json",
    )
    assert seguimiento(filete).tiempo_reaccion_ms == 1450.0


def test_retiro_solo_de_piezas_defectuosas_existentes(client, operario, turno, payload):
    conforme = payload()
    services.procesar_inferencia(conforme)
    ingresar(client, operario)
    r = client.post(
        reverse("api_retiro"), {"id_filete": conforme["id_filete"]}, content_type="application/json"
    )
    assert r.status_code == 400
    r = client.post(reverse("api_retiro"), {"id_filete": "no-existe"}, content_type="application/json")
    assert r.status_code == 400


def test_retiro_exige_sesion(client, turno, payload):
    filete = defectuoso(payload)
    r = client.post(
        reverse("api_retiro"), {"id_filete": str(filete.id_filete)}, content_type="application/json"
    )
    assert r.status_code == 403


def test_tiempo_de_reaccion_fuera_de_rango_se_ignora(operario, turno, payload):
    filete = defectuoso(payload)
    services.registrar_retiro(operario, filete.id_filete, -5)
    s = seguimiento(filete)
    assert s.retirado_en is not None and s.tiempo_reaccion_ms is None


# ----------------------------------------------------------- KPI e indicadores
def test_latencia_se_guarda_en_el_filete(operario, turno, payload):
    filete = defectuoso(payload)
    services.registrar_latencia(str(filete.id_filete), 1000, 1650)
    services.registrar_latencia(str(filete.id_filete), 1000, 5000)  # otra pantalla, más tarde
    assert seguimiento(filete).latencia_ms == 650.0


def test_indicadores_de_aceptacion_del_turno(operario, turno, payload):
    a, b = defectuoso(payload), defectuoso(payload)
    services.procesar_inferencia(payload())
    services.registrar_retiro(operario, a.id_filete, 1200)
    services.registrar_latencia(str(a.id_filete), 0, 400)
    services.registrar_latencia(str(b.id_filete), 0, 800)
    ind = services.indicadores_turno(turno)
    assert ind["defectuosos"] == 2 and ind["retirados"] == 1 and ind["tasa_retiro"] == 50.0
    assert ind["reaccion_promedio_s"] == 1.2
    assert ind["con_evidencia"] == 2
    assert ind["latencia_promedio_ms"] == 600 and ind["latencia_p95_ms"] == 800


def test_pagina_de_trazabilidad_del_turno(client, supervisor, operario, turno, payload):
    filete = defectuoso(payload)
    services.registrar_retiro(operario, filete.id_filete, 900)
    url = reverse("detalle_turno", args=[turno.id_turno])
    html = ingresar(client, supervisor).get(url).content.decode()
    assert "Evidencia de piezas defectuosas" in html
    assert reverse("evidencia", args=[filete.id_filete]) in html
    assert "Retirada por op1" in html
    client.logout()
    assert ingresar(client, operario).get(url).status_code == 403


def test_csv_de_trazabilidad_incluye_evidencia_y_retiro(client, supervisor, operario, turno, payload):
    filete = defectuoso(payload)
    services.registrar_retiro(operario, filete.id_filete, 700)
    r = ingresar(client, supervisor).get(reverse("detalle_turno_csv", args=[turno.id_turno]))
    encabezado, fila = r.content.decode().strip().splitlines()
    assert encabezado.endswith("evidencia;latencia_ms;retirado_en;tiempo_reaccion_ms")
    assert seguimiento(filete).evidencia.name in fila and fila.endswith(";700")


def test_reporte_resume_los_retiros(client, supervisor, operario, turno, payload):
    filete = defectuoso(payload)
    services.registrar_retiro(operario, filete.id_filete, 700)
    r = ingresar(client, supervisor).get(reverse("reportes") + "?formato=csv")
    encabezado, fila = r.content.decode().strip().splitlines()
    assert encabezado.endswith("retiros_confirmados;merma_balanza_kg") and fila.endswith(";1;")
    assert ingresar(client, supervisor).get(reverse("reportes") + "?formato=pdf").status_code == 200


# ----------------------------------------------------------- cámara del teléfono
def test_comando_configurar_camara_acepta_el_nombre_anterior(config):
    call_command("configurar_camara", "--fuente", "iphone", "--direccion", "192.168.0.20", stdout=StringIO())
    c = ParametroOperacion.actual()
    assert c.fuente_camara == "telefono"
    assert c.telefono_direccion == "http://192.168.0.20:4747/video"


def test_dashboard_habla_de_telefono_y_no_de_iphone(client, operario, config):
    html = ingresar(client, operario).get(reverse("dashboard")).content.decode()
    assert "Cámara del teléfono" in html
    assert "iPhone" not in html


# ----------------------------------------------------------- KPI 3 disponibilidad
def test_disponibilidad_suma_solo_tiempo_con_camara_conectada(turno):
    from datetime import timedelta

    from django.utils import timezone

    t0 = timezone.now()
    services.acumular_disponibilidad(turno, "conectada", t0)
    services.acumular_disponibilidad(turno, "conectada", t0 + timedelta(seconds=2))
    services.acumular_disponibilidad(turno, "conectada", t0 + timedelta(seconds=4))
    services.acumular_disponibilidad(turno, "desconectada", t0 + timedelta(seconds=6))
    services.acumular_disponibilidad(turno, "conectada", t0 + timedelta(seconds=8))
    # Hueco de 60 s sin latidos (motor detenido): no cuenta.
    services.acumular_disponibilidad(turno, "conectada", t0 + timedelta(seconds=68))
    services.acumular_disponibilidad(turno, "conectada", t0 + timedelta(seconds=70))
    turno.refresh_from_db()
    assert turno.disponibilidad.segundos_operativos == pytest.approx(6.0)
    turno.fecha_inicio = t0
    turno.fecha_cierre = t0 + timedelta(seconds=100)
    assert services.disponibilidad_pct(turno) == 6.0


def test_latido_del_motor_alimenta_la_disponibilidad(turno):
    services.registrar_estado_motor({"camara": "conectada", "fps": 15})
    assert services.indicadores_turno(turno)["disponibilidad_pct"] is not None
