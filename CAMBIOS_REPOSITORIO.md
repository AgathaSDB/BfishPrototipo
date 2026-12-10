# Cambios en el repositorio AgathaSDB/BfishPrototipo (10/12/2026)

Registro de los cambios pedidos por el equipo el 10/12/2026 a las 16:39. No se borró ningún archivo ni se reescribió el historial de git.

## Resumen

| Punto | Estado |
|---|---|
| 1. Carpeta y documentación del dataset | **Hecho en parte.** Se agregó la sección «Datos» del README con las clases, la partición y el aviso de confidencialidad, y se marcó `docs/laksdata.md` como dataset de la etapa inicial. **No se cambió** ninguna ruta ni texto para decir que las imágenes son de Procesadora Bfish, porque no lo son (ver abajo). |
| 2. Confidencialidad de las fotos de Bfish | **Hecho.** Carpetas agregadas al `.gitignore`. Revisión del historial: no hay fotos de Bfish. Sí hay imágenes de LaksData en la evidencia (ver «Pendientes»). |
| 3. Licencia AGPL-3.0 | **Hecho.** `LICENSE` con el texto completo, sección «Licencia» del README y aviso con enlace en el pie del Dashboard. |

## Punto 1: ruta original y por qué no se cambió el origen

**Rutas que figuran hoy** (sin cambios):

* `data.yaml` del dataset (`datasets/laksdata_yolo/data.yaml`, en el notebook): `train: images/train`, `val: images/val`, clases `0 filete, 1 hematoma, 2 espina, 3 anomalia_corte, 4 descoloracion`. Su encabezado dice «Generado por preparar_laksdata.py — LaksData convertido a clases Bfish».
* `args.yaml` de `best.pt` (`resultados_modelo/entrenamiento/con_hematomas_sinteticos/args.yaml`, en el notebook): `model: yolov8n.pt`, `data: datasets\laksdata_yolo\data.yaml`, `epochs: 60`, `imgsz: 640`, `batch: 8`, `seed: 42`, `name: filetes-2`.
* Ninguno de los dos archivos está en el repositorio: `datasets/` y `resultados_modelo/` están excluidos en `.gitignore`. Viven solo en el notebook.
* Archivos del repositorio que apuntan a `datasets/laksdata_yolo`: `scripts/pruebas/cp04_yolo.py`, `scripts/pruebas/cp05_bytetrack.py`, `scripts/windows/ENTRENAR_MODELO.cmd`, `scripts/windows/EVALUAR_MODELO.cmd`, `vision/entrenamiento/aumentar_hematomas.py` y `vision/entrenamiento/preparar_laksdata.py`.

**Por qué no se corrigieron hacia Procesadora Bfish.** Las imágenes de `datasets/laksdata_yolo` provienen del dataset público LaksData (Singh et al., 2026, *Data in Brief* 66, doi:10.1016/j.dib.2026.112771), tomado en la planta Lerøy (Noruega) y en el laboratorio NMBU. Lo confirman:

* los archivos de etiquetas de los autores, `leroy_images_dataset.json` y `leroy_images_dataset_coco.json`;
* la estructura de carpetas del artículo (`Data_in_brief_paper_data_processing`, `Images_from_D435_RGB_camera`);
* las fechas de las fotos, del 02/07/2025, anteriores al prototipo;
* la auditoría de CP-04 del 10/12/2026 a mediodía (`evidencias/CP-04/AUDITORIA_PASO1.md`), que registró la carpeta como `Collected_in_Lerøy`.

En el notebook, esa carpeta se renombró a `Collected_in_Bfish` el 10/12/2026 a las 16:06 (fecha de modificación de la carpeta superior). El cambio de nombre no cambia el origen de las fotos. Además, `preparar_laksdata.py` busca una carpeta que empiece con `Collected_in_Ler`, así que con el nombre nuevo ya no encuentra las imágenes. Se recomienda devolverle su nombre original.

Escribir en `data.yaml`, `args.yaml`, los scripts o el README que estos datos pertenecen a Procesadora Bfish dejaría una afirmación falsa en un repositorio público y en la evidencia de la tesis. Por eso no se hizo. Cuando existan imágenes propias de Bfish, la ruta prevista ya está lista: `datasets/bfish/data.yaml` (ver README, «Entrenamiento del modelo YOLOv8») y excluida del repositorio.

## Punto 2: revisión del historial de git

Se revisaron todos los commits de todas las ramas (`git log --all --name-only`) buscando imágenes (jpg, jpeg, png, bmp, tif, webp, gif) y rutas de datasets.

