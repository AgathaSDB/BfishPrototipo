"""El esquema replica el diccionario de datos del Anexo 8 (Tabla A7)."""

import importlib
import uuid
from decimal import Decimal

import pytest
from django.apps import apps as django_apps
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.utils import timezone

from calidad import services
from calidad.models import (
    Alerta,
    AuditoriaCambio,
    ConfiguracionUmbral,
    LoteTurno,
    MedidaCorrectiva,
    NombreRol,
    ParametroOperacion,
    RegistroFilete,
    Rol,
    Usuario,
)

# Tabla A7: entidad -> (tabla, columnas). El atributo derivado /total_filetes no se almacena.
DICCIONARIO = {
    Rol: ("rol", {"id_rol", "nombre_rol", "descripcion"}),
    Usuario: (
        "usuario",
        {"id_usuario", "id_rol", "username", "nombre_completo", "password_hash", "activo", "fecha_creacion"},
    ),
    ConfiguracionUmbral: (
        "configuracion_umbral",
        {"id_config", "id_usuario", "umbral_confianza", "umbral_merma_pct", "vigente_desde", "vigente"},
    ),
    LoteTurno: (
        "lote_turno",
        {
            "id_turno",
            "id_usuario",
            "id_config",
            "codigo_lote",
            "nombre_turno",
            "fecha_inicio",
            "fecha_cierre",
            "estado",
            "merma_balanza_kg",
        },
    ),
    RegistroFilete: (
        "registro_filete",
        {
            "id_filete",
            "id_turno",
            "id_track",
            "timestamp_captura",
            "resultado",
            "clase_defecto",
            "confianza_yolo",
        },
    ),
    Alerta: (
        "alerta",
        {
            "id_alerta",
            "id_turno",
            "id_filete",
            "tipo_alerta",
            "valor_detectado",
            "umbral_disparado",
            "estado",
            "timestamp_alerta",
        },
    ),
    MedidaCorrectiva: (
        "medida_correctiva",
        {"id_medida", "id_alerta", "id_usuario", "causa", "accion_aplicada", "resultado", "fecha_registro"},
    ),
    AuditoriaCambio: (
        "auditoria_cambio",
        {
            "id_auditoria",
            "id_usuario",
            "entidad_afectada",
            "id_registro",
            "accion",
            "valor_anterior",
            "valor_nuevo",
            "fecha_hora",
        },
    ),
}


def test_ocho_entidades_con_los_atributos_del_anexo_8():
    total = 0
    for modelo, (tabla, columnas) in DICCIONARIO.items():
        assert modelo._meta.db_table == tabla
        assert {f.column for f in modelo._meta.concrete_fields} == columnas, tabla
        total += len(columnas)
    # 56 atributos del Anexo 8: 55 almacenados más el derivado /total_filetes.
    assert total + 1 == 56
    assert isinstance(LoteTurno.total_filetes, property)


def test_tipos_y_longitudes_principales():
    campo = RegistroFilete._meta.get_field
    assert campo("confianza_yolo").max_digits == 4 and campo("confianza_yolo").decimal_places == 3
    assert campo("resultado").max_length == 12
    assert Usuario._meta.get_field("username").max_length == 30
    assert Usuario._meta.get_field("nombre_completo").max_length == 80
    assert Alerta._meta.get_field("valor_detectado").max_digits == 5
    assert LoteTurno._meta.get_field("codigo_lote").max_length == 20
    assert LoteTurno._meta.get_field("merma_balanza_kg").max_digits == 8
    assert MedidaCorrectiva._meta.get_field("id_alerta").unique


@pytest.mark.django_db
def test_migracion_carga_los_tres_roles():
    migracion = importlib.import_module("calidad.migrations.0002_roles_y_auditoria_inmutable")
    migracion.cargar_roles(django_apps, None)
    migracion.cargar_roles(django_apps, None)  # idempotente
    roles = dict(Rol.objects.values_list("nombre_rol", "descripcion"))
    assert set(roles) == set(NombreRol.values)
    assert all(roles.values())


@pytest.mark.django_db
def test_password_se_guarda_con_pbkdf2(operario):
    assert operario.password.startswith("pbkdf2_sha256$")
    assert operario.check_password("ClaveSegura#2026")


@pytest.mark.django_db
def test_herencia_de_roles(operario, supervisor, administrador):
    assert not operario.es_supervisor and not operario.es_administrador
    assert supervisor.es_supervisor and not supervisor.es_administrador
    assert administrador.es_supervisor and administrador.es_administrador
    assert administrador.is_staff and not supervisor.is_staff
    assert supervisor.id_rol.nombre_rol == "Supervisor de Calidad"


