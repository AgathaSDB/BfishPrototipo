import itertools
import time
import uuid

import pytest

from calidad import services
from calidad.models import NombreRol, ParametroOperacion, Usuario

CLAVE = "ClaveSegura#2026"


@pytest.fixture(autouse=True)
def _buffer_temporal(settings, tmp_path):
    settings.BFISH = {**settings.BFISH, "BUFFER_DIR": tmp_path / "buffer", "INGESTA_TOKEN": "tok"}
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def operario(db):
    return Usuario.objects.create_user("op1", CLAVE, rol=NombreRol.OPERARIO)


@pytest.fixture
def supervisor(db):
    return Usuario.objects.create_user("sup1", CLAVE, rol=NombreRol.SUPERVISOR)


@pytest.fixture
def administrador(db):
    return Usuario.objects.create_user("adm1", CLAVE, rol=NombreRol.ADMINISTRADOR)


@pytest.fixture
def config(supervisor):
    """Configuracion_Umbral vigente (0,5 / 2 %) y mínimo de 20 filetes para la merma."""
    parametros = ParametroOperacion.actual()
    parametros.min_filetes_merma = 20
    parametros.save()
    return services.nueva_config(supervisor, "0.5", "2.0")


@pytest.fixture
def turno(supervisor, config):
    return services.abrir_turno(supervisor, "Turno A", "L20261210-A")


@pytest.fixture
def payload():
    """Payload del motor de visión; cada pieza recibe un id_track distinto."""
    tracks = itertools.count(1)

    def crear(resultado="Conforme", clase=None, confianza=0.93, **extra):
        datos = {
            "id_filete": str(uuid.uuid4()),
            "timestamp_captura": time.time() * 1000,
            "resultado": resultado,
            "clase_defecto": clase,
            "confianza_yolo": confianza,
            "id_track": next(tracks),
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
