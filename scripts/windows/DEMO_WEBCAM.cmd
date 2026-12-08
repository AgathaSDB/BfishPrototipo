@echo off
setlocal
title Bfish - Demo con la webcam del computador
cd /d "%~dp0..\.."
set DETECTOR=simulado
if exist "vision\modelos\best.pt" set DETECTOR=yolo
echo Camara: webcam del computador
echo Detector: %DETECTOR%
echo Puede cambiar a la camara del telefono en el panel "Camara" del Dashboard.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_demo.ps1" -Camara webcam -Detector %DETECTOR%
pause
