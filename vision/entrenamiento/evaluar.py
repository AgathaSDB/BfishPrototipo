"""Prueba de caja negra del modelo (Tabla 16): mAP, Recall y tiempos de inferencia.

Criterios de aceptación del informe:
    * KPI 1: mAP@IoU0,5 > 88 % y Recall > 85 % (prueba de caja negra: mAP >= 85 %).
    * Tiempo de inferencia GPU <= 300 ms por fotograma (referencial < 50 ms en RTX 3070).

Ejemplo:
    python entrenamiento/evaluar.py --pesos modelos/best.pt --data ../datasets/bfish/data.yaml
Genera en --salida: matriz de confusión y curvas P-R (Ultralytics), tiempos_inferencia.csv y
resumen_evaluacion.json. Con --metricas copia el resumen donde lo lee el Dashboard (KPI 1).
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from pathlib import Path

META_MAP = 0.88
META_RECALL = 0.85
META_INFERENCIA_MS = 300.0


def main() -> int:
    p = argparse.ArgumentParser(description="Evaluación del modelo YOLOv8 - Bfish")
    p.add_argument("--pesos", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--split", default="test")
    p.add_argument("--dispositivo", default="0")
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--salida", default="resultados_modelo/evaluacion")
    p.add_argument("--metricas", default="", help="Copia del resumen para el Dashboard (KPI 1)")
    args = p.parse_args()

    from ultralytics import YOLO

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    modelo = YOLO(args.pesos)

    metricas = modelo.val(
        data=args.data,
        split=args.split,
        imgsz=args.imgsz,
        device=args.dispositivo,
        plots=True,
        project=str(salida.resolve()),
        name="graficos",
        exist_ok=True,
    )
    map50 = float(metricas.box.map50)
    recall = float(metricas.box.mr)
    precision = float(metricas.box.mp)

    # Tiempos de inferencia por imagen del conjunto de prueba.
    import yaml

    config = yaml.safe_load(Path(args.data).read_text(encoding="utf-8"))
    carpeta_yaml = Path(args.data).resolve().parent
    base = Path(config["path"]) if config.get("path") else carpeta_yaml
    if not base.is_absolute():
        base = (carpeta_yaml / base).resolve()
    imagenes = sorted(
        p
        for p in (base / config[args.split]).glob("*.*")
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp"}
    )
    if not imagenes:
        raise SystemExit(f"No se encontraron imágenes en {base / config[args.split]}")
    tiempos = []
    modelo.predict(str(imagenes[0]), device=args.dispositivo, verbose=False)  # calentamiento
    with open(salida / "tiempos_inferencia.csv", "w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        escritor.writerow(["imagen", "inferencia_ms"])
        for img in imagenes:
            t0 = time.perf_counter()
            modelo.predict(str(img), imgsz=args.imgsz, device=args.dispositivo, verbose=False)
            ms = (time.perf_counter() - t0) * 1000
            tiempos.append(ms)
            escritor.writerow([img.name, f"{ms:.2f}"])

    p95 = statistics.quantiles(tiempos, n=20)[18] if len(tiempos) >= 20 else max(tiempos)
    resumen = {
        "mAP50": round(map50, 4),
        "recall": round(recall, 4),
        "precision": round(precision, 4),
        "inferencia_ms_media": round(statistics.mean(tiempos), 2),
        "inferencia_ms_p95": round(p95, 2),
        "imagenes": len(tiempos),
        "conjunto": "validación" if args.split == "val" else "prueba" if args.split == "test" else args.split,
        "cumple_mAP": map50 > META_MAP,
        "cumple_recall": recall > META_RECALL,
        "cumple_inferencia": p95 <= META_INFERENCIA_MS,
    }
    texto = json.dumps(resumen, indent=2, ensure_ascii=False)
    (salida / "resumen_evaluacion.json").write_text(texto, encoding="utf-8")
    if args.metricas:
        Path(args.metricas).parent.mkdir(parents=True, exist_ok=True)
        Path(args.metricas).write_text(texto, encoding="utf-8")
    print(json.dumps(resumen, indent=2))
    return 0 if all(v for k, v in resumen.items() if k.startswith("cumple")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
