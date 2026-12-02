"""Pruebas del conteo por tracking y la decisión de calidad por filete."""

from bfish_vision.agregador import AgregadorFiletes
from bfish_vision.modelos import Deteccion


def filete(track, x, conf=0.95, ancho=100):
    return Deteccion("filete", conf, (x, 100, x + ancho, 200), track)


def defecto(clase, x, conf):
    return Deteccion(clase, conf, (x, 140, x + 10, 150), None)


def recorrer(agregador, pasos):
    resultados = []
    for i, dets in enumerate(pasos, start=1):
        resultados += agregador.procesar(dets, i, ts_ms=1000.0 * i)
    return resultados


def test_filete_conforme_se_emite_una_sola_vez_al_cruzar_la_linea():
    ag = AgregadorFiletes(ancho_frame=1000, posicion_linea=0.5)
    pasos = [[filete(1, x)] for x in range(0, 900, 50)]
    res = recorrer(ag, pasos)
    assert len(res) == 1
    assert res[0].resultado == "Conforme"
    assert res[0].clase_defecto is None
    assert 0.9 < res[0].confianza_yolo <= 1.0


def test_defecto_sobre_umbral_marca_filete_defectuoso():
    ag = AgregadorFiletes(ancho_frame=1000, umbral_confianza=0.5)
    pasos = []
    for x in range(0, 700, 50):
        pasos.append([filete(7, x), defecto("hematoma", x + 40, 0.82)])
    res = recorrer(ag, pasos)
    assert len(res) == 1
    assert res[0].resultado == "Defectuoso"
    assert res[0].clase_defecto == "Hematoma"
    assert res[0].confianza_yolo == 0.82


def test_defecto_bajo_umbral_no_descarta_filete():
    ag = AgregadorFiletes(ancho_frame=1000, umbral_confianza=0.6)
    pasos = [[filete(3, x), defecto("espina", x + 40, 0.4)] for x in range(0, 700, 50)]
    res = recorrer(ag, pasos)
    assert res[0].resultado == "Conforme"


def test_se_conserva_el_defecto_de_mayor_confianza():
    ag = AgregadorFiletes(ancho_frame=1000, umbral_confianza=0.5)
    pasos = [
        [filete(1, 300), defecto("espina", 340, 0.55)],
        [filete(1, 350), defecto("descoloracion", 390, 0.91)],
        [filete(1, 420)],
        [filete(1, 480)],
    ]
    res = recorrer(ag, pasos)
    assert res[0].clase_defecto == "Descoloracion"


def test_defecto_fuera_del_filete_no_se_asocia():
    ag = AgregadorFiletes(ancho_frame=1000)
    pasos = [[filete(1, x), defecto("hematoma", 950, 0.99)] for x in range(0, 700, 50)]
    res = recorrer(ag, pasos)
    assert res[0].resultado == "Conforme"


def test_varios_filetes_cuentan_sin_duplicados():
    ag = AgregadorFiletes(ancho_frame=1000)
    pasos = []
    for paso in range(60):
        dets = []
        for track in range(1, 11):
            x = paso * 40 - track * 120
            if -100 < x < 1000:
                dets.append(filete(track, x))
        pasos.append(dets)
    res = recorrer(ag, pasos)
    assert sorted(r.track_id for r in res) == list(range(1, 11))
    assert len({r.id_filete for r in res}) == 10


def test_sentido_inverso_de_la_cinta():
    ag = AgregadorFiletes(ancho_frame=1000, sentido=-1)
    pasos = [[filete(5, x)] for x in range(900, 0, -50)]
    assert len(recorrer(ag, pasos)) == 1


def test_tracks_perdidos_se_limpian_y_opcionalmente_se_emiten():
    ag = AgregadorFiletes(ancho_frame=1000, frames_perdida=2, emitir_perdidos=True)
    pasos = [[filete(9, 100)], [filete(9, 120)], [filete(9, 140)], [], [], [], []]
    res = recorrer(ag, pasos)
    assert len(res) == 1 and res[0].track_id == 9
    assert 9 not in ag.tracks

    ag2 = AgregadorFiletes(ancho_frame=1000, frames_perdida=2)
    assert recorrer(ag2, pasos) == []


def test_payload_cumple_el_contrato_del_backend():
    ag = AgregadorFiletes(ancho_frame=1000)
    res = recorrer(ag, [[filete(1, 400)], [filete(1, 450)]])
    payload = res[0].a_payload()
    assert set(payload) >= {
        "tipo",
        "id_filete",
        "timestamp_captura",
        "resultado",
        "clase_defecto",
        "confianza_yolo",
        "track_id",
    }
    assert payload["tipo"] == "inferencia"
    assert payload["timestamp_captura"] == 2000.0
