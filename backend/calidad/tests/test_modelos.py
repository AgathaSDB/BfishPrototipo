import uuid

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from calidad.models import (
    Alerta,
    ConfiguracionSistema,
    LoteTurno,
    RegistroFilete,
    Rol,
    UsuarioRoles,
)


def test_tablas_respetan_el_diccionario_de_datos():
    assert UsuarioRoles._meta.db_table == "usuario_roles"
    assert LoteTurno._meta.db_table == "lote_turno"
    assert RegistroFilete._meta.db_table == "registro_filete"
    campos_usuario = {f.column for f in UsuarioRoles._meta.concrete_fields}
    assert campos_usuario == {"id_usuario", "username", "password_hash", "rol", "fecha_creacion", "activo"}
    campos_filete = {f.column for f in RegistroFilete._meta.concrete_fields}
    assert campos_filete == {
        "id_filete",
        "id_turno",
        "timestamp_captura",
        "resultado",
        "clase_defecto",
        "confianza_yolo",
    }
    campos_alerta = {f.column for f in Alerta._meta.concrete_fields}
    assert campos_alerta == {
        "id_alerta",
        "id_turno",
        "id_usuario",
        "tipo_alerta",
        "umbral_disparado",
        "timestamp_alerta",
    }
    campos_turno = {f.column for f in LoteTurno._meta.concrete_fields}
    assert campos_turno == {
        "id_turno",
        "id_usuario",
        "fecha_inicio",
        "fecha_cierre",
        "nombre_turno",
        "total_filetes",
    }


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


@pytest.mark.django_db
def test_cuenta_desactivada_pierde_privilegios(administrador):
    administrador.activo = False
    assert not administrador.is_active
    assert not administrador.tiene_rol_minimo(Rol.OPERARIO)


@pytest.mark.django_db
def test_constraint_clase_defecto_coherente(turno):
    with pytest.raises(IntegrityError), transaction.atomic():
        RegistroFilete.objects.create(
            id_filete=uuid.uuid4(),
            id_turno=turno,
            timestamp_captura=timezone.now(),
            resultado="Conforme",
            clase_defecto="Hematoma",
            confianza_yolo=0.9,
        )


@pytest.mark.django_db
def test_constraint_rango_confianza(turno):
    with pytest.raises(IntegrityError), transaction.atomic():
        RegistroFilete.objects.create(
            id_filete=uuid.uuid4(),
            id_turno=turno,
            timestamp_captura=timezone.now(),
            resultado="Conforme",
            confianza_yolo=1.5,
        )


@pytest.mark.django_db
def test_configuracion_es_registro_unico():
    a = ConfiguracionSistema.actual()
    b = ConfiguracionSistema()
    b.save()
    assert ConfiguracionSistema.objects.count() == 1
    assert a.pk == b.pk == 1
