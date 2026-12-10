@echo off
rem Descarga la ultima version del prototipo desde GitHub.
title Bfish - Actualizar prototipo
cd /d "%~dp0..\.."
git pull --ff-only
echo.
echo Listo. La base de datos se actualiza sola al iniciar la demo.
echo Si la demo avisa que la base tiene el modelo anterior, ejecute REINICIAR_DATOS_DEMO.cmd una vez.
timeout /t 8