@pytest.mark.django_db
def test_cuenta_desactivada_pierde_privilegios(administrador):
    administrador.activo = False
    assert not administrador.is_active
    assert not administrador.tiene_rol_minimo(NombreRol.OPERARIO)


@pytest.mark.django_db
def test_username_en_minusculas_y_sin_espacios(operario):
    operario.username = "Juan Perez"
    with pytest.raises(ValidationError):
        operario.full_clean()


def _filete(turno, **extra):
    datos = {
        "id_filete": uuid.uuid4(),
        "id_turno": turno,
        "id_track": 1,
        "timestamp_captura": timezone.now(),
        "resultado": "Conforme",
        "confianza_yolo": Decimal("0.9"),
    }
    datos.update(extra)
    return RegistroFilete.objects.create(**datos)


@pytest.mark.django_db
def test_constraint_clase_defecto_coherente(turno):
    with pytest.raises(IntegrityError), transaction.atomic():
        _filete(turno, clase_defecto="Hematoma")


@pytest.mark.django_db
def test_constraint_rango_confianza(turno):
    with pytest.raises(IntegrityError), transaction.atomic():
        _filete(turno, confianza_yolo=Decimal("1.5"))


@pytest.mark.django_db
def test_id_track_unico_dentro_del_turno(turno):
    _filete(turno, id_track=7)
    with pytest.raises(IntegrityError), transaction.atomic():
        _filete(turno, id_track=7)


@pytest.mark.django_db
def test_alerta_de_merma_no_apunta_a_un_filete(turno):
    filete = _filete(turno, id_track=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Alerta.objects.create(
            id_turno=turno,
            id_filete=filete,
            tipo_alerta="Merma",
            valor_detectado=Decimal("3"),
            umbral_disparado=Decimal("2"),
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Alerta.objects.create(
            id_turno=turno,
            tipo_alerta="Defecto",
            valor_detectado=Decimal("90"),
            umbral_disparado=Decimal("50"),
        )


@pytest.mark.django_db
def test_un_solo_turno_abierto_y_estado_coherente(turno, supervisor):
    with pytest.raises(IntegrityError), transaction.atomic():
        LoteTurno.objects.create(
            id_usuario=supervisor, id_config=turno.id_config, codigo_lote="L2", nombre_turno="Turno B"
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        LoteTurno.objects.filter(pk=turno.pk).update(estado="Cerrado")


@pytest.mark.django_db
def test_una_sola_configuracion_vigente(config, supervisor):
    nueva = services.nueva_config(supervisor, "0.6", "2.5")
    config.refresh_from_db()
    assert not config.vigente and nueva.vigente
    assert ConfiguracionUmbral.objects.filter(vigente=True).count() == 1
    with pytest.raises(IntegrityError), transaction.atomic():
        ConfiguracionUmbral.objects.filter(pk=config.pk).update(vigente=True)


@pytest.mark.django_db
def test_auditoria_solo_admite_inserciones(config):
    fila = AuditoriaCambio.objects.first()
    with pytest.raises(ValidationError):
        fila.save()
    with pytest.raises(ValidationError):
        fila.delete()
    if connection.vendor != "postgresql":
        return  # los disparadores existen solo en PostgreSQL (BUG-02)
    # También por SQL directo (disparadores de la migración 0002).
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("UPDATE auditoria_cambio SET accion = 'Modificar'")
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("DELETE FROM auditoria_cambio")
    assert AuditoriaCambio.objects.count() == 1


@pytest.mark.django_db
def test_parametros_de_operacion_son_registro_unico():
    a = ParametroOperacion.actual()
    b = ParametroOperacion()
    b.save()
    assert ParametroOperacion.objects.count() == 1
    assert a.pk == b.pk == 1


@pytest.mark.django_db
def test_verificar_esquema_detecta_la_base_anterior(monkeypatch):
    from io import StringIO

    from django.core.management import call_command

    salida = StringIO()
    call_command("verificar_esquema", stdout=salida)
    assert "Esquema al día" in salida.getvalue()
    # Base creada antes del 10-12-2026: usuario_roles y sin auditoria_cambio.
    monkeypatch.setattr(
        connection.introspection, "table_names", lambda *a, **k: ["usuario_roles", "lote_turno"]
    )
    with pytest.raises(SystemExit) as salida_error:
        call_command("verificar_esquema", stdout=StringIO(), stderr=StringIO())
    assert salida_error.value.code == 3
