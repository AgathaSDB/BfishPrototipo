"""Pruebas del detector simulado, la fuente resiliente, el streaming y el emisor TCP."""

import json
import socket
import threading
import time

import cv2
import numpy as np

from bfish_vision.agregador import AgregadorFiletes
from bfish_vision.detectores import DetectorSimulado
from bfish_vision.emisor import EmisorTCP
from bfish_vision.fuentes import FuenteResiliente, FuenteSintetica, FuenteVideo
from bfish_vision.streaming import BufferFotograma


def test_detector_simulado_produce_filetes_con_track_y_defectos():
    det = DetectorSimulado(640, 360, prob_defecto=1.0, velocidad_px_s=2000, intervalo_s=0.01, semilla=1)
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    vistos = []
    for _ in range(5):
        vistos += det.detectar(frame)
        time.sleep(0.02)
    filetes = [d for d in vistos if d.clase == "filete"]
    defectos = [d for d in vistos if d.clase != "filete"]
    assert filetes and all(d.track_id is not None for d in filetes)
    assert defectos
    assert frame.any(), "el simulador debe dibujar los filetes sobre el fotograma"


def test_pipeline_simulado_completo_emite_filetes():
    fuente = FuenteSintetica(320, 180, fps=200)
    fuente.abrir()
    det = DetectorSimulado(320, 180, prob_defecto=0.5, velocidad_px_s=3000, intervalo_s=0.02, semilla=3)
    ag = AgregadorFiletes(320)
    emitidos = []
    for i in range(150):
        ok, frame, ts = fuente.leer()
        assert ok
        emitidos += ag.procesar(det.detectar(frame), i, ts)
    assert len(emitidos) >= 3
    assert {e.resultado for e in emitidos} <= {"Conforme", "Defectuoso"}


class FuenteQueFalla(FuenteVideo):
    nombre = "falla"

    def __init__(self):
        self.aperturas = 0
        self.lecturas = 0

    def abrir(self):
        self.aperturas += 1
        return self.aperturas > 1  # el primer intento falla

    def leer(self):
        self.lecturas += 1
        return True, np.zeros((2, 2, 3), np.uint8), 1.0

    def cerrar(self):
        pass


def test_fuente_resiliente_reintenta_sin_bloquear():
    interna = FuenteQueFalla()
    fuente = FuenteResiliente(interna, intervalo_reintento=0.05)
    ok, _, _ = fuente.leer()
    assert not ok and not fuente.conectada
    time.sleep(0.06)
    ok, frame, _ = fuente.leer()
    assert ok and fuente.conectada and interna.aperturas == 2


def test_buffer_fotograma_publica_jpeg():
    buffer = BufferFotograma(ancho_max=100)
    buffer.publicar(np.full((120, 200, 3), 128, np.uint8))
    version, jpeg = buffer.esperar(0, timeout=0.1)
    assert version == 1 and jpeg[:2] == b"\xff\xd8"


def test_emisor_tcp_envia_json_por_linea_y_procesa_acuse():
    servidor = socket.socket()
    servidor.bind(("127.0.0.1", 0))
    servidor.listen(1)
    puerto = servidor.getsockname()[1]
    recibidos = []

    def backend_falso():
        conexion, _ = servidor.accept()
        lector = conexion.makefile("rb")
        for _ in range(2):
            mensaje = json.loads(lector.readline())
            recibidos.append(mensaje)
            acuse = {"ok": True, "config": {"umbral_confianza": 0.7}}
            conexion.sendall((json.dumps(acuse) + "\n").encode())
        conexion.close()

    threading.Thread(target=backend_falso, daemon=True).start()
    acuses = []
    emisor = EmisorTCP("127.0.0.1", puerto, "secreto", al_recibir_acuse=acuses.append)
    emisor.iniciar()
    emisor.enviar({"tipo": "estado", "camara": "conectada"})
    emisor.enviar({"tipo": "inferencia", "id_filete": "x"})
    limite = time.time() + 3
    while len(acuses) < 2 and time.time() < limite:
        time.sleep(0.02)
    emisor.detener()
    servidor.close()
    assert [m["tipo"] for m in recibidos] == ["estado", "inferencia"]
    assert all(m["token"] == "secreto" for m in recibidos)
    assert acuses[0]["config"]["umbral_confianza"] == 0.7


