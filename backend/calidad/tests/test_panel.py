"""Panel didáctico: estado de la línea, tarjetas de indicadores y gráficos."""

import json

import pytest
from django.urls import reverse

from calidad import services

pytestmark = pytest.mark.django_db
CLAVE = "ClaveSegura#2026"


def ingresar(client, usuario):
    assert client.login(username=usuario.username, password=CLAVE)
    return client


def tarjeta(panel, clave):
    return next(t for t in panel["tarjetas"] if t["clave"] == clave)


def test_formato_numerico_chileno():
    assert services._num(1234.5, 1) == "1.234,5"
    assert services._num(0.456, 2) == "0,46"


def test_sin_turno_la_linea_esta_detenida(config):
    panel = services.panel_turno(None)
    assert panel["estado"]["nivel"] == "neutro" and panel["tarjetas"] == []


def test_turno_recien_abierto_espera_el_primer_filete(turno):
    panel = services.panel_turno(turno)
    assert panel["estado"]["titulo"] == "Línea lista"
    assert {t["clave"] for t in panel["tarjetas"]} == {"merma", "latencia", "retiro", "disponibilidad"}
    assert tarjeta(panel, "merma")["estado"] == services.SIN_DATOS
    assert tarjeta(panel, "retiro")["valor"] == "—"


def test_linea_en_control_con_merma_baja(turno, cargar_filetes):
    cargar_filetes(100, 1)
    panel = services.panel_turno(turno)
    merma = tarjeta(panel, "merma")
    assert merma["estado"] == services.CUMPLE and merma["valor"] == "1,0"
    assert "De cada 100 filetes" in merma["explicacion"]
    assert "1 ÷ 100" in merma["formula"]
    assert panel["estado"]["titulo"] == "Línea en control"
    assert merma["marca"] == 50 and merma["barra"] == 25.0


def test_merma_cerca_del_limite(turno, cargar_filetes):
    cargar_filetes(55, 1)  # 1,82 %: sobre el 75 % del umbral de 2 %
    panel = services.panel_turno(turno)
    assert tarjeta(panel, "merma")["estado"] == services.EN_RIESGO
    assert panel["estado"]["nivel"] == "aviso"


def test_merma_critica_pone_la_linea_en_rojo(turno, cargar_filetes):
    cargar_filetes(20, 2)
    panel = services.panel_turno(turno)
    assert tarjeta(panel, "merma")["estado"] == services.NO_CUMPLE
    assert panel["estado"]["nivel"] == "alerta" and panel["estado"]["titulo"] == "Merma crítica"


def test_pocas_piezas_sobre_el_umbral_quedan_en_observacion(turno, cargar_filetes):
    cargar_filetes(5, 1)
    merma = tarjeta(services.panel_turno(turno), "merma")
    assert merma["estado"] == services.EN_RIESGO
    assert "desde los 20 filetes (van 5)" in merma["explicacion"]
    assert services.panel_turno(turno)["estado"]["titulo"] == "Merma en observación"


@pytest.mark.parametrize(
    ("p95", "estado"),
    [(None, "sin_datos"), (400, "cumple"), (1500, "riesgo"), (2500, "no_cumple")],
)
def test_tarjeta_de_latencia(p95, estado):
    t = services.tarjeta_latencia({"latencia_p95_ms": p95, "mediciones_latencia": 3})
    assert t["estado"] == estado
    if p95 == 400:
        assert t["valor"] == "0,40" and "2,6 s de los 3 s" in t["explicacion"]


@pytest.mark.parametrize(
    ("tasa", "reaccion", "estado"),
    [(100.0, 1.2, "cumple"), (100.0, 3.0, "riesgo"), (75.0, 1.0, "riesgo"), (50.0, 1.0, "no_cumple")],
)
def test_tarjeta_de_retiro(tasa, reaccion, estado):
    ind = {
        "defectuosos": 4,
        "retirados": int(tasa / 25),
        "tasa_retiro": tasa,
        "reaccion_promedio_s": reaccion,
    }
    t = services.tarjeta_retiro(ind)
    assert t["estado"] == estado
    assert "de 4 piezas defectuosas" in t["explicacion"]


@pytest.mark.parametrize(
    ("pct", "estado"), [(None, "sin_datos"), (99.0, "cumple"), (96.0, "riesgo"), (80.0, "no_cumple")]
)
def test_tarjeta_de_disponibilidad(pct, estado):
    t = services.tarjeta_disponibilidad({"disponibilidad_pct": pct, "fallas_camara": 1})
    assert t["estado"] == estado
    assert 0 <= t["barra"] <= 100


def test_defectos_ordenados_de_mayor_a_menor():
    filas = services.defectos_por_tipo(
        {"Hematoma": 1, "Espina o agalla": 4, "Anomalía de corte": 0, "Descoloración": 2}
    )
    assert [f["etiqueta"] for f in filas] == [
        "Espina o agalla",
        "Descoloración",
        "Hematoma",
        "Anomalía de corte",
    ]
    assert filas[0]["ancho"] == 100.0 and filas[-1]["ancho"] == 0.0


def test_serie_de_merma_acumulada(turno, cargar_filetes):
    assert services.serie_merma(turno) == []
    cargar_filetes(10, 2)
    serie = services.serie_merma(turno, puntos=5)
    assert serie[-1]["n"] == 10 and serie[-1]["tasa"] == 20.0
    assert len(serie) <= 6 and all("hora" in p for p in serie)


def test_metricas_del_modelo(settings, tmp_path):
    settings.BFISH = {**settings.BFISH, "METRICAS_MODELO": tmp_path / "metricas.json"}
    assert services.metricas_modelo() is None
    (tmp_path / "metricas.json").write_text(
        json.dumps(
            {"mAP50": 0.7124, "recall": 0.6667, "precision": 0.69, "inferencia_ms_p95": 25.6, "imagenes": 142}
        ),
        encoding="utf-8",
    )
    m = services.metricas_modelo()
    assert m["map50"] == 71.2 and m["recall"] == 66.7 and m["imagenes"] == 142


def test_eventos_llevan_el_panel(turno, payload, monkeypatch):
    eventos = []
    monkeypatch.setattr(services, "notificar_al_confirmar", eventos.append)
    services.procesar_inferencia(payload("Defectuoso", "Espina o agalla", 0.9))
    evento = next(e for e in eventos if e["evento"] == "defecto")
    assert tarjeta(evento["panel"], "merma")["valor"] == "100,0"


def test_dashboard_muestra_estado_e_indicadores(client, operario, turno, cargar_filetes):
    cargar_filetes(10, 0)
    html = ingresar(client, operario).get(reverse("dashboard")).content.decode()
    assert "Línea en control" in html
    assert "Indicadores del turno" in html and "¿Cómo se calcula?" in html
    assert "Defectos por tipo" in html


def test_trazabilidad_y_reportes_con_graficos(client, supervisor, turno, cargar_filetes, settings, tmp_path):
    settings.BFISH = {**settings.BFISH, "METRICAS_MODELO": tmp_path / "no-existe.json"}
    cargar_filetes(10, 1)
    ingresar(client, supervisor)
    html = client.get(reverse("detalle_turno", args=[turno.id_turno])).content.decode()
    assert "Evolución de la merma" in html and 'id="datos-serie"' in html
    html = client.get(reverse("reportes")).content.decode()
    assert "Merma por turno" in html and 'id="datos-turnos"' in html
    assert "EVALUAR_MODELO.cmd" in html, "sin evaluación, se indica cómo medir el modelo"
