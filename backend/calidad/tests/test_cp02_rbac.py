"""CP-02 reproducible: el Operario no puede ajustar umbrales (403) y el
Supervisor sí, con registro de usuario y marca de tiempo.

En el prototipo el registro de auditoría es la fila de `alerta` tipo
"Ajuste de Umbral" (id_usuario, timestamp_alerta) más la línea AJUSTE_UMBRAL
de la bitácora con el valor anterior y el nuevo (no existe Auditoria_Cambio).
"""

import logging

import pytest
from django.urls import reverse

from calidad.models import Alerta, ConfiguracionSistema, TipoAlerta

pytestmark = pytest.mark.django_db
CLAVE = "ClaveSegura#2026"
CAMBIO = {"umbral_confianza": 0.61, "umbral_merma": 2.5, "min_filetes_merma": 20}


def ingresar(client, usuario):
    assert client.login(username=usuario.username, password=CLAVE)
    return client


def test_cp02_operario_recibe_403_y_no_cambia_umbrales(client, operario, turno):
    antes = ConfiguracionSistema.actual()
    r = ingresar(client, operario).post(reverse("umbrales"), CAMBIO)
    assert r.status_code == 403
    despues = ConfiguracionSistema.actual()
    assert (despues.umbral_confianza, despues.umbral_merma) == (antes.umbral_confianza, antes.umbral_merma)
    assert not Alerta.objects.filter(tipo_alerta=TipoAlerta.AJUSTE_UMBRAL, id_usuario=operario).exists()


def test_cp02_operario_tampoco_ve_la_pagina_de_umbrales(client, operario):
    assert ingresar(client, operario).get(reverse("umbrales")).status_code == 403


def test_cp02_supervisor_ajusta_umbrales_con_registro_auditable(client, supervisor, turno, caplog):
    with caplog.at_level(logging.INFO, logger="bfish.auditoria"):
        r = ingresar(client, supervisor).post(reverse("umbrales"), CAMBIO)
    assert r.status_code == 302
    config = ConfiguracionSistema.actual()
    assert (config.umbral_confianza, config.umbral_merma) == (0.61, 2.5)
    assert config.actualizado_por == supervisor
    registros = Alerta.objects.filter(tipo_alerta=TipoAlerta.AJUSTE_UMBRAL, id_usuario=supervisor)
    assert registros.count() == 2, "uno por umbral modificado (sensibilidad y descarte)"
    assert all(a.timestamp_alerta is not None for a in registros)
    mensajes = [m for m in caplog.messages if m.startswith("AJUSTE_UMBRAL")]
    assert any("campo=umbral_confianza anterior=0.5 nuevo=0.61" in m for m in mensajes)
    assert any(f"usuario={supervisor.id_usuario}" in m for m in mensajes)


def test_cp02_sin_sesion_redirige_al_login(client):
    r = client.post(reverse("umbrales"), CAMBIO)
    assert r.status_code == 302 and reverse("login") in r["Location"]
