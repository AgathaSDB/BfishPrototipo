@echo off
setlocal
title Bfish - Demo con la camara del telefono
cd /d "%~dp0..\.."
set "GUARDADA=vision\logs\ultima_camara.txt"
set "FUENTE=%~1"
if not "%FUENTE%"=="" goto normalizar

echo.
echo  Demo del prototipo Bfish con la camara del telefono
echo  ---------------------------------------------------
echo  1. Abra DroidCam en el telefono (telefono y notebook en la misma red WiFi).
echo  2. Escriba la IP que muestra la app, por ejemplo 192.168.0.10
echo     (tambien acepta la direccion completa http://192.168.0.10:4747/video)
set "ANTERIOR="
if exist "%GUARDADA%" set /p ANTERIOR=<"%GUARDADA%"
if defined ANTERIOR echo     Presione Enter para usar la ultima: %ANTERIOR%
echo.
set /p FUENTE=IP o direccion del telefono: 
if "%FUENTE%"=="" set "FUENTE=%ANTERIOR%"
if "%FUENTE%"=="" (
  echo No se ingreso una direccion. Cierre esta ventana e intente de nuevo.
  pause
  exit /b 1
)

:normalizar
rem Si solo se escribio la IP, se completa con el puerto y la ruta de DroidCam.
echo %FUENTE% | find "://" >nul
if errorlevel 1 set "FUENTE=http://%FUENTE%:4747/video"
if not exist vision\logs mkdir vision\logs
>"%GUARDADA%" echo %FUENTE%

set DETECTOR=simulado
if exist "vision\modelos\best.pt" set DETECTOR=yolo
echo Camara: telefono %FUENTE%
echo Si el telefono no funciona, cambie a la webcam en el panel "Camara" del Dashboard.
echo Detector: %DETECTOR%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_demo.ps1" -Camara telefono -TelefonoIp "%FUENTE%" -Detector %DETECTOR%
pause