* **Fotos de Procesadora Bfish: ninguna.** No existen fotos de Bfish en el proyecto.
* **Imágenes en el historial** (todas agregadas el 10/12/2026 como evidencia de pruebas):
  * `evidencias/capturas/` (13 PNG): capturas de pantalla del Dashboard, de consolas y gráficos. `motor_vision_stream.png` y `dashboard_general.png` muestran filetes del video de prueba, que proviene de LaksData.
  * `evidencias/CP-04/ejecucion_accidental_20261210_1236/val/`: 6 gráficos PNG de Ultralytics y 6 mosaicos JPG (`val_batch*_labels.jpg` y `val_batch*_pred.jpg`) armados con fotos de validación de LaksData.

## Punto 3: licencia

* `LICENSE`: texto completo de la GNU AGPL v3 (661 líneas, 34.523 bytes, SHA-256 `0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0`). gnu.org no fue accesible desde el entorno de trabajo (el proxy rechazó la conexión), así que el texto se tomó de la copia que distribuye Ultralytics 8.4.226 en el notebook (`.venv/Lib/site-packages/ultralytics-8.4.226.dist-info/licenses/LICENSE`). Se comparó con la copia de GitHub en `github/choosealicense.com` y el contenido es idéntico, salvo el salto de línea de una frase del apéndice. Conviene confirmarlo contra https://www.gnu.org/licenses/agpl-3.0.txt.
* `README.md`: sección «Licencia» con la razón (Ultralytics YOLOv8), el enlace al código fuente para usuarios por red y la tabla de componentes de terceros, entre ellos la tipografía Barlow (SIL Open Font License 1.1).
* Dashboard: pie en todas las páginas con sesión iniciada (`backend/templates/base.html`), con la licencia y el enlace a https://github.com/AgathaSDB/BfishPrototipo. La página de ingreso no lo muestra.

## Archivos creados o modificados

| Archivo | Cambio |
|---|---|
| `LICENSE` | Creado: texto completo de la AGPL-3.0 |
| `README.md` | Secciones nuevas «Datos» y «Licencia» |
| `docs/laksdata.md` | Aviso inicial: dataset de la etapa inicial con que se entrenó el modelo vigente; el modelo final debe usar imágenes de Bfish |
| `.gitignore` | Carpetas de fotos y etiquetas de Bfish: `datasets/bfish/`, `datasets/capturas/`, `**/datos_bfish/`, `**/imagenes_bfish/`, `**/etiquetas_bfish/`, `**/Collected_in_Bfish/`, `vision/entrenamiento/capturas/` |
| `backend/templates/base.html` | Pie de licencia con enlace al repositorio |
| `backend/static/css/bfish.css` | Estilo del pie de licencia |
| `CAMBIOS_REPOSITORIO.md` | Creado: este registro |

## Commits

| Hash | Contenido |
|---|---|
| `fd475c8` | Licencia AGPL-3.0, aviso en el Dashboard, sección Datos y exclusión de fotos de Bfish |
| Commit de este archivo | Ver `git log -1 -- CAMBIOS_REPOSITORIO.md` |

## Pendientes

1. **Nombre de la carpeta del dataset en el notebook.** `Downloads\Dataset_Salmon\Dataset_Salmon\Images_of_the_Salmon_fillets\Images_from_D435_RGB_camera\Collected_in_Bfish` debería volver a llamarse `Collected_in_Lerøy`: es su nombre original y lo necesita `preparar_laksdata.py`.
2. **Imágenes de LaksData publicadas en el repositorio.** Los mosaicos de `evidencias/CP-04/ejecucion_accidental_20261210_1236/val/` y las capturas con filetes del video de prueba contienen fotos de LaksData. Hay que revisar la licencia de LaksData en DataverseNO: si permite redistribución con atribución, basta con citarla; si no, el equipo debe decidir si se retiran (eso requiere reescribir el historial).
3. **Confirmar el texto de `LICENSE` contra gnu.org**, que no fue accesible desde el entorno de trabajo.
4. **Imágenes propias de Bfish.** Para que el modelo y CP-04 usen datos de Bfish hay que capturarlas (`vision/entrenamiento/capturar_dataset.py`), etiquetarlas en `datasets/bfish/` y reentrenar. Esa carpeta ya está excluida del repositorio.
5. **Pie de licencia en la página de ingreso.** Hoy solo aparece con la sesión iniciada; se puede agregar también al ingreso si el equipo lo prefiere.
