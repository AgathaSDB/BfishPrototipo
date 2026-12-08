import time
import uuid

import pytest

from calidad import services
from calidad.models import ConfiguracionSistema, Rol, UsuarioRoles

CLAVE = "ClaveSegura#2026"


@pytest.fixture(autouse=True)
def _buffer_temporal(settings, tmp_path):
    settings.BFISH = {**settings.BFISH, "BUFFER_DIR": tmp_path / "buffer", "INGESTA_TOKEN": "tok"}
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def operario(db):
    return UsuarioRoles.objects.create_user("op1", CLAVE, rol=Rol.OPERARIO)


@pytest.fixture
def supervisor(db):
    return UsuarioRoles.objects.create_user("sup1", CLAVE, rol=Rol.SUPERVISOR)


@pytest.fixture
def administrador(db):
    return UsuarioRoles.objects.create_user("adm1", CLAVE, rol=Rol.ADMINISTRADOR)


@pytest.fixture
def config(db):
    c = ConfiguracionSistema.actual()
    c.umbral_merma = 2.0
    c.min_filetes_merma = 20
    c.umbral_confianza = 0.5
    c.save()
    return c


@pytest.fixture
def turno(supervisor, config):
    return services.abrir_turno(supervisor, "Turno A")


@pytest.fixture
def payload():
    def crear(resultado="Conforme", clase=None, confianza=0.93, **extra):
        datos = {
            "id_filete": str(uuid.uuid4()),
            "timestamp_captura": time.time() * 1000,
            "resultado": resultado,
            "clase_defecto": clase,
            "confianza_yolo": confianza,
            "track_id": 7,
        }
        datos.update(extra)
        return datos

    return crear


@pytest.fixture
def cargar_filetes(payload):
    """Procesa n filetes; los últimos d son defectuosos."""

    def cargar(n, d):
        for i in range(n):
            if i >= n - d:
                services.procesar_inferencia(payload("Defectuoso", "Hematoma", 0.9))
            else:
                services.procesar_inferencia(payload())

    return cargar
