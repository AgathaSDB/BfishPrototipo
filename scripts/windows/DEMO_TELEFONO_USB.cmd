@echo off
setlocal EnableDelayedExpansion
rem Demo con la camara del telefono Android conectado por cable USB (DroidCam + adb).
rem Requisitos en el telefono: Depuracion USB activada y la app DroidCam abierta.
title Bfish - Demo con el telefono por USB
cd /d "%~dp0..\.."

rem Busca adb: herramientas del proyecto, PATH o el cliente de DroidCam para Windows.
set "ADB="
for %%A in ("herramientas\adb\adb.exe" "herramientas\platform-tools\adb.exe" "%ProgramFiles(x86)%\DroidCam\adb\adb.exe" "%ProgramFiles%\DroidCam\adb\adb.exe") do (
  if not defined ADB if exist "%%~A" set "ADB=%%~A"
)
if not defined ADB (
  where adb >nul 2>nul && set "ADB=adb"
)
if not defined ADB (
  echo No se encontro adb. Debe estar en herramientas\adb\adb.exe
  pause
  exit /b 1
)

echo Buscando el telefono conectado por USB...
"%ADB%" start-server >nul 2>nul
set "ESTADO="
for /f "skip=1 tokens=2" %%E in ('call "%ADB%" devices') do if not defined ESTADO set "ESTADO=%%E"
if "%ESTADO%"=="unauthorized" (
  echo El telefono pide autorizacion: acepte "Permitir depuracion USB" en la pantalla del telefono
  echo y vuelva a ejecutar este archivo.
  pause
  exit /b 1
)
if not "%ESTADO%"=="device" (
  echo No se detecto ningun telefono. Revise:
  echo  - que el cable sirva para datos y no solo para cargar
  echo  - que "Depuracion USB" este activada en Opciones de desarrollador
  pause
  exit /b 1
)

rem El puerto 4747 del telefono (DroidCam) queda disponible en este computador.
"%ADB%" forward tcp:4747 tcp:4747
if errorlevel 1 (
  echo No se pudo conectar con DroidCam por el cable.
  pause
  exit /b 1
)
echo Telefono conectado por USB. Deje la app DroidCam abierta en el telefono.

set DETECTOR=simulado
if exist "vision\modelos\best.pt" set DETECTOR=yolo
echo Detector: %DETECTOR%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_demo.ps1" -Camara telefono -TelefonoIp "http://127.0.0.1:4747/video" -Detector %DETECTOR%
pause
