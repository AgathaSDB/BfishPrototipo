"""CP-04: evaluación de detección YOLOv8 (KPI 1).

Equivale a:
    yolo val model=vision/modelos/best.pt data=datasets/laksdata_yolo/data.yaml \
        split=val iou=0.5 plots=True save_json=True

El informe pide `split=test` con 100 imágenes originales de Bfish; ese conjunto
no existe en el prototipo, por lo que se evalúa el split `val` del dataset
LaksData (carpeta Dataset_Salmon). Se usan los parámetros por defecto de
validación de Ultralytics (conf=0.001) y se reporta el umbral usado.

Salida en evidencias/CP-04: carpeta val/ de Ultralytics (matriz de confusión,
curvas PR, F1, P y R, predictions.json), metricas_por_clase.csv, resumen.json
y gpu.txt (nvidia-smi).
"""

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--pesos", default=str(RAIZ / "vision" / "modelos" / "best.pt"))
    p.add_argument("--data", default=str(RAIZ / "datasets" / "laksdata_yolo" / "data.yaml"))
    p.add_argument("--split", default="val")
    p.add_argument("--salida", default=str(RAIZ / "evidencias" / "CP-04"))
    p.add_argument("--dispositivo", default="0")
    args = p.parse_args()

    import torch
    from ultralytics import YOLO

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used", "--format=csv"],
        capture_output=True,
        text=True,
    )
    (salida / "gpu.txt").write_text(gpu.stdout or gpu.stderr, encoding="utf-8")

    modelo = YOLO(args.pesos)
    res = modelo.val(
        data=args.data,
        split=args.split,
        iou=0.5,
        plots=True,
        save_json=True,
        device=args.dispositivo if torch.cuda.is_available() else "cpu",
        project=str(salida.resolve()),
        name="val",
        exist_ok=True,
    )
    nombres = res.names
    filas = []
    for i, c in enumerate(res.box.ap_class_index):
        p_, r_, ap50, ap = res.box.class_result(i)
        filas.append(
            {
                "clase": nombres[int(c)],
                "precision": round(float(p_), 4),
                "recall": round(float(r_), 4),
                "mAP50": round(float(ap50), 4),
                "mAP50_95": round(float(ap), 4),
            }
        )
    with (salida / "metricas_por_clase.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), delimiter=";")
        w.writeheader()
        w.writerows(filas)
    resumen = {
        "pesos": args.pesos,
        "data": args.data,
        "split": args.split,
        # El validador de Ultralytics usa conf=0.001 cuando no se indica otro valor.
        "umbral_confianza_val": 0.001,
        "iou_nms": 0.5,
        "precision": round(float(res.box.mp), 4),
        "recall": round(float(res.box.mr), 4),
        "mAP50": round(float(res.box.map50), 4),
        "mAP50_95": round(float(res.box.map), 4),
        "velocidad_ms_por_imagen": {k: round(v, 2) for k, v in res.speed.items()},
        "dispositivo": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
        "por_clase": filas,
    }
    (salida / "resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
