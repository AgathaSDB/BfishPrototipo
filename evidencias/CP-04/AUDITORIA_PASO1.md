# CP-04, Paso 1: auditoría del dataset y del modelo (solo lectura)

Fecha: 10-12-2026. Auditoría hecha sobre los archivos del notebook del equipo, sin evaluar ni reentrenar. Ningún archivo se modificó.

## Origen de las imágenes

* `datasets/laksdata_yolo` se generó con `preparar_laksdata.py` a partir de la carpeta `Downloads\Dataset_Salmon`.
* `Dataset_Salmon` tiene la estructura del dataset público LaksData (carpetas `Data_in_brief_paper_data_processing`, `Images_of_the_Salmon_fillets/Images_from_D435_RGB_camera/Collected_in_Lerøy` y `Collected_in_NMBU_Lab`). El encabezado del script lo identifica como LaksData (Singh et al., Data in Brief 66, 2026, doi:10.1016/j.dib.2026.112771), con fotos de la planta Lerøy (Noruega) y del laboratorio NMBU.
* En el proyecto no hay imágenes tomadas en Procesadora Bfish. Esto contradice la premisa del informe (600 imágenes originales de Bfish).

## Particiones (data.yaml)

| Partición | Imágenes | Detalle |
|---|---|---|
| train | 776 | 566 `laks_color_img_*` (Lerøy), 60 `lakslab_color_img_*` (laboratorio NMBU) y 150 `laks_hem_color_img_*` (con hematomas sintéticos) |
| val | 142 | 142 `laks_color_img_*` (Lerøy) |
| test | 0 | No existe. El data.yaml solo define `train` y `val` |

Imágenes originales en total: 768 (626 en train y 142 en val). El aumento de datos son las 150 imágenes con hematomas sintéticos, todas en train (ninguna en val). La partición se hizo por imagen al azar (80/20, semilla fija), respetando la partición de los autores para las fotos con manchas, no por lotes completos.

## Clases

* data.yaml: 0 filete, 1 hematoma, 2 espina, 3 anomalia_corte, 4 descoloracion.
* `best.pt` (`model.names`, leído del checkpoint): filete, hematoma, espina, anomalia_corte, descoloracion. Coinciden con el data.yaml.
* Frente al informe: los 4 defectos existen por nombre, más la clase `filete` (la pieza). Pero `espina` y `anomalia_corte` tienen 0 ejemplos etiquetados en train y en val: el modelo no aprendió a detectarlas.

## Distribución por clase

| Clase | train: imágenes / instancias | val: imágenes / instancias |
|---|---|---|
| filete | 775 / 775 | 142 / 142 |
| hematoma | 158 / 307 (150 imágenes son sintéticas: quedan 8 imágenes reales) | 3 / 3 |
| espina | 0 / 0 | 0 / 0 |
| anomalia_corte | 0 / 0 | 0 / 0 |
| descoloracion | 13 / 13 | 3 / 3 |
| Conformes (solo filete, sin defecto) | 604 imágenes | 136 imágenes |
| Sin etiqueta | 0 sin archivo, 1 archivo vacío | 0 |

## Fuga de datos

* Hash MD5 de todas las imágenes: 0 repetidas entre train y val y 0 repetidas dentro de una misma partición.
* Nombres base antes de `.rf.`: no hay sufijos de Roboflow; 0 nombres repetidos entre particiones.
* No se puede descartar fuga por similitud (fotos distintas del mismo filete), porque la partición fue por imagen y no por lote.

## Entrenamiento de best.pt

* Archivo `vision/modelos/best.pt`, 6.497.443 bytes, guardado el 04-12-2026 a las 02:21 (fecha dentro del checkpoint), Ultralytics 8.4.226.
* Corrida `filetes-2` (`resultados_modelo/entrenamiento/con_hematomas_sinteticos/args.yaml`): modelo base yolov8n.pt, 60 épocas, imgsz 640, batch 8, patience 30, semilla 42, GPU 0. Duración registrada: 1.527,6 s (unos 25 minutos).
* `best.pt` se eligió con la partición val, por lo que evaluar el KPI 1 sobre val da un resultado optimista.

## GPU

`torch.cuda.is_available()` = True, NVIDIA GeForce GTX 1650 (4.096 MiB), PyTorch 2.6.0 con CUDA 12.4 (`evidencias/entorno/entorno.txt`).

## Caso

**Caso B**: no existe partición test. Además hay un problema de clases cercano al caso C: espina y anomalía de corte no tienen ejemplos, y las imágenes no son de Bfish.

Con los datos disponibles no se puede armar el test que describe el informe (100 imágenes originales, 20 por categoría): solo hay 11 imágenes reales con hematoma (8 en train y 3 en val), 16 con descoloración (13 y 3) y ninguna con espina o anomalía de corte.
