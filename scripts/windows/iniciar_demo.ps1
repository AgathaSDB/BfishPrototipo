<#
  Inicia la demo local del prototipo Bfish en Windows: abre dos ventanas
  (backend Django y motor de vision) y el navegador en http://localhost:8000.

  Uso:
    powershell -ExecutionPolicy Bypass -File scripts\windows\iniciar_demo.ps1
    ... -Camara telefono -TelefonoIp 192.168.0.10  # camara del telefono (DroidCam)
    ... -Camara webcam                             # webcam del computador
    ... -Camara webcam -IndiceWebcam 1             # webcam USB externa (ver LISTAR_CAMARAS.cmd)
    ... -Fuente sintetica -Detector simulado       # cinta simulada, sin camara
    ... -Fuente C:\videos\cinta.mp4                # archivo de video
  Con -Fuente auto (por defecto) la camara se elige tambien desde el Dashboard
  (panel "Camara", disponible para operario y supervisor) y se puede cambiar sin reiniciar.
  Doble clic: scripts\windows\DEMO_TELEFONO.cmd o scripts\windows\DEMO_WEBCAM.cmd
    ... -ProbDefecto 0.1                           # mas defectos en la simulacion
    ... -Detector yolo -Pesos vision\modelos\best.pt   # cuando tengan el modelo entrenado
    ... -BaseDatos sqlite                          # sin Docker (por defecto: PostgreSQL 16 en Docker)
#>
param(
    [string]$Fuente = "auto",
    [ValidateSet("", "telefono", "webcam", "iphone")][string]$Camara = "",
    [Alias("IphoneIp")][string]$TelefonoIp = "",
    [ValidateSet("simulado", "yolo")][string]$Detector = "simulado",
    [string]$Pesos = "modelos\best.pt",
    [double]$ProbDefecto = 0.05,
    [ValidateSet("postgres", "sqlite")][string]$BaseDatos = "postgres",
    [ValidateRange(0, 9)][int]$IndiceWebcam = 0,
    [switch]$Mostrar
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$VPy = Join-Path $Raiz ".venv\Scripts\python.exe"
if (-not (Test-Path $VPy)) {
    throw "No existe .venv. Ejecute primero scripts\windows\instalar.ps1"
}

# Librerias del frontend y tipografia (solo descarga lo que falte).
& $VPy (Join-Path $Raiz "scripts\descargar_estaticos.py") | Out-Null

# Variables de entorno de la demo: se definen en este proceso y las ventanas
# hijas las heredan (pasarlas dentro de -Command perdia las comillas en Windows).
$env:DB_ENGINE = $BaseDatos
if ($BaseDatos -eq "postgres") {
    # PostgreSQL 16 en Docker (docker-compose.bd.yml), como en la Capa 4 del informe.
    $env:POSTGRES_HOST = "127.0.0.1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "postgres.ps1")
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "La demo no se inicio porque PostgreSQL no esta disponible." -ForegroundColor Red
        Read-Host "Presione Enter para cerrar"
        exit 1
    }
}
$env:DJANGO_DEBUG = "true"
$env:STREAM_URL = "http://localhost:8001/stream.mjpg"

# Base de datos al dia (nuevas tablas o columnas) y camara inicial.
Push-Location (Join-Path $Raiz "backend")
& $VPy manage.py verificar_esquema
if ($LASTEXITCODE -ne 0) {
    Pop-Location
    Write-Host ""
    Write-Host "La demo no se inicio: primero ejecute REINICIAR_DATOS_DEMO.cmd." -ForegroundColor Red
    Read-Host "Presione Enter para cerrar"
    exit 1
}
& $VPy manage.py migrate --noinput | Out-Null
# Base nueva (por ejemplo, la primera vez con PostgreSQL): usuarios demo e historial.
& $VPy manage.py preparar_demo
if ($Camara -ne "") {
    $argsCamara = @("manage.py", "configurar_camara", "--fuente", $Camara)
    if ($TelefonoIp -ne "") { $argsCamara += @("--direccion", $TelefonoIp) }
    & $VPy @argsCamara
}
Pop-Location

# Ventana 1: backend Django (Daphne) en http://localhost:8000
$cmdBackend = "`$host.UI.RawUI.WindowTitle='Bfish - Backend Django'; & '$VPy' manage.py runserver 8000"
Start-Process powershell -WorkingDirectory (Join-Path $Raiz "backend") -ArgumentList "-NoExit", "-Command", $cmdBackend

# Espera a que el backend responda (hasta 60 s) antes de abrir el navegador.
$listo = $false
for ($i = 0; $i -lt 60 -and -not $listo; $i++) {
    Start-Sleep -Seconds 1
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/salud/" -UseBasicParsing -TimeoutSec 2
        $listo = $r.StatusCode -eq 200
    } catch { }
}
if (-not $listo) {
    Write-Host "El backend no respondio en 60 s. Revise la ventana 'Bfish - Backend Django'." -ForegroundColor Red
}

# Ventana 2: motor de vision (envia por HTTP al backend y publica MJPEG en :8001)
$extra = ""
if ($Mostrar) { $extra = "--mostrar" }
$cmdVision = "`$host.UI.RawUI.WindowTitle='Bfish - Motor de vision'; " +
             "& '$VPy' -m bfish_vision --fuente '$Fuente' --detector $Detector --pesos '$Pesos' " +
             "--webcam $IndiceWebcam --transporte http --prob-defecto $ProbDefecto --telemetria logs\telemetria.csv $extra"
Start-Process powershell -WorkingDirectory (Join-Path $Raiz "vision") -ArgumentList "-NoExit", "-Command", $cmdVision

Start-Sleep -Seconds 2
Start-Process "http://localhost:8000"

Write-Host "Demo iniciada." -ForegroundColor Green
Write-Host " 1. Ingrese como 'supervisor' (clave Bfish2026!)."
Write-Host " 2. Abra un turno marcando la verificacion optica."
Write-Host " 3. Observe los filetes y las alertas de retiro en el dashboard."
Write-Host "Para detener: cierre las dos ventanas de PowerShell o use scripts\windows\DETENER_DEMO.cmd."
