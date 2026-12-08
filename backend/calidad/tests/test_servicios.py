"""Pruebas de caja blanca de las reglas de negocio (Tabla 16)."""

import time

import pytest

from calidad import services
from calidad.models import (
    Alerta,
    DecisionCorrectiva,
    LoteTurno,
    RegistroFilete,
    TipoAlerta,
)

pytestmark = pytest.mark.django_db


# ----------------------------------------------------------------- turnos
def test_supervisor_abre_turno(turno, supervisor):
    assert turno.activo and turno.id_usuario == supervisor
    assert services.obtener_turno_activo() == turno


def test_operario_no_puede_abrir_turno(operario, config):
    with pytest.raises(PermissionError):
        services.abrir_turno(operario, "Turno A")


def test_no_se_permiten_dos_turnos_abiertos(turno, supervisor):
    with pytest.raises(services.ErrorNegocio):
        services.abrir_turno(supervisor, "Turno B")


@pytest.mark.parametrize("nombre", ["   ", "", "Turno C", "Turno Mañana", "turno a"])
def test_solo_se_aceptan_turno_a_y_turno_b(supervisor, config, nombre):
    with pytest.raises(services.ErrorNegocio):
        services.abrir_turno(supervisor, nombre)
    assert not LoteTurno.objects.exists()


def test_cerrar_turno_consolida_metricas(turno, supervisor, cargar_filetes):
    cargar_filetes(10, 1)
    cerrado = services.cerrar_turno(turno, supervisor)
    assert cerrado.fecha_cierre is not None
    assert cerrado.total_filetes == 10
    assert services.obtener_turno_activo() is None
    with pytest.raises(services.ErrorNegocio):
        services.cerrar_turno(cerrado, supervisor)


# ----------------------------------------------------------------- ingesta
def test_filete_conforme_se_registra(turno, payload):
    r = services.procesar_inferencia(payload())
    assert r["registrado"] is True
    turno.refresh_from_db()
    assert turno.total_filetes == 1
    assert RegistroFilete.objects.get().clase_defecto is None
    assert not Alerta.objects.exists()


def test_filete_defectuoso_emite_alerta_unitaria(turno, payload):
    services.procesar_inferencia(payload("Defectuoso", "Espina", 0.87))
    alerta = Alerta.objects.get()
    assert alerta.tipo_alerta == TipoAlerta.DEFECTO_UNITARIO
    assert alerta.umbral_disparado == pytest.approx(0.87)


def test_ingesta_es_idempotente(turno, payload):
    datos = payload()
    services.procesar_inferencia(datos)
    r = services.procesar_inferencia(datos)
    assert r == {"registrado": False, "motivo": "duplicado"}
    assert RegistroFilete.objects.count() == 1
    turno.refresh_from_db()
    assert turno.total_filetes == 1


def test_sin_turno_activo_no_se_registra(config, payload):
    r = services.procesar_inferencia(payload())
    assert r["registrado"] is False and r["motivo"] == "sin_turno_activo"


def test_filete_capturado_antes_del_cierre_se_asigna_a_su_turno(turno, supervisor, payload):
    ts = time.time() * 1000
    services.cerrar_turno(turno, supervisor)
    r = services.procesar_inferencia(payload(timestamp_captura=ts))
    assert r["registrado"] and r["id_turno"] == turno.id_turno


@pytest.mark.parametrize(
    "cambios",
    [
        {"resultado": "Malo"},
        {"confianza_yolo": 1.2},
        {"resultado": "Defectuoso", "clase_defecto": "Desconocida"},
        {"id_filete": "no-es-uuid"},
        {"timestamp_captura": None},
    ],
)
def test_payload_invalido(cambios, turno, payload):
    with pytest.raises(services.ErrorValidacion):
        services.procesar_inferencia(payload(**cambios))


def test_conforme_ignora_clase_defecto(turno, payload):
    services.procesar_inferencia(payload("Conforme", "Hematoma"))
    assert RegistroFilete.objects.get().clase_defecto is None


def test_estadisticas_por_clase(turno, payload):
    services.procesar_inferencia(payload("Defectuoso", "Hematoma"))
    services.procesar_inferencia(payload("Defectuoso", "Descoloracion"))
    services.procesar_inferencia(payload())
    stats = services.estadisticas_turno(turno)
    assert stats["total"] == 3 and stats["defectuosos"] == 2
    assert stats["por_clase"]["Hematoma"] == 1
    assert stats["por_clase"]["Descoloracion"] == 1
    assert stats["tasa_merma"] == pytest.approx(66.67)


# ----------------------------------------------------------------- merma > 2 %
def alertas_merma(turno):
    return Alerta.objects.filter(id_turno=turno, tipo_alerta=TipoAlerta.MERMA_CRITICA)


def test_merma_no_se_evalua_antes_del_minimo(turno, cargar_filetes):
    cargar_filetes(10, 5)  # 50 % pero solo 10 filetes (mínimo 20)
    assert not alertas_merma(turno).exists()


def test_merma_bajo_el_umbral_no_alerta(turno, cargar_filetes):
    cargar_filetes(100, 2)  # 2,0 % no supera el umbral (> 2 %)
    assert not alertas_merma(turno).exists()


def test_merma_sobre_el_umbral_dispara_una_sola_alerta(turno, cargar_filetes):
    cargar_filetes(100, 3)  # 3 % > 2 %
    assert alertas_merma(turno).count() == 1
    cargar_filetes(30, 5)
    assert alertas_merma(turno).count() == 1, "no se duplica mientras esté pendiente"


