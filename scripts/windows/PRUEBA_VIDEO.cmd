@echo off
rem Demo con un video corto de filetes (vision\videos\prueba_defectos.mp4), sin camara.
title Bfish - Demo con video de prueba
cd /d "%~dp0..\.."
if not exist "vision\videos\prueba_defectos.mp4" (
  echo No se encontro vision\videos\prueba_defectos.mp4
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0iniciar_demo.ps1" -Fuente "%CD%\vision\videos\prueba_defectos.mp4" -Detector yolo
pause
