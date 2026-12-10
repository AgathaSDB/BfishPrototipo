"""CP-02 reproducible: el Operario no puede ajustar umbrales (403) y el
Supervisor sí, con registro en Auditoria_Cambio (usuario, valor anterior,
valor nuevo y fecha_hora) y copia en la bitácora de archivo.
"""

import logging
from decimal import Decimal

import pytest
from django.urls import reverse

from calidad import services
from calidad.models import AccionAuditoria, AuditoriaCambio, ConfiguracionUmbral, EntidadAuditada

pytestmark = pytest.mark.django_db
CLAVE = "ClaveSegura#2026"
CAMBIO = {"umbral_confianza": 0.61, "umbral_merma_pct": 2.5, "min_filetes_merma": 20}


def ingresar(client, usuario):
    assert client.login(username=usuario.username, password=CLAVE)
    return client


def cambios_de_umbral(usuario=None):
    qs = AuditoriaCambio.objects.filter(entidad_afectada=EntidadAuditada.CONFIGURACION_UMBRAL)
    return qs.filter(id_usuario=usuario) if usuario else qs


def test_cp02_operario_recibe_403_y_no_cambia_umbrales(client, operario, turno, config):
    r = ingresar(client, operario).post(reverse("umbrales"), CAMBIO)
    assert r.status_code == 403
    vigente = services.config_vigente()
    assert vigente.id_config == config.id_config
    assert (vigente.umbral_confianza, vigente.umbral_merma_pct) == (Decimal("0.500"), Decimal("2.00"))
    assert ConfiguracionUmbral.objects.count() == 1
    assert not cambios_de_umbral(operario).exists()


def test_cp02_operario_tampoco_ve_la_pagina_de_umbrales(client, operario):
    assert ingresar(client, operario).get(reverse("umbrales")).status_code == 403


def test_cp02_supervisor_ajusta_umbrales_con_registro_auditable(client, supervisor, turno, config, caplog):
    with caplog.at_level(logging.INFO, logger="bfish.auditoria"):
        r = ingresar(client, supervisor).post(reverse("umbrales"), CAMBIO)
    assert r.status_code == 302
    vigente = services.config_vigente()
    assert (vigente.umbral_confianza, vigente.umbral_merma_pct) == (Decimal("0.610"), Decimal("2.50"))
    assert vigente.id_usuario == supervisor and vigente.id_config != config.id_config
    fila = cambios_de_umbral(supervisor).get(accion=AccionAuditoria.MODIFICAR)
    assert fila.id_registro == str(vigente.id_config) and fila.fecha_hora is not None
    assert fila.valor_anterior == {
        "id_config": config.id_config,
        "umbral_confianza": 0.5,
        "umbral_merma_pct": 2.0,
    }
    assert fila.valor_nuevo == {
        "id_config": vigente.id_config,
        "umbral_confianza": 0.61,
        "umbral_merma_pct": 2.5,
    }
    mensajes = [m for m in caplog.messages if m.startswith("AUDITORIA")]
    assert any(
        "entidad=Configuracion_Umbral" in m and f"usuario={supervisor.id_usuario}" in m for m in mensajes
    )


def test_cp02_la_pagina_muestra_el_historial(client, supervisor, config):
    services.ajustar_umbrales(supervisor, 0.61, 2.5, 20)
    r = ingresar(client, supervisor).get(reverse("umbrales"))
    assert r.status_code == 200
    historial = list(r.context["historial"])
    assert historial[0].accion == AccionAuditoria.MODIFICAR and historial[-1].accion == AccionAuditoria.CREAR


def test_cp02_sin_sesion_redirige_al_login(client):
    r = client.post(reverse("umbrales"), CAMBIO)
    assert r.status_code == 302 and reverse("login") in r["Location"]
