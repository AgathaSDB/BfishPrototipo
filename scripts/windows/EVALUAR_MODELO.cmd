@echo off
rem Evalua vision\modelos\best.pt (mAP, recall, tiempos) y actualiza el KPI 1 en Reportes.
title Bfish - Evaluar modelo YOLOv8
cd /d "%~dp0..\.."
set PYTHONUTF8=1
set DISP=cpu
where nvidia-smi >nul 2>&1 && set DISP=0
".venv\Scripts\python.exe" vision\entrenamiento\evaluar.py --pesos vision\modelos\best.pt --data datasets\laksdata_yolo\data.yaml --split val --dispositivo %DISP% --salida resultados_modelo\evaluacion --metricas vision\modelos\metricas.json
if /i not "%~1"=="sin_pausa" pause
