"""Lista los índices de cámara disponibles (útil para encontrar el teléfono).

Uso: python -m bfish_vision.listar_camaras
"""

import cv2


def main(maximo: int = 6) -> int:
    encontradas = 0
    for indice in range(maximo):
        captura = cv2.VideoCapture(indice)
        if captura.isOpened():
            ok, frame = captura.read()
            if ok:
                alto, ancho = frame.shape[:2]
                print(f"  --fuente {indice}  ->  {ancho}x{alto}")
                encontradas += 1
        captura.release()
    if not encontradas:
        print("No se encontraron cámaras locales. Use una URL de streaming (http://... o rtsp://...).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
