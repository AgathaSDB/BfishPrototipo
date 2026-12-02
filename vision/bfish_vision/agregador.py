"""Agregación por track: una decisión de calidad por cada filete físico.

ByteTrack asigna un identificador estable a cada filete mientras cruza el
campo visual. Los defectos detectados en cualquier fotograma se asocian al
filete que los contiene, y el resultado se emite UNA sola vez, cuando el
centro del filete cruza la línea de decisión (evita conteos duplicados,
criterio de la prueba de caja negra: error de conteo < 1 %).
"""

from __future__ import annotations

import uuid

from .modelos import (
    CLASE_FILETE,
    MAPA_DEFECTOS,
    Deteccion,
    EstadoTrack,
    FileteInspeccionado,
)


class AgregadorFiletes:
    def __init__(
        self,
        ancho_frame: int,
        posicion_linea: float = 0.5,
        umbral_confianza: float = 0.5,
        frames_perdida: int = 15,
        frames_minimos: int = 3,
        sentido: int = 1,
        emitir_perdidos: bool = False,
    ) -> None:
        """
        :param posicion_linea: fracción del ancho donde se toma la decisión.
        :param frames_perdida: frames sin ver un track antes de descartarlo.
        :param frames_minimos: frames mínimos para emitir un track perdido.
        :param sentido: +1 si la cinta avanza de izquierda a derecha, -1 al revés.
        :param emitir_perdidos: si es True, también se emiten tracks que se
            pierden antes de cruzar la línea (riesgo de duplicar ante cambios
            de identificador; por defecto solo cuenta cruces de línea).
        """
        self.ancho_frame = ancho_frame
        self.posicion_linea = posicion_linea
        self.umbral_confianza = umbral_confianza
        self.frames_perdida = frames_perdida
        self.frames_minimos = frames_minimos
        self.sentido = 1 if sentido >= 0 else -1
        self.emitir_perdidos = emitir_perdidos
        self.tracks: dict[int, EstadoTrack] = {}
        self.emitidos = 0

    @property
    def linea_x(self) -> float:
        return self.ancho_frame * self.posicion_linea

    def _cruzo_linea(self, previo: float, actual: float) -> bool:
        linea = self.linea_x
        if self.sentido > 0:
            return previo < linea <= actual
        return previo > linea >= actual

    def _resultado(self, estado: EstadoTrack, ts_ms: float, bbox) -> FileteInspeccionado:
        estado.emitido = True
        self.emitidos += 1
        if estado.mejor_defecto and estado.mejor_confianza_defecto >= self.umbral_confianza:
            return FileteInspeccionado(
                id_filete=str(uuid.uuid4()),
                track_id=estado.track_id,
                timestamp_captura_ms=ts_ms,
                resultado="Defectuoso",
                clase_defecto=MAPA_DEFECTOS[estado.mejor_defecto],
                confianza_yolo=estado.mejor_confianza_defecto,
                bbox=bbox,
            )
        return FileteInspeccionado(
            id_filete=str(uuid.uuid4()),
            track_id=estado.track_id,
            timestamp_captura_ms=ts_ms,
            resultado="Conforme",
            clase_defecto=None,
            confianza_yolo=estado.confianza_filete,
            bbox=bbox,
        )

    def procesar(
        self, detecciones: list[Deteccion], indice_frame: int, ts_ms: float
    ) -> list[FileteInspeccionado]:
        """Actualiza los tracks con un fotograma y devuelve los filetes decididos."""
        filetes = [d for d in detecciones if d.clase == CLASE_FILETE and d.track_id is not None]
        defectos = [d for d in detecciones if d.clase in MAPA_DEFECTOS]
        decididos: list[FileteInspeccionado] = []

        for filete in filetes:
            cx, _ = filete.centro
            estado = self.tracks.get(filete.track_id)
            if estado is None:
                estado = EstadoTrack(
                    track_id=filete.track_id,
                    primer_frame=indice_frame,
                    ultimo_frame=indice_frame,
                    centro_x_previo=cx,
                )
                self.tracks[filete.track_id] = estado
            estado.confianzas_filete.append(filete.confianza)
            for defecto in defectos:
                if filete.contiene(defecto.centro):
                    estado.registrar_defecto(defecto.clase, defecto.confianza)
            if not estado.emitido and self._cruzo_linea(estado.centro_x_previo, cx):
                decididos.append(self._resultado(estado, ts_ms, filete.bbox))
            estado.centro_x_previo = cx
            estado.ultimo_frame = indice_frame

        # Tracks perdidos: se emiten si alcanzaron a observarse lo suficiente.
        for track_id in list(self.tracks):
            estado = self.tracks[track_id]
            if indice_frame - estado.ultimo_frame > self.frames_perdida:
                visto = estado.ultimo_frame - estado.primer_frame + 1
                if self.emitir_perdidos and not estado.emitido and visto >= self.frames_minimos:
                    decididos.append(self._resultado(estado, ts_ms, (0.0, 0.0, 0.0, 0.0)))
                del self.tracks[track_id]
        return decididos
