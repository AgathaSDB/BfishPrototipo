@echo off
rem Descarga la ultima version del prototipo desde GitHub.
title Bfish - Actualizar prototipo
cd /d "%~dp0..\.."
git pull --ff-only
echo.
echo Listo. La base de datos se actualiza sola al iniciar la demo.
timeout /t 8
