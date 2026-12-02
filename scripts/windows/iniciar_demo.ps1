<#
  Inicia la demo local del prototipo Bfish en Windows: abre dos ventanas
  (backend Django y motor de vision) y el navegador en http://localhost:8000.

  Uso:
    powershell -ExecutionPolicy Bypass -File scripts\windows\iniciar_demo.ps1
    ... -Fuente 0                                  # webcam del notebook o camara virtual
    ... -Fuente http://192.168.1.20:4747/video     # iPhone transmitiendo por WiFi
    ... -Fuente C:\videos\cinta.mp4                # archivo de video
    ... -ProbDefecto 0.1                           # mas defectos en la simulacion
    ... -Detector yolo -Pesos vision\modelos\best.pt   # cuando tengan el modelo entrenado
#>
param(
    [string]$Fuente = "sintetica",
    [ValidateSet("simulado", "yolo")][string]$Detector = "simulado",
    [string]$Pesos = "modelos\best.pt",
    [double]$ProbDefecto = 0.05,
    [switch]$Mostrar
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VPy = Join-Path $Raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $VPy)) {
    throw "No existe .venv. Ejecute primero scripts\windows\instalar.ps1"
}

$entorno = '$env:PYTHONUTF8="1"; $env:DB_ENGINE="sqlite"; $env:DJANGO_DEBUG="true"; ' +
           '$env:STREAM_URL="http://localhost:8001/stream.mjpg";'

# Ventana 1: backend Django (Daphne) en http://localhost:8000
$cmdBackend = "$entorno Set-Location '$Raiz\backend'; " +
              "`$host.UI.RawUI.WindowTitle='Bfish - Backend Django'; & '$VPy' manage.py runserver 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmdBackend

Start-Sleep -Seconds 4

# Ventana 2: motor de vision (envia por HTTP al backend y publica MJPEG en :8001)
$extra = ""
if ($Mostrar) { $extra = "--mostrar" }
$cmdVision = "`$env:PYTHONUTF8='1'; Set-Location '$Raiz\vision'; `$host.UI.RawUI.WindowTitle='Bfish - Motor de vision'; " +
             "& '$VPy' -m bfish_vision --fuente '$Fuente' --detector $Detector --pesos '$Pesos' " +
             "--transporte http --prob-defecto $ProbDefecto $extra"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmdVision

Start-Sleep -Seconds 3
Start-Process "http://localhost:8000"

Write-Host "Demo iniciada." -ForegroundColor Green
Write-Host " 1. Ingrese como 'supervisor' (clave Bfish2026!)."
Write-Host " 2. Abra un turno marcando la verificacion optica."
Write-Host " 3. Observe los filetes y las alertas de retiro en el dashboard."
Write-Host "Para detener: cierre las dos ventanas de PowerShell."
