@echo off
rem CP-04: evaluacion YOLOv8 (KPI 1). Resultados en evidencias\CP-04
title Bfish - CP-04 deteccion YOLOv8
cd /d "%~dp0..\.."
set PYTHONUTF8=1
if not exist evidencias\CP-04 mkdir evidencias\CP-04
".venv\Scripts\python.exe" scripts\pruebas\cp04_yolo.py > evidencias\CP-04\salida_terminal.txt 2>&1
echo CODIGO_SALIDA=%ERRORLEVEL% >> evidencias\CP-04\salida_terminal.txt
type evidencias\CP-04\salida_terminal.txt
timeout /t 15
