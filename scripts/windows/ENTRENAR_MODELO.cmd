@echo off
rem Entrena YOLOv8n con datasets\laksdata_yolo y luego evalua el modelo (KPI 1).
title Bfish - Entrenar modelo YOLOv8
cd /d "%~dp0..\.."
set PYTHONUTF8=1
set DISP=cpu
where nvidia-smi >nul 2>&1 && set DISP=0
echo Entrenando con datasets\laksdata_yolo (dispositivo %DISP%). Puede tardar una a dos horas.
".venv\Scripts\python.exe" vision\entrenamiento\entrenar.py --data datasets\laksdata_yolo\data.yaml --modelo yolov8n.pt --epocas 60 --lote 8 --dispositivo %DISP% --destino vision\modelos\best.pt
if errorlevel 1 goto fin
call "%~dp0EVALUAR_MODELO.cmd" sin_pausa
:fin
pause
