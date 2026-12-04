@echo off
title Bfish - Demo con la camara del iPhone
cd /d "%~dp0..\.."
echo.
echo  Demo del prototipo Bfish con la camara del iPhone
echo  -------------------------------------------------
echo  1. Abra en el iPhone la app de camara por WiFi (por ejemplo DroidCam).
echo  2. Conecte el iPhone y este notebook a la misma red WiFi.
echo  3. Escriba la direccion que muestra la app, por ejemplo http://192.168.1.20:4747/video
echo.
set /p FUENTE=Direccion del video del iPhone: 
if "%FUENTE%"=="" (
  echo No se ingreso una direccion. Cierre esta ventana e intente de nuevo.
  pause
  exit /b 1
)
set DETECTOR=simulado
if exist "vision\modelos\best.pt" set DETECTOR=yolo
echo Detector: %DETECTOR%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_demo.ps1" -Fuente "%FUENTE%" -Detector %DETECTOR%
pause
