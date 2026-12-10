"""Pruebas de caja blanca de las reglas de negocio (Tabla 16)."""

import time
from decimal import Decimal

import pytest

from calidad import services
from calidad.models import (
    AccionAuditoria,
    Alerta,
    AuditoriaCambio,
    ConfiguracionUmbral,
    DisponibilidadTurno,
    EntidadAuditada,
    EstadoAlerta,
    EstadoTurno,
    LoteTurno,
    RegistroFilete,
    ResultadoMedida,
    TipoAlerta,
)

pytestmark = pytest.mark.django_db


# ----------------------------------------------------------------- turnos
def test_supervisor_abre_turno(turno, supervisor, config):
    assert turno.activo and turno.id_usuario == supervisor
    assert turno.estado == EstadoTurno.ABIERTO and turno.codigo_lote == "L20261210-A"
    assert turno.id_config == config, "el turno guarda los umbrales vigentes al abrirse"
    assert services.obtener_turno_activo() == turno
    fila = AuditoriaCambio.objects.get(entidad_afectada=EntidadAuditada.LOTE_TURNO)
    assert fila.accion == AccionAuditoria.CREAR and fila.id_registro == str(turno.id_turno)
    assert fila.valor_anterior is None and fila.valor_nuevo["codigo_lote"] == "L20261210-A"


def test_primera_apertura_crea_la_configuracion_vigente(supervisor):
    turno = services.abrir_turno(supervisor, "Turno A", "L1")
    assert turno.id_config.vigente and turno.id_config.umbral_merma_pct == Decimal("2.00")
    assert turno.id_config.id_usuario == supervisor


def test_operario_no_puede_abrir_turno(operario, config):
    with pytest.raises(PermissionError):
        services.abrir_turno(operario, "Turno A", "L1")


def test_no_se_permiten_dos_turnos_abiertos(turno, supervisor):
    with pytest.raises(services.ErrorNegocio):
        services.abrir_turno(supervisor, "Turno B", "L2")


@pytest.mark.parametrize("nombre", ["   ", "", "Turno C", "Turno Mañana", "turno a"])
def test_solo_se_aceptan_turno_a_y_turno_b(supervisor, config, nombre):
    with pytest.raises(services.ErrorNegocio):
        services.abrir_turno(supervisor, nombre, "L1")
    assert not LoteTurno.objects.exists()


@pytest.mark.parametrize("codigo", ["", "   ", "LOTE CON ESPACIOS", "L" * 21])
def test_codigo_de_lote_obligatorio_y_valido(supervisor, config, codigo):
    with pytest.raises(services.ErrorNegocio):
        services.abrir_turno(supervisor, "Turno A", codigo)
    assert not LoteTurno.objects.exists()


def test_cerrar_turno_consolida_metricas(turno, supervisor, cargar_filetes):
    cargar_filetes(10, 1)
    cerrado = services.cerrar_turno(turno, supervisor, "12,5")
    assert cerrado.fecha_cierre is not None and cerrado.estado == EstadoTurno.CERRADO
    assert cerrado.total_filetes == 10, "atributo derivado: COUNT sobre Registro_Filete"
    assert cerrado.merma_balanza_kg == Decimal("12.50")
    assert services.obtener_turno_activo() is None
    assert not cerrado.alertas.exclude(estado=EstadoAlerta.CERRADA).exists()
    cierre = AuditoriaCambio.objects.get(
        entidad_afectada=EntidadAuditada.LOTE_TURNO, accion=AccionAuditoria.MODIFICAR
    )
    assert cierre.valor_anterior["estado"] == "Abierto" and cierre.valor_nuevo["estado"] == "Cerrado"
    with pytest.raises(services.ErrorNegocio):
        services.cerrar_turno(cerrado, supervisor)


def test_merma_de_balanza_se_registra_despues_del_cierre(turno, supervisor):
    services.cerrar_turno(turno, supervisor)
    services.registrar_merma_balanza(turno, supervisor, Decimal("8.25"))
    turno.refresh_from_db()
    assert turno.merma_balanza_kg == Decimal("8.25")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_merma_balanza(turno, supervisor, "-1")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_merma_balanza(turno, supervisor, "abc")