# ----------------------------------------------------------- cambio de cámara
def test_especificacion_desde_config():
    from bfish_vision.fuentes import especificacion_desde_config

    assert especificacion_desde_config({"fuente_camara": "webcam"}, 0) == "0"
    assert especificacion_desde_config({"fuente_camara": "webcam"}, 2) == "2"
    url = "http://192.168.0.10:4747/video"
    assert especificacion_desde_config({"fuente_camara": "telefono", "telefono_url": url}) == url
    assert especificacion_desde_config({"fuente_camara": "telefono", "telefono_url": ""}) is None
    # Configuración enviada por versiones anteriores del backend.
    assert especificacion_desde_config({"fuente_camara": "iphone", "iphone_url": url}) == url
    assert especificacion_desde_config({}) is None


def test_fuente_conmutable_cambia_en_caliente(monkeypatch):
    from bfish_vision import fuentes

    creadas = []

    class Falsa(FuenteVideo):
        def __init__(self, nombre):
            self.nombre = nombre
            self.cerrada = False

        def abrir(self):
            return True

        def leer(self):
            return True, np.zeros((4, 4, 3), np.uint8), 1.0

        def cerrar(self):
            self.cerrada = True

    def crear(especificacion, **_):
        creadas.append(Falsa(especificacion))
        return creadas[-1]

    monkeypatch.setattr(fuentes, "crear_fuente", crear)
    fuente = fuentes.FuenteConmutable()
    assert fuente.leer()[0] is False and fuente.estado == "conectando"

    assert fuente.solicitar("http://telefono/video") is True
    assert fuente.solicitar("http://telefono/video") is False, "la misma cámara no se vuelve a abrir"
    ok, _, _ = fuente.leer()
    assert ok and fuente.estado == "conectada" and fuente.cambios == 1
    assert fuente.nombre == "http://telefono/video"

    assert fuente.solicitar("0") is True
    ok, _, _ = fuente.leer()
    assert ok and fuente.especificacion == "0" and fuente.cambios == 2
    assert creadas[0].cerrada, "la cámara anterior se libera al cambiar"


def test_evidencia_jpeg_del_filete_defectuoso():
    import base64

    from bfish_vision.anotador import evidencia_base64, generar_evidencia
    from bfish_vision.modelos import Deteccion, FileteInspeccionado

    frame = np.full((1080, 1920, 3), 90, np.uint8)
    resultado = FileteInspeccionado(
        id_filete="x",
        track_id=4,
        timestamp_captura_ms=1_765_000_000_000.0,
        resultado="Defectuoso",
        clase_defecto="Hematoma",
        confianza_yolo=0.83,
        bbox=(400.0, 300.0, 1400.0, 800.0),
    )
    detecciones = [Deteccion("hematoma", 0.83, (700.0, 500.0, 760.0, 560.0), None)]
    jpg = generar_evidencia(frame, resultado, detecciones, 0.5)
    assert jpg is not None and jpg[:2] == b"\xff\xd8"
    imagen = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
    assert imagen.shape[1] == 960, "la evidencia se reduce a 960 px de ancho"
    assert frame.max() == 90, "no modifica el fotograma original"
    b64 = evidencia_base64(frame, resultado, detecciones, 0.5)
    assert base64.b64decode(b64)[:2] == b"\xff\xd8"
    from dataclasses import replace

    payload = replace(resultado, evidencia_jpg=b64).a_payload()
    assert payload["evidencia_jpg"] == b64
    assert "evidencia_jpg" not in resultado.a_payload()


def test_telemetria_escribe_una_fila_por_intervalo(tmp_path):
    from bfish_vision.telemetria import COLUMNAS, Telemetria

    reloj = {"t": 0.0}
    t = Telemetria(tmp_path / "logs" / "telemetria.csv", intervalo_s=1.0, reloj=lambda: reloj["t"])
    for ms in (20.0, 30.0, 40.0):
        t.registrar(True, ms)
    t.registrar(False)
    reloj["t"] = 0.5
    assert t.tal_vez_escribir(fuente="webcam:0") is False
    reloj["t"] = 1.0
    assert t.tal_vez_escribir(fuente="webcam:0", camara="conectada", filetes=4, medir_gpu=False) is True
    t.cerrar()
    filas = (tmp_path / "logs" / "telemetria.csv").read_text(encoding="utf-8").strip().splitlines()
    assert filas[0].split(";") == COLUMNAS
    datos = dict(zip(COLUMNAS, filas[1].split(";"), strict=True))
    assert datos["fps"] == "3.0" and datos["fallos_lectura"] == "1"
    assert datos["inferencia_ms_prom"] == "30.0" and datos["inferencia_ms_max"] == "40.0"
    assert datos["filetes"] == "4"
    # Al reabrir el archivo no se repite el encabezado.
    Telemetria(tmp_path / "logs" / "telemetria.csv").cerrar()
    assert (tmp_path / "logs" / "telemetria.csv").read_text(encoding="utf-8").count("timestamp") == 1
