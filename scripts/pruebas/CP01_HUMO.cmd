@echo off
rem CP-01 Prueba de humo: arranque en frio cronometrado (ver cp01_humo.ps1).
title Bfish - CP-01 Prueba de humo
cd /d "%~dp0..\.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0cp01_humo.ps1"
echo.
echo Evidencia guardada en evidencias\CP-01
timeout /t 120