# ----------------------------------------------------------------- ingesta
def test_filete_conforme_se_registra(turno, payload):
    r = services.procesar_inferencia(payload(id_track=41))
    assert r["registrado"] is True
    assert turno.total_filetes == 1
    filete = RegistroFilete.objects.get()
    assert filete.clase_defecto is None and filete.id_track == 41
    assert filete.confianza_yolo == Decimal("0.930")
    assert not Alerta.objects.exists()


def test_filete_defectuoso_emite_alerta_de_defecto(turno, payload):
    services.procesar_inferencia(payload("Defectuoso", "Espina o agalla", 0.87))
    alerta = Alerta.objects.get()
    assert alerta.tipo_alerta == TipoAlerta.DEFECTO and alerta.estado == EstadoAlerta.ACTIVA
    assert alerta.id_filete == RegistroFilete.objects.get()
    assert alerta.valor_detectado == Decimal("87.00"), "confianza de la detección en %"
    assert alerta.umbral_disparado == Decimal("50.00"), "umbral de confianza vigente en %"


def test_ingesta_es_idempotente(turno, payload):
    datos = payload()
    services.procesar_inferencia(datos)
    r = services.procesar_inferencia(datos)
    assert r == {"registrado": False, "motivo": "duplicado"}
    assert RegistroFilete.objects.count() == 1
    assert turno.total_filetes == 1


def test_misma_pieza_no_se_cuenta_dos_veces_en_el_turno(turno, payload):
    services.procesar_inferencia(payload(id_track=5))
    r = services.procesar_inferencia(payload(id_track=5))
    assert r == {"registrado": False, "motivo": "id_track_duplicado"}
    assert turno.total_filetes == 1


def test_motor_anterior_con_track_id_sigue_funcionando(turno, payload):
    datos = payload()
    datos["track_id"] = datos.pop("id_track")
    assert services.procesar_inferencia(datos)["registrado"]


def test_sin_id_track_se_rechaza(turno, payload):
    datos = payload()
    del datos["id_track"]
    with pytest.raises(services.ErrorValidacion):
        services.procesar_inferencia(datos)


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
        {"id_track": -1},
        {"id_track": "abc"},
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
    services.procesar_inferencia(payload("Defectuoso", "Descoloración"))
    services.procesar_inferencia(payload())
    stats = services.estadisticas_turno(turno)
    assert stats["total"] == 3 and stats["defectuosos"] == 2
    assert stats["por_clase"]["Hematoma"] == 1
    assert stats["por_clase"]["Descoloración"] == 1
    assert stats["tasa_merma"] == pytest.approx(66.67)


# ----------------------------------------------------------------- merma > 2 %
def alertas_merma(turno):
    return Alerta.objects.filter(id_turno=turno, tipo_alerta=TipoAlerta.MERMA)


def test_merma_no_se_evalua_antes_del_minimo(turno, cargar_filetes):
    cargar_filetes(10, 5)  # 50 % pero solo 10 filetes (mínimo 20)
    assert not alertas_merma(turno).exists()


def test_merma_bajo_el_umbral_no_alerta(turno, cargar_filetes):
    cargar_filetes(100, 2)  # 2,0 % no supera el umbral (> 2 %)
    assert not alertas_merma(turno).exists()


def test_merma_sobre_el_umbral_dispara_una_sola_alerta(turno, cargar_filetes):
    cargar_filetes(100, 3)  # 3 % > 2 %
    alerta = alertas_merma(turno).get()
    assert alerta.id_filete is None, "la alerta de merma se calcula sobre el turno completo"
    # Se emite en el registro 99: 2 defectuosos de 99 = 2,02 % > 2 %.
    assert alerta.valor_detectado == Decimal("2.02") and alerta.umbral_disparado == Decimal("2.00")
    cargar_filetes(30, 5)
    assert alertas_merma(turno).count() == 1, "no se duplica mientras esté pendiente"