def test_tras_medida_correctiva_se_reevalua_por_bloques(turno, supervisor, cargar_filetes):
    cargar_filetes(50, 5)
    alerta = alertas_merma(turno).get()
    medida = services.registrar_medida_correctiva(
        supervisor, alerta, DecisionCorrectiva.NORMALIZADA, "Ajuste de cuchilla"
    )
    assert medida.alerta == alerta
    alerta.refresh_from_db()
    assert alerta.id_usuario == supervisor
    cargar_filetes(10, 0)
    assert alertas_merma(turno).count() == 1
    cargar_filetes(15, 0)  # completa 20 filetes nuevos y la merma sigue > 2 %
    assert alertas_merma(turno).count() == 2


def test_medida_correctiva_validaciones(turno, supervisor, operario, cargar_filetes, payload):
    cargar_filetes(30, 5)
    alerta = alertas_merma(turno).get()
    with pytest.raises(PermissionError):
        services.registrar_medida_correctiva(operario, alerta, "NORMALIZADA", "x")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, alerta, "NORMALIZADA", "  ")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, alerta, "OTRA", "texto")
    unitaria = Alerta.objects.filter(tipo_alerta=TipoAlerta.DEFECTO_UNITARIO).first()
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, unitaria, "NORMALIZADA", "texto")
    services.registrar_medida_correctiva(supervisor, alerta, "DETENCION", "Reproceso del lote")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, alerta, "NORMALIZADA", "otra")


# ----------------------------------------------------------------- umbrales
def test_ajuste_de_umbrales_queda_auditado(turno, supervisor):
    services.ajustar_umbrales(supervisor, 0.65, 3.0, 20)
    ajustes = Alerta.objects.filter(tipo_alerta=TipoAlerta.AJUSTE_UMBRAL)
    assert ajustes.count() == 2
    assert set(ajustes.values_list("id_usuario", flat=True)) == {supervisor.id_usuario}
    assert services.configuracion_publica()["umbral_confianza"] == 0.65


def test_operario_no_ajusta_umbrales(operario, config):
    with pytest.raises(PermissionError):
        services.ajustar_umbrales(operario, 0.6, 2.0, 20)


def test_umbral_fuera_de_rango_es_rechazado(supervisor, config):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        services.ajustar_umbrales(supervisor, 1.5, 2.0, 20)


def test_nuevo_umbral_de_merma_se_aplica(turno, supervisor, cargar_filetes):
    services.ajustar_umbrales(supervisor, 0.5, 5.0, 20)
    cargar_filetes(100, 4)  # 4 % < 5 %
    assert not alertas_merma(turno).exists()


# ----------------------------------------------------------------- motor y latencia
def test_desconexion_de_camara_genera_alerta(turno):
    services._estado_camara["camara"] = None
    services.registrar_estado_motor({"camara": "conectada", "fps": 30})
    services.registrar_estado_motor({"camara": "desconectada"})
    assert Alerta.objects.filter(tipo_alerta=TipoAlerta.FALLA_CAMARA).count() == 1


def test_registrar_latencia():
    assert services.registrar_latencia("abc", 1000.0, 1650.0) == 650.0


def test_turno_para_instante_respeta_intervalos(supervisor, config):
    t1 = services.abrir_turno(supervisor, "Turno A")
    services.cerrar_turno(t1, supervisor)
    t2 = services.abrir_turno(supervisor, "Turno B")
    assert services.turno_para_instante(t2.fecha_inicio) == t2
    assert LoteTurno.objects.count() == 2


# ----------------------------------------------------------------- cámara
@pytest.mark.parametrize(
    ("entrada", "esperada"),
    [
        ("192.168.0.10", "http://192.168.0.10:4747/video"),
        (" 192.168.0.10 ", "http://192.168.0.10:4747/video"),
        ("192.168.0.10:8080", "http://192.168.0.10:8080/video"),
        ("http://10.0.0.5:4747/mjpegfeed", "http://10.0.0.5:4747/mjpegfeed"),
        ("", ""),
    ],
)
def test_normalizar_direccion_telefono(entrada, esperada):
    assert services.normalizar_direccion_telefono(entrada) == esperada


def test_supervisor_cambia_entre_telefono_y_webcam(supervisor, config):
    services.cambiar_camara(supervisor, "telefono", "192.168.0.10")
    publica = services.configuracion_publica()
    assert publica["fuente_camara"] == "telefono"
    assert publica["telefono_url"] == "http://192.168.0.10:4747/video"
    services.cambiar_camara(supervisor, "webcam")
    publica = services.configuracion_publica()
    assert publica["fuente_camara"] == "webcam"
    assert publica["telefono_url"] == "http://192.168.0.10:4747/video", (
        "la IP se conserva para volver al iPhone"
    )
    services.cambiar_camara(supervisor, "telefono")
    assert services.configuracion_publica()["fuente_camara"] == "telefono"


def test_telefono_sin_direccion_es_rechazado(supervisor, config):
    with pytest.raises(services.ErrorNegocio):
        services.cambiar_camara(supervisor, "telefono", "")


def test_operario_tambien_cambia_la_camara(operario, config):
    services.cambiar_camara(operario, "webcam")
    assert services.configuracion_publica()["fuente_camara"] == "webcam"


def test_cuenta_deshabilitada_no_cambia_la_camara(operario, config):
    operario.activo = False
    with pytest.raises(PermissionError):
        services.cambiar_camara(operario, "webcam")


def test_camara_desconocida(supervisor, config):
    with pytest.raises(services.ErrorNegocio):
        services.cambiar_camara(supervisor, "basler")
