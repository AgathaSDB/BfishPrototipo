# Uso del dataset público LaksData en el prototipo Bfish

> **Dataset de la etapa inicial (pre-entrenamiento).** LaksData es el dataset con que se entrenó el modelo
> vigente del prototipo (`vision/modelos/best.pt`, 04/12/2026). No es el dataset definitivo: el modelo final
> debe reentrenarse y evaluarse con imágenes propias de Procesadora Bfish, que no se publican en este
> repositorio por confidencialidad (ver la sección «Datos» del README).

**Fuente:** Singh, A. P., Fenelon, M. A. A., Wold, J. P. y Leite, A. C. (2026). *LaksData: Comprehensive
database of salmon fillets images for use in vision-based food automation applications.* Data in Brief, 66.
https://doi.org/10.1016/j.dib.2026.112771 — Verificar la licencia de los archivos en DataverseNO antes de
redistribuirlos. El dataset **no** se versiona en este repositorio (`datasets/` está en `.gitignore`).

## Qué se aprovecha

| Contenido de LaksData | Uso en Bfish |
|---|---|
| 712 fotos RGB de la cinta en planta (640×480, una pieza por foto) | Clase `filete` (cajas generadas automáticamente por color) |
| 28 fotos etiquetadas en VIA: `blood`, `melanin` | `blood` → `hematoma`, `melanin` → `descoloracion` |
| Etiqueta `belly` | Se descarta (no es un defecto) |
| 4 fotos con manchas sin etiqueta (test de los autores) | Se excluyen, para no enseñar manchas como fondo |
| 60 fotos de laboratorio NMBU | Solo entrenamiento (otro fondo e iluminación) |
| Imágenes multiespectrales Sequoia y ROS bags | No se usan (cámara RGB en Bfish) |

No contiene ejemplos de `espina` ni `anomalia_corte`: esas clases deben venir de capturas propias.

## Paso a paso (Windows)

```powershell
cd $env:USERPROFILE\BfishPrototipo
.venv\Scripts\activate

# 1. Convertir LaksData al formato YOLO (≈1 min)
python vision\entrenamiento\preparar_laksdata.py --origen "$env:USERPROFILE\Downloads\Dataset_Salmon" `
       --destino datasets\laksdata_yolo

# 2. Agregar 150 imágenes de entrenamiento con hematomas sintéticos
python vision\entrenamiento\aumentar_hematomas.py --dataset datasets\laksdata_yolo --cantidad 150

#    Revisar etiquetas en datasets\laksdata_yolo\vista_previa y vista_previa_hematomas
#    (en el notebook se guardaron en resultados_modelo\dataset)

# 3. Instalar YOLOv8 + PyTorch (una vez, ~2 GB)
pip install -r vision\requirements.txt

# 4 y 5. Entrenar y evaluar con doble clic (detecta la GPU NVIDIA si existe):
#    scripts\windows\ENTRENAR_MODELO.cmd   -> vision\modelos\best.pt + resultados_modelo\entrenamiento
#    scripts\windows\EVALUAR_MODELO.cmd    -> resultados_modelo\evaluacion + KPI 1 en «Reportes»
#    Las métricas sobre validación son referenciales, NO son la evidencia del KPI 1.

# 6. Probar el prototipo con el modelo y la cámara del teléfono (doble clic)
scripts\windows\DEMO_TELEFONO.cmd
```

## Consideraciones para la tesis

* **Pre-entrenamiento, no validación final.** Con 11 manchas de sangre y 16 de melanina el modelo aprende
  bien a localizar filetes, pero los defectos requieren cientos de ejemplos propios.
* **Sin fuga de datos.** El KPI 1 (mAP > 88 %, Recall > 85 %) se mide solo con imágenes de Bfish que no
  se usaron en el entrenamiento. Por eso el script no genera split de prueba.
* **Cambio de dominio.** LaksData usa una cámara RealSense de 640×480 con iluminación de otra planta; la
  propuesta usa Basler 12 MP con campana LED. Tras capturar datos propios, reentrenar partiendo de
  `vision\modelos\best.pt` (`--modelo vision\modelos\best.pt`).
* **Hematomas sintéticos.** `aumentar_hematomas.py` pinta de 1 a 3 manchas por filete (tono púrpura a
  rojo oscuro, borde difuso, 20–90 px) sobre copias de fotos de entrenamiento, imitando las 11 manchas
  reales del dataset. Solo se agregan a `train`; la validación es 100 % real. Declararlo en la tesis como
  aumento de datos sintético y medir el desempeño final únicamente con hematomas reales.
