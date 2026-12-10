"""Agregación por track: una decisión de calidad por cada filete físico.

ByteTrack asigna un identificador estable a cada filete mientras está en el
campo visual. Los defectos detectados en cualquier fotograma se asocian al
filete que los contiene, y el resultado se emite UNA sola vez por track
(evita conteos duplicados, criterio de la prueba de caja negra: error de
conteo < 1 %). Hay dos modos de decisión:

* ``permanencia`` (por defecto): el filete es Defectuoso apenas el defecto se
  confirma en varios fotogramas (alerta inmediata). Si no se confirma ningún
  defecto, es Conforme cuando sale del campo visual o tras un tiempo máximo a
  la vista. Sirve tanto para la cinta como para la demo con el filete quieto
  frente a la cámara.
* ``linea``: el filete se decide cuando su centro cruza una línea vertical
  imaginaria (cinta transportadora con avance continuo).
"""

from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

from .modelos import (
    CLASE_FILETE,
    MAPA_DEFECTOS,
    Deteccion,
    EstadoTrack,
    FileteInspeccionado,
)

logger = logging.getLogger(__name__)

ID_TRACK_MAXIMO = 2_147_483_647  # INTEGER de PostgreSQL


class NumeradorTracks:
    """Asigna el id_track de cada pieza decidida: 1, 2, 3, ...

    ByteTrack numera sus tracks desde 1 en cada arranque del motor o cambio de
    cámara. Para que el id_track sea único dentro del turno (UNIQUE id_turno,
    id_track del Anexo 8), cada pieza emitida recibe el siguiente número de
    un contador que se guarda en disco y sobrevive a los reinicios.
    """

    def __init__(self, ruta: str | Path | None = None) -> None:
        self.ruta = Path(ruta) if ruta else None
        self.ultimo = self._leer()

    def _leer(self) -> int:
        if self.ruta is None or not self.ruta.exists():
            return 0
        try:
            return int(self.ruta.read_text(encoding="utf-8").strip() or 0)
        except (OSError, ValueError):
            logger.warning("No se pudo leer %s; el id_track parte de 0", self.ruta)
            return 0

    def _guardar(self) -> None:
        if self.ruta is None:
            return
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            temporal = self.ruta.with_suffix(".tmp")
            temporal.write_text(str(self.ultimo), encoding="utf-8")
            os.replace(temporal, self.ruta)
        except OSError:
            logger.exception("No se pudo guardar el último id_track en %s", self.ruta)

    def siguiente(self) -> int:
        self.ultimo = self.ultimo + 1 if self.ultimo < ID_TRACK_MAXIMO else 1
        self._guardar()
        return self.ultimo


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
        modo: str = "linea",
        frames_decision: int = 90,
        frames_confirmacion_defecto: int = 3,
        frames_minimos_permanencia: int = 8,
        confianza_minima_filete: float = 0.75,
        numerador: NumeradorTracks | None = None,
    ) -> None:
        """
        :param posicion_linea: fracción del ancho donde se toma la decisión.
        :param frames_perdida: frames sin ver un track antes de descartarlo.
        :param frames_minimos: frames mínimos para emitir un track perdido.
        :param sentido: +1 si la cinta avanza de izquierda a derecha, -1 al revés.
        :param emitir_perdidos: si es True, también se emiten tracks que se
            pierden antes de cruzar la línea (riesgo de duplicar ante cambios
            de identificador; por defecto solo cuenta cruces de línea).
        :param modo: ``"linea"`` o ``"permanencia"`` (ver docstring del módulo).
        :param frames_decision: modo permanencia, fotogramas máximos a la vista
            sin defecto confirmado antes de declarar el filete Conforme.
        :param frames_confirmacion_defecto: modo permanencia, fotogramas con
            un defecto sobre el umbral para declararlo Defectuoso.
        :param frames_minimos_permanencia: modo permanencia, fotogramas mínimos
            para contar un filete que sale de la imagen (descarta destellos).
        :param confianza_minima_filete: modo permanencia, confianza media
            mínima de la clase filete para contarlo (descarta objetos ajenos).
        :param numerador: contador de id_track compartido entre agregadores
            (persistente en disco en el motor; en memoria si no se indica).
        """
        if modo not in ("linea", "permanencia"):
            raise ValueError(f"Modo de decisión desconocido: {modo}")
        self.ancho_frame = ancho_frame
        self.posicion_linea = posicion_linea
        self.umbral_confianza = umbral_confianza
        self.frames_perdida = frames_perdida
        self.frames_minimos = frames_minimos
        self.sentido = 1 if sentido >= 0 else -1
        self.emitir_perdidos = emitir_perdidos
        self.modo = modo
        self.frames_decision = max(1, frames_decision)
        self.frames_confirmacion_defecto = max(1, frames_confirmacion_defecto)
        self.frames_minimos_permanencia = max(1, frames_minimos_permanencia)
        self.confianza_minima_filete = confianza_minima_filete
        self.tracks: dict[int, EstadoTrack] = {}
        self.emitidos = 0
        self.numerador = numerador or NumeradorTracks()

    @property
    def linea_x(self) -> float:
        return self.ancho_frame * self.posicion_linea

    def _cruzo_linea(self, previo: float, actual: float) -> bool:
        linea = self.linea_x
        if self.sentido > 0:
            return previo < linea <= actual
        return previo > linea >= actual

    def _es_filete_confiable(self, estado: EstadoTrack) -> bool:
        return estado.confianza_filete >= self.confianza_minima_filete

    def _defecto_confirmado(self, estado: EstadoTrack) -> bool:
        if not estado.mejor_defecto or estado.mejor_confianza_defecto < self.umbral_confianza:
            return False
        if self.modo == "permanencia":
            return estado.frames_con_defecto >= self.frames_confirmacion_defecto
        return True

    def _decidir(self, estado: EstadoTrack, cx: float) -> bool:
        if self.modo == "linea":
            return self._cruzo_linea(estado.centro_x_previo, cx)
        if self._defecto_confirmado(estado):
            return True
        return estado.frames_vistos >= self.frames_decision and self._es_filete_confiable(estado)

    def _emitir_al_salir(self, estado: EstadoTrack) -> bool:
        """Decide si un filete que dejó de verse se cuenta igual."""
        if self.modo == "permanencia":
            return estado.frames_vistos >= self.frames_minimos_permanencia and self._es_filete_confiable(
                estado
            )
        visto = estado.ultimo_frame - estado.primer_frame + 1
        return self.emitir_perdidos and visto >= self.frames_minimos

    def _resultado(self, estado: EstadoTrack, ts_ms: float, bbox) -> FileteInspeccionado:
        estado.emitido = True
        self.emitidos += 1
        id_track = self.numerador.siguiente()
        if self._defecto_confirmado(estado):
            return FileteInspeccionado(
                id_filete=str(uuid.uuid4()),
                track_id=estado.track_id,
                id_track=id_track,
                timestamp_captura_ms=ts_ms,
                resultado="Defectuoso",
                clase_defecto=MAPA_DEFECTOS[estado.mejor_defecto],
                confianza_yolo=estado.mejor_confianza_defecto,
                bbox=bbox,
            )
        return FileteInspeccionado(
            id_filete=str(uuid.uuid4()),
            track_id=estado.track_id,
            id_track=id_track,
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
            estado.frames_vistos += 1
            defecto_confiable = False
            for defecto in defectos:
                if filete.contiene(defecto.centro):
                    estado.registrar_defecto(defecto.clase, defecto.confianza)
                    defecto_confiable |= defecto.confianza >= self.umbral_confianza
            estado.frames_con_defecto += defecto_confiable
            if not estado.emitido and self._decidir(estado, cx):
                decididos.append(self._resultado(estado, ts_ms, filete.bbox))
            estado.centro_x_previo = cx
            estado.ultimo_frame = indice_frame
            estado.ultimo_bbox = filete.bbox

        # Tracks perdidos: se emiten si alcanzaron a observarse lo suficiente.
        for track_id in list(self.tracks):
            estado = self.tracks[track_id]
            if indice_frame - estado.ultimo_frame > self.frames_perdida:
                if not estado.emitido and self._emitir_al_salir(estado):
                    decididos.append(self._resultado(estado, ts_ms, estado.ultimo_bbox))
                del self.tracks[track_id]
        return decididos
