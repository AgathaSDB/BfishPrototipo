@echo off
rem Detiene la demo del prototipo Bfish (backend Django y motor de vision).
title Bfish - Detener demo
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and ($_.CommandLine -like '*bfish_vision*' -or $_.CommandLine -like '*manage.py runserver*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host ('Detenido: ' + $_.ProcessId) }"
echo Demo detenida. Ya puede cerrar las ventanas de PowerShell.
timeout /t 5 >nul
