"""Los comandos del plan de pruebas (CP-02, CP-03 e integridad) funcionan sobre una base de prueba."""

import json
import re
from io import StringIO

import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db(transaction=True)


def test_prueba_cp02_genera_evidencia_y_cumple(config, tmp_path):
    call_command("prueba_cp02", salida=str(tmp_path), stdout=StringIO())
    resultado = json.loads((tmp_path / "escenario_rbac.json").read_text(encoding="utf-8"))
    assert resultado["operario"]["http"] == 403 and resultado["operario"]["sin_cambio"]
    assert resultado["supervisor"]["persistido"] and resultado["auditoria_bd"]["filas_supervisor"] == 1
    assert resultado["cumple"] is True
    texto = (tmp_path / "escenario_rbac.txt").read_text(encoding="utf-8")
    assert "FROM auditoria_cambio" in texto and "Configuracion_Umbral | " in texto


def test_prueba_cp03_detecta_la_alerta_y_el_evento_ws(config, tmp_path):
    call_command("prueba_cp03", salida=str(tmp_path), registros=30, defectuosos=3, stdout=StringIO())
    resumen = json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))
    # Con 27 conformes y 3 defectuosos al final, la tasa supera 2 % en el registro 28 (1/28 = 3,6 %).
    assert resumen["lotes_con_alerta"] == 1 and resumen["registro_alerta_por_lote"] == [28]
    assert resumen["lotes_con_evento_ws"] == 1
    assert (tmp_path / "tiempos_escritura.csv").read_text(encoding="utf-8").count("\n") == 31
    # SQLite devuelve el umbral NUMERIC 2.00 como 2; PostgreSQL como 2.00 (BUG-03).
    texto = (tmp_path / "alerta_merma.txt").read_text(encoding="utf-8")
    fila = re.search(r"\| Merma \| ([\d.]+) \| ([\d.]+) \| Activa \|", texto)
    assert fila and float(fila.group(1)) == 3.57 and float(fila.group(2)) == 2.0


def test_prueba_cp03_por_lotes(config, tmp_path):
    call_command("prueba_cp03", salida=str(tmp_path), registros=25, defectuosos=1, lotes=2, stdout=StringIO())
    resumen = json.loads((tmp_path / "resumen_lotes.json").read_text(encoding="utf-8"))
    assert resumen["lotes"] == 2 and resumen["registros_totales"] == 50
    assert resumen["lotes_con_alerta"] == 2


def test_prueba_integridad_sin_huerfanos(turno, cargar_filetes, tmp_path):
    cargar_filetes(5, 1)
    call_command("prueba_integridad", salida=str(tmp_path), stdout=StringIO())
    texto = (tmp_path / "integridad_referencial.txt").read_text(encoding="utf-8")
    assert "Total de registros huérfanos: 0" in texto
    assert "registro_filete.id_turno -> lote_turno" in texto


def test_preparar_demo_no_duplica_datos():
    from calidad.models import LoteTurno, Usuario

    salida = StringIO()
    call_command("preparar_demo", turnos=2, stdout=salida)
    call_command("preparar_demo", turnos=2, stdout=StringIO())
    assert Usuario.objects.count() == 3 and LoteTurno.objects.count() == 2
    texto = salida.getvalue()
    assert "Motor de base de datos:" in texto and "auditoria_cambio: 1 filas" in texto


def test_preparar_cp06_abre_el_turno_de_estres(config):
    from calidad.models import LoteTurno, Usuario

    salida = StringIO()
    call_command("preparar_cp06", stdout=salida)
    call_command("preparar_cp06", stdout=StringIO())  # repetible: cierra el turno anterior
    turno = LoteTurno.objects.activos().get()
    assert turno.codigo_lote == "CP06-ESTRES" and LoteTurno.objects.count() == 2
    assert Usuario.objects.filter(username__startswith="cp06_").count() == 5
    assert Usuario.objects.get(username="cp06_op1").check_password("PruebaCP06#2026")
