"""Pruebas del conteo por tracking y la decisión de calidad por filete."""

from bfish_vision.agregador import AgregadorFiletes, NumeradorTracks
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
    assert res[0].clase_defecto == "Descoloración"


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
        "id_track",
        "track_id",
    }
    assert payload["id_track"] == 1
    assert payload["tipo"] == "inferencia"
    assert payload["timestamp_captura"] == 2000.0


def test_permanencia_filete_quieto_con_defecto_se_cuenta_una_vez():
    ag = AgregadorFiletes(ancho_frame=1000, modo="permanencia", frames_decision=30)
    pasos = [[filete(4, 300), defecto("hematoma", 340, 0.8)] for _ in range(60)]
    res = recorrer(ag, pasos)
    assert len(res) == 1
    assert res[0].resultado == "Defectuoso"
    assert res[0].clase_defecto == "Hematoma"


def test_permanencia_defecto_se_confirma_en_varios_fotogramas():
    ag = AgregadorFiletes(ancho_frame=1000, modo="permanencia", frames_confirmacion_defecto=3)
    pasos = [[filete(4, 300), defecto("hematoma", 340, 0.8)], [filete(4, 300)]]
    assert recorrer(ag, pasos) == []
    res = ag.procesar([filete(4, 300), defecto("hematoma", 340, 0.8)], 3, 3000.0)
    res += ag.procesar([filete(4, 300), defecto("hematoma", 340, 0.8)], 4, 4000.0)
    assert [r.resultado for r in res] == ["Defectuoso"]


def test_permanencia_filete_sin_defecto_es_conforme_tras_los_fotogramas_minimos():
    ag = AgregadorFiletes(ancho_frame=1000, modo="permanencia", frames_decision=10)
    assert recorrer(ag, [[filete(9, 200)]] * 9) == []
    res = ag.procesar([filete(9, 200)], 10, 10000.0)
    assert [r.resultado for r in res] == ["Conforme"]


def test_permanencia_defecto_bajo_umbral_no_confirma():
    ag = AgregadorFiletes(ancho_frame=1000, umbral_confianza=0.6, modo="permanencia", frames_decision=10)
    res = recorrer(ag, [[filete(2, 200), defecto("espina", 240, 0.4)]] * 12)
    assert [r.resultado for r in res] == ["Conforme"]


def test_modo_desconocido_se_rechaza():
    import pytest

    with pytest.raises(ValueError):
        AgregadorFiletes(ancho_frame=1000, modo="otro")


def test_permanencia_conforme_al_salir_de_la_imagen():
    ag = AgregadorFiletes(ancho_frame=1000, modo="permanencia", frames_perdida=5)
    pasos = [[filete(3, 300)]] * 10 + [[]] * 8
    res = recorrer(ag, pasos)
    assert [r.resultado for r in res] == ["Conforme"]
    assert res[0].bbox == (300, 100, 400, 200)
    assert 3 not in ag.tracks


def test_permanencia_ignora_destellos_y_objetos_dudosos():
    ag = AgregadorFiletes(ancho_frame=1000, modo="permanencia", frames_perdida=5, frames_decision=40)
    destello = [[filete(5, 300)]] * 3 + [[]] * 8
    assert recorrer(ag, destello) == []
    # Un rostro u otro objeto detectado como "filete" con baja confianza no se cuenta.
    dudoso = [[filete(6, 300, conf=0.62)]] * 60 + [[]] * 8
    assert recorrer(ag, dudoso) == []


def test_permanencia_defecto_fugaz_no_descarta_al_salir():
    ag = AgregadorFiletes(ancho_frame=1000, modo="permanencia", frames_perdida=5)
    pasos = [[filete(8, 300), defecto("hematoma", 340, 0.9)]] * 2 + [[filete(8, 300)]] * 10 + [[]] * 8
    assert [r.resultado for r in recorrer(ag, pasos)] == ["Conforme"]


def test_id_track_es_correlativo_aunque_bytetrack_reinicie(tmp_path):
    """UNIQUE (id_turno, id_track): el número no se repite al reiniciar el motor."""
    ruta = tmp_path / "ultimo_id_track.txt"
    ag = AgregadorFiletes(ancho_frame=1000, numerador=NumeradorTracks(ruta))
    primeros = recorrer(ag, [[filete(1, 400), filete(2, 300)], [filete(1, 450), filete(2, 350)]])
    primeros += recorrer(ag, [[filete(2, 520)]])
    # Motor reiniciado: ByteTrack vuelve a numerar desde 1, el contador sigue.
    ag2 = AgregadorFiletes(ancho_frame=1000, numerador=NumeradorTracks(ruta))
    segundos = recorrer(ag2, [[filete(1, 400)], [filete(1, 450)]])
    assert [r.id_track for r in primeros] == [1, 2]
    assert [r.track_id for r in segundos] == [1]
    assert [r.id_track for r in segundos] == [3]
    assert ruta.read_text(encoding="utf-8") == "3"


def test_numerador_con_archivo_ilegible_parte_de_cero(tmp_path):
    ruta = tmp_path / "ultimo_id_track.txt"
    ruta.write_text("no es un número", encoding="utf-8")
    assert NumeradorTracks(ruta).siguiente() == 1
