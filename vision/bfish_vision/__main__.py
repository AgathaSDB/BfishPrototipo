"""Bucle principal del motor de visión Bfish.

Captura -> (OpenCV, memoria RAM) -> YOLOv8 + ByteTrack -> agregación por filete
-> envío JSON al backend (TCP/HTTP) + streaming MJPEG anotado.

Ejemplos:
    python -m bfish_vision --fuente 0 --detector simulado          # webcam/teléfono
    python -m bfish_vision --fuente sintetica --detector simulado  # sin cámara
    python -m bfish_vision --fuente basler:192.168.10.2 --detector yolo --pesos best.pt
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import time
from dataclasses import replace

from .agregador import AgregadorFiletes, NumeradorTracks
from .anotador import anotar, evidencia_base64
from .emisor import EmisorHTTP, EmisorTCP
from .fuentes import FuenteConmutable, especificacion_desde_config
from .streaming import BufferFotograma, iniciar_en_hilo
from .telemetria import Telemetria

logger = logging.getLogger("bfish.vision")


def argumentos(argv=None) -> argparse.Namespace:
    e = os.environ.get
    p = argparse.ArgumentParser(description="Motor de visión Bfish (YOLOv8 + ByteTrack)")
    p.add_argument(
        "--fuente",
        default=e("VISION_FUENTE", "sintetica"),
        help="auto (se elige en el panel Cámara del Dashboard) | 0 | basler[:ip] | http://... "
        "| archivo.mp4 | sintetica",
    )
    p.add_argument(
        "--webcam",
        default=e("VISION_WEBCAM", "0"),
        help="Índice de la webcam del computador cuando se elige 'Webcam' en el Dashboard",
    )
    p.add_argument("--detector", choices=["yolo", "simulado"], default=e("VISION_DETECTOR", "simulado"))
    p.add_argument("--pesos", default=e("VISION_PESOS", "modelos/best.pt"))
    p.add_argument(
        "--dispositivo",
        default=e("VISION_DISPOSITIVO") or None,
        help="0 (GPU CUDA), cpu, mps (Mac Apple Silicon)",
    )
    p.add_argument("--imgsz", type=int, default=int(e("VISION_IMGSZ", "640")))
    p.add_argument("--transporte", choices=["tcp", "http"], default=e("VISION_TRANSPORTE", "tcp"))
    p.add_argument("--backend-host", default=e("BACKEND_HOST", "127.0.0.1"))
    p.add_argument("--backend-puerto", type=int, default=int(e("INGESTA_TCP_PUERTO", "9500")))
    p.add_argument("--backend-url", default=e("BACKEND_INGESTA_URL", "http://127.0.0.1:8000/api/ingesta/"))
    p.add_argument("--token", default=e("INGESTA_TOKEN", "token-desarrollo-bfish"))
    p.add_argument("--stream-host", default=e("STREAM_HOST", "0.0.0.0"))
    p.add_argument("--stream-puerto", type=int, default=int(e("STREAM_PUERTO", "8001")))
    p.add_argument(
        "--linea",
        type=float,
        default=float(e("VISION_LINEA", "0.5")),
        help="Posición de la línea de decisión (fracción del ancho)",
    )
    p.add_argument(
        "--decision",
        choices=["permanencia", "linea"],
        default=e("VISION_DECISION", "permanencia"),
        help="permanencia: decide al confirmar el defecto o tras unos fotogramas a la vista; "
        "linea: decide al cruzar la línea (cinta)",
    )
    p.add_argument(
        "--frames-decision",
        type=int,
        default=int(e("VISION_FRAMES_DECISION", "90")),
        help="Modo permanencia: fotogramas máximos a la vista sin defecto antes de declarar Conforme "
        "(si el filete sale antes de la imagen, se decide al salir)",
    )
    p.add_argument(
        "--confianza-filete",
        type=float,
        default=float(e("VISION_CONFIANZA_FILETE", "0.75")),
        help="Modo permanencia: confianza media mínima de la clase filete para contar la pieza",
    )
    p.add_argument(
        "--sin-evidencia",
        action="store_true",
        help="No enviar el fotograma de evidencia de los filetes defectuosos",
    )
    p.add_argument("--ver-linea", action="store_true", help="Dibujar la línea de decisión en el video")
    p.add_argument("--sentido", type=int, choices=[1, -1], default=int(e("VISION_SENTIDO", "1")))
    p.add_argument(
        "--umbral",
        type=float,
        default=float(e("VISION_UMBRAL", "0.5")),
        help="Umbral de confianza inicial (luego lo controla el Supervisor)",
    )
    p.add_argument(
        "--prob-defecto",
        type=float,
        default=float(e("VISION_PROB_DEFECTO", "0.05")),
        help="Solo detector simulado: probabilidad de defecto por filete",
    )
    p.add_argument(
        "--telemetria",
        default=e("VISION_TELEMETRIA", ""),
        help="CSV de telemetría por segundo (FPS, inferencia, CPU, RAM, GPU) para la prueba de estrés",
    )
    p.add_argument(
        "--contador-tracks",
        default=e("VISION_CONTADOR_TRACKS", "logs/ultimo_id_track.txt"),
        help="Archivo donde se guarda el último id_track emitido (sobrevive a reinicios)",
    )
    p.add_argument("--mostrar", action="store_true", help="Abrir ventana local de OpenCV")
    return p.parse_args(argv)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = argumentos(argv)

    fuente = FuenteConmutable()
    if args.fuente != "auto":
        fuente.solicitar(args.fuente)
    buffer = BufferFotograma()
    iniciar_en_hilo(buffer, args.stream_host, args.stream_puerto)

    estado = {"umbral": args.umbral}
    numerador = NumeradorTracks(args.contador_tracks)
    logger.info("Último id_track emitido: %s (%s)", numerador.ultimo, args.contador_tracks)
    detector = None
    agregador: AgregadorFiletes | None = None

    def al_recibir_acuse(acuse: dict) -> None:
        config = acuse.get("config")
        if not config:
            return
        if args.fuente == "auto":
            especificacion = especificacion_desde_config(config, args.webcam)
            if especificacion and fuente.solicitar(especificacion):
                logger.info("Se seleccionó otra cámara en el Dashboard: %s", especificacion)
        if abs(config["umbral_confianza"] - estado["umbral"]) > 1e-9:
            estado["umbral"] = config["umbral_confianza"]
            if agregador is not None:
                agregador.umbral_confianza = estado["umbral"]
            logger.info("Nuevo umbral de confianza recibido: %.2f", estado["umbral"])

    if args.transporte == "tcp":
        emisor = EmisorTCP(
            args.backend_host, args.backend_puerto, args.token, al_recibir_acuse=al_recibir_acuse
        )
    else:
        emisor = EmisorHTTP(args.backend_url, args.token, al_recibir_acuse=al_recibir_acuse)
    emisor.iniciar()

    telemetria = Telemetria(args.telemetria) if args.telemetria else None

    activo = {"si": True}
    signal.signal(signal.SIGTERM, lambda *_: activo.update(si=False))

    indice, filetes, defectuosos = 0, 0, 0
    fps, inferencia_ms = 0.0, 0.0
    ultimo_latido, ultimo_estado_camara = 0.0, None
    cambios_vistos = 0
    recientes: dict = {}
    t_prev = time.perf_counter()

    try:
        while activo["si"]:
            ok, frame, ts_ms = fuente.leer()
            if fuente.cambios != cambios_vistos:
                # Otra cámara: otro tamaño de imagen y otros tracks.
                cambios_vistos = fuente.cambios
                detector, agregador = None, None
                recientes.clear()
            camara = fuente.estado
            if time.monotonic() - ultimo_latido > 2 or camara != ultimo_estado_camara:
                emisor.enviar(
                    {
                        "tipo": "estado",
                        "camara": camara,
                        "fps": round(fps, 1),
                        "fuente": fuente.nombre,
                        "detector": getattr(detector, "nombre", args.detector),
                        "inferencia_ms": round(inferencia_ms, 1),
                    }
                )
                ultimo_latido, ultimo_estado_camara = time.monotonic(), camara
            if telemetria is not None:
                telemetria.tal_vez_escribir(
                    fuente=fuente.nombre,
                    camara=camara,
                    filetes=filetes,
                    defectuosos=defectuosos,
                    cola_envio=emisor.cola.qsize(),
                    descartados=emisor.descartados,
                    medir_gpu=args.detector == "yolo",
                )
            if not ok:
                if telemetria is not None:
                    telemetria.registrar(False)
                continue

            alto, ancho = frame.shape[:2]
            if detector is None:
                detector = crear_detector(args, ancho, alto)
                agregador = AgregadorFiletes(
                    ancho,
                    args.linea,
                    estado["umbral"],
                    sentido=args.sentido,
                    modo=args.decision,
                    frames_decision=args.frames_decision,
                    confianza_minima_filete=args.confianza_filete,
                    numerador=numerador,
                )

            t0 = time.perf_counter()
            detecciones = detector.detectar(frame)
            inferencia_ms = (time.perf_counter() - t0) * 1000
            indice += 1
            if telemetria is not None:
                telemetria.registrar(True, inferencia_ms)

            for resultado in agregador.procesar(detecciones, indice, ts_ms):
                if resultado.resultado == "Defectuoso" and not args.sin_evidencia:
                    # Evidencia: el fotograma actual (antes del HUD) con la pieza marcada.
                    resultado = replace(
                        resultado,
                        evidencia_jpg=evidencia_base64(
                            frame, resultado, detecciones, agregador.umbral_confianza
                        ),
                    )
                emisor.enviar(resultado.a_payload())
                filetes += 1
                defectuosos += resultado.resultado == "Defectuoso"
                recientes[resultado.track_id] = (resultado, time.monotonic())
                if resultado.resultado == "Defectuoso":
                    logger.info(
                        "DEFECTO id_track=%s track=%s clase=%s conf=%.2f",
                        resultado.id_track,
                        resultado.track_id,
                        resultado.clase_defecto,
                        resultado.confianza_yolo,
                    )

            ahora = time.perf_counter()
            instantaneo = 1.0 / max(1e-6, ahora - t_prev)
            fps = 0.9 * fps + 0.1 * instantaneo if fps else instantaneo
            t_prev = ahora
            if len(recientes) > 200:
                recientes = dict(list(recientes.items())[-100:])

            anotado = anotar(
                frame,
                detecciones,
                agregador.linea_x if args.ver_linea else None,
                agregador.umbral_confianza,
                recientes,
                {
                    "detector": detector.nombre,
                    "fps": fps,
                    "inferencia_ms": inferencia_ms,
                    "filetes": filetes,
                    "defectuosos": defectuosos,
                },
            )
            buffer.publicar(anotado)
            if args.mostrar:
                import cv2

                cv2.imshow("Bfish - motor de vision", anotado)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        fuente.cerrar()
        emisor.detener()
        if telemetria is not None:
            telemetria.cerrar()
        logger.info("Motor detenido. Filetes: %s, defectuosos: %s", filetes, defectuosos)
    return 0


def crear_detector(args: argparse.Namespace, ancho: int, alto: int):
    if args.detector == "yolo":
        from .detectores import DetectorYOLO

        return DetectorYOLO(args.pesos, dispositivo=args.dispositivo, imgsz=args.imgsz)
    from .detectores import DetectorSimulado

    return DetectorSimulado(ancho, alto, prob_defecto=args.prob_defecto, velocidad_px_s=ancho * 0.25)


if __name__ == "__main__":
    raise SystemExit(main())
