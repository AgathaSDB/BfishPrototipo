@echo off
setlocal
title Bfish - Demo con la webcam USB
cd /d "%~dp0..\.."
rem Indice de la webcam USB segun LISTAR_CAMARAS.cmd (0 = camara integrada del notebook).
set INDICE=1
set DETECTOR=simulado
if exist "vision\modelos\best.pt" set DETECTOR=yolo
echo Camara: webcam USB (indice %INDICE%)
echo Detector: %DETECTOR%
echo Si la imagen no es la de la webcam USB, ejecute LISTAR_CAMARAS.cmd y cambie INDICE en este archivo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_demo.ps1" -Camara webcam -IndiceWebcam %INDICE% -Detector %DETECTOR%
pause
