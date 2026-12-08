"""Entrenamiento de YOLOv8 por transfer learning sobre el dataset de filetes.

Ejemplo:
    python entrenamiento/entrenar.py --data ../datasets/bfish/data.yaml --modelo yolov8s.pt --epocas 120
Los pesos resultantes quedan en runs/bfish/<nombre>/weights/best.pt.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main() -> int:
    p = argparse.ArgumentParser(description="Entrenamiento YOLOv8 - Bfish")
    p.add_argument("--data", required=True, help="Ruta a data.yaml exportado desde Roboflow")
    p.add_argument("--modelo", default="yolov8s.pt", help="Pesos base preentrenados en COCO")
    p.add_argument("--epocas", type=int, default=120)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--lote", type=int, default=16)
    p.add_argument("--dispositivo", default="0", help="0 = GPU RTX 3070; cpu; mps")
    p.add_argument("--nombre", default="filetes")
    p.add_argument(
        "--proyecto",
        default="resultados_modelo/entrenamiento",
        help="Carpeta donde Ultralytics guarda curvas, matriz de confusión y pesos",
    )
    p.add_argument("--destino", default="modelos/best.pt", help="Copia final de los mejores pesos")
    args = p.parse_args()

    from ultralytics import YOLO

    modelo = YOLO(args.modelo)
    resultado = modelo.train(
        data=args.data,
        epochs=args.epocas,
        imgsz=args.imgsz,
        batch=args.lote,
        device=args.dispositivo,
        project=str(Path(args.proyecto).resolve()),
        name=args.nombre,
        patience=30,
        seed=42,
        deterministic=True,
        # Aumentos moderados: la iluminación LED es controlada, la orientación no.
        hsv_h=0.01,
        hsv_s=0.3,
        hsv_v=0.2,
        fliplr=0.5,
        flipud=0.5,
        degrees=10,
        mosaic=1.0,
    )
    mejores = Path(resultado.save_dir) / "weights" / "best.pt"
    destino = Path(args.destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(mejores, destino)
    print(f"Pesos copiados a {destino}. Versione este archivo con Git LFS o en el repositorio de modelos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