def test_tras_medida_correctiva_se_reevalua_por_bloques(turno, supervisor, cargar_filetes):
    cargar_filetes(50, 5)
    alerta = alertas_merma(turno).get()
    medida = services.registrar_medida_correctiva(
        supervisor, alerta, "Cuchilla desafilada", "Ajuste de cuchilla", ResultadoMedida.NORMALIZADA
    )
    assert medida.id_alerta == alerta and medida.id_usuario == supervisor
    alerta.refresh_from_db()
    assert alerta.estado == EstadoAlerta.ATENDIDA
    fila = AuditoriaCambio.objects.get(entidad_afectada=EntidadAuditada.MEDIDA_CORRECTIVA)
    assert fila.id_registro == str(medida.id_medida) and fila.valor_nuevo["resultado"] == "Normalizada"
    cargar_filetes(10, 0)
    assert alertas_merma(turno).count() == 1
    cargar_filetes(15, 0)  # completa 20 filetes nuevos y la merma sigue > 2 %
    assert alertas_merma(turno).count() == 2


def test_medida_correctiva_validaciones(turno, supervisor, operario, cargar_filetes, payload):
    cargar_filetes(30, 5)
    alerta = alertas_merma(turno).get()
    with pytest.raises(PermissionError):
        services.registrar_medida_correctiva(operario, alerta, "c", "x", "Normalizada")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, alerta, "causa", "  ", "Normalizada")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, alerta, "", "acción", "Normalizada")
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, alerta, "causa", "texto", "OTRA")
    unitaria = Alerta.objects.filter(tipo_alerta=TipoAlerta.DEFECTO).first()
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, unitaria, "causa", "texto", "Normalizada")
    services.registrar_medida_correctiva(
        supervisor, alerta, "Falla de la fileteadora", "Reproceso del lote", "Línea detenida"
    )
    with pytest.raises(services.ErrorNegocio):
        services.registrar_medida_correctiva(supervisor, alerta, "causa", "otra", "Normalizada")


# ----------------------------------------------------------------- umbrales
def test_ajuste_de_umbrales_queda_auditado(turno, supervisor, config):
    nueva = services.ajustar_umbrales(supervisor, 0.65, 3.0, 20)
    assert nueva.id_config != config.id_config and nueva.vigente
    turno.refresh_from_db()
    assert turno.id_config == config, "el turno abierto conserva la configuración con que se abrió"
    fila = AuditoriaCambio.objects.filter(entidad_afectada=EntidadAuditada.CONFIGURACION_UMBRAL).latest(
        "id_auditoria"
    )
    assert fila.id_usuario == supervisor and fila.accion == AccionAuditoria.MODIFICAR
    assert fila.id_registro == str(nueva.id_config)
    assert fila.valor_anterior == {
        "id_config": config.id_config,
        "umbral_confianza": 0.5,
        "umbral_merma_pct": 2.0,
    }
    assert fila.valor_nuevo == {
        "id_config": nueva.id_config,
        "umbral_confianza": 0.65,
        "umbral_merma_pct": 3.0,
    }
    assert services.configuracion_publica()["umbral_confianza"] == 0.65


def test_ajuste_sin_cambios_no_crea_configuracion(supervisor, config):
    services.ajustar_umbrales(supervisor, "0.500", "2.00", 25)
    assert ConfiguracionUmbral.objects.count() == 1
    assert services.configuracion_publica()["min_filetes_merma"] == 25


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
def test_desconexion_de_camara_se_cuenta_en_el_turno(turno):
    services._estado_camara["camara"] = None
    services.registrar_estado_motor({"camara": "conectada", "fps": 30})
    services.registrar_estado_motor({"camara": "desconectada"})
    assert DisponibilidadTurno.objects.get(turno=turno).desconexiones_camara == 1
    assert services.indicadores_turno(turno)["fallas_camara"] == 1
    assert not Alerta.objects.exists(), "Alerta solo registra defectos y merma (Anexo 8)"


def test_registrar_latencia():
    assert services.registrar_latencia("abc", 1000.0, 1650.0) == 650.0


def test_turno_para_instante_respeta_intervalos(supervisor, config):
    t1 = services.abrir_turno(supervisor, "Turno A", "L1")
    services.cerrar_turno(t1, supervisor)
    t2 = services.abrir_turno(supervisor, "Turno B", "L2")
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
