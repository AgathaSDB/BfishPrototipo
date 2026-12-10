"""Pruebas de la interfaz I_Ingesta_Inferencias y del buffer local en disco."""

import json

import pytest
from django.db import OperationalError

from calidad import ingesta, services
from calidad.management.commands.ingesta_tcp import _procesar
from calidad.models import RegistroFilete

pytestmark = pytest.mark.django_db


def test_token_invalido_es_rechazado(turno, payload):
    r = ingesta.ingerir({**payload(), "token": "malo", "tipo": "inferencia"})
    assert r == {"ok": False, "error": "token_invalido"}
    assert not RegistroFilete.objects.exists()


def test_inferencia_valida_devuelve_configuracion(turno, payload):
    r = ingesta.ingerir({**payload(), "token": "tok", "tipo": "inferencia"})
    assert r["ok"] and r["resultado"]["registrado"]
    assert r["config"]["umbral_confianza"] == 0.5


def test_tipo_desconocido(turno):
    assert ingesta.ingerir({"token": "tok", "tipo": "otro"})["ok"] is False


def test_mensaje_que_no_es_objeto():
    assert ingesta.ingerir([1, 2])["error"] == "mensaje_no_es_objeto"


def test_latido_del_motor(turno):
    r = ingesta.ingerir({"token": "tok", "tipo": "estado", "camara": "conectada", "fps": 29.7})
    assert r["ok"] and r["resultado"]["camara"] == "conectada"


def test_caida_de_bd_guarda_en_buffer_y_luego_sincroniza(turno, payload, monkeypatch):
    original = services.procesar_inferencia

    def bd_caida(_):
        raise OperationalError("conexión rechazada")

    monkeypatch.setattr(services, "procesar_inferencia", bd_caida)
    datos = payload("Defectuoso", "Espina o agalla", 0.8)
    r = ingesta.ingerir({**datos, "token": "tok", "tipo": "inferencia"})
    assert r == {"ok": True, "buffer": True}
    assert ingesta.pendientes_en_buffer() == 1
    assert not RegistroFilete.objects.exists()

    # Mientras la BD siga caída, el buffer se conserva.
    assert ingesta.sincronizar_buffer() == 0
    assert ingesta.pendientes_en_buffer() == 1

    monkeypatch.setattr(services, "procesar_inferencia", original)
    assert ingesta.sincronizar_buffer() == 1
    assert ingesta.pendientes_en_buffer() == 0
    assert RegistroFilete.objects.get().id_filete.hex == datos["id_filete"].replace("-", "")


def test_buffer_aparta_archivos_corruptos(turno):
    carpeta = ingesta.directorio_buffer()
    (carpeta / "1_corrupto.json").write_text("{no es json", encoding="utf-8")
    (carpeta / "2_invalido.json").write_text(json.dumps({"resultado": "x"}), encoding="utf-8")
    assert ingesta.sincronizar_buffer() == 0
    assert ingesta.pendientes_en_buffer() == 0
    assert (carpeta / "1_corrupto.corrupto").exists()
    assert (carpeta / "2_invalido.invalido").exists()


def test_protocolo_tcp_json_por_linea(turno, payload):
    linea = (json.dumps({**payload(), "token": "tok", "tipo": "inferencia"}) + "\n").encode()
    assert _procesar(linea)["ok"] is True
    assert _procesar(b"esto no es json\n") == {"ok": False, "error": "json_invalido"}


def test_endpoint_http_de_ingesta(client, turno, payload):
    url = "/api/ingesta/"
    r = client.post(url, {**payload(), "token": "tok"}, content_type="application/json")
    assert r.status_code == 200 and r.json()["ok"]
    r = client.post(url, {**payload(), "token": "x"}, content_type="application/json")
    assert r.status_code == 403
    r = client.post(url, {"token": "tok", "resultado": "?"}, content_type="application/json")
    assert r.status_code == 400
