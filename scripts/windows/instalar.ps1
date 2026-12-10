<#
  Instalador del prototipo Bfish para Windows 10/11 (modo demo local, sin Docker).

  Uso (PowerShell, NO es necesario abrirlo como administrador):
    irm https://raw.githubusercontent.com/AgathaSDB/BfishPrototipo/main/scripts/windows/instalar.ps1 | iex

  O, si ya descargo el repositorio:
    powershell -ExecutionPolicy Bypass -File scripts\windows\instalar.ps1 [-ConYolo]

  Que hace:
    1. Instala Git y Python 3.12 con winget (solo si faltan).
    2. Clona el repositorio en %USERPROFILE%\BfishPrototipo (si no se ejecuta desde el).
    3. Crea el entorno virtual .venv e instala las dependencias.
    4. Descarga Bootstrap y la tipografia, crea la base SQLite, los usuarios demo e historial de ejemplo.
#>
param(
    [switch]$ConYolo,
    [string]$Destino = "$env:USERPROFILE\BfishPrototipo"
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$Repo = "https://github.com/AgathaSDB/BfishPrototipo.git"

function Paso($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Ok($texto) { Write-Host "    $texto" -ForegroundColor Green }
function Tiene($cmd) { $null -ne (Get-Command $cmd -ErrorAction SilentlyContinue) }
function RecargarPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Ejecutar($exe, [string[]]$argumentos) {
    & $exe @argumentos
    if ($LASTEXITCODE -ne 0) { throw "Fallo: $exe $($argumentos -join ' ')" }
}
function InstalarConWinget($id, $nombre) {
    if (-not (Tiene "winget")) {
        throw "No se encontro winget. Instale '$nombre' manualmente y vuelva a ejecutar este script."
    }
    Paso "Instalando $nombre (winget: $id)"
    winget install --id $id -e --source winget --accept-package-agreements --accept-source-agreements
    RecargarPath
}

# ---------------------------------------------------------------- 1. Git
Paso "Verificando Git"
if (-not (Tiene "git")) { InstalarConWinget "Git.Git" "Git" }
if (-not (Tiene "git")) { $env:Path += ";$env:ProgramFiles\Git\cmd" }
Ok (git --version)

# ---------------------------------------------------------------- 2. Python 3.12
Paso "Verificando Python 3.12"
function Python312 {
    if (Tiene "py") {
        $anterior = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $v = & py -3.12 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $v) { return "$v".Trim() }
        } catch { } finally { $ErrorActionPreference = $anterior }
    }
    $candidato = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
    if (Test-Path $candidato) { return $candidato }
    return $null
}
$Python = Python312
if (-not $Python) {
    InstalarConWinget "Python.Python.3.12" "Python 3.12"
    $Python = Python312
}
if (-not $Python) { throw "No se pudo ubicar Python 3.12 tras la instalacion. Cierre y abra PowerShell y reintente." }
Ok "Python: $Python"

# ---------------------------------------------------------------- 3. Repositorio
Paso "Obteniendo el codigo"
$Raiz = $null
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "..\..\backend\manage.py"))) {
    $Raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
    Ok "Usando el repositorio existente: $Raiz"
} elseif (Test-Path (Join-Path $Destino "backend\manage.py")) {
    $Raiz = $Destino
    Push-Location $Raiz
    git pull --ff-only
    Pop-Location
    Ok "Repositorio actualizado: $Raiz"
} else {
    Ejecutar "git" @("clone", $Repo, $Destino)
    $Raiz = $Destino
    Ok "Clonado en $Raiz"
}
Set-Location $Raiz

# ---------------------------------------------------------------- 4. Entorno virtual
Paso "Creando entorno virtual (.venv)"
if (-not (Test-Path ".venv\Scripts\python.exe")) { Ejecutar $Python @("-m", "venv", ".venv") }
$VPy = Join-Path $Raiz ".venv\Scripts\python.exe"
Ejecutar $VPy @("-m", "pip", "install", "--upgrade", "pip", "--quiet")

Paso "Instalando dependencias del backend (Django, Channels, DRF, ReportLab...)"
Ejecutar $VPy @("-m", "pip", "install", "-r", "backend\requirements-dev.txt", "--quiet")

if ($ConYolo) {
    Paso "Instalando motor de vision completo (YOLOv8 + PyTorch, ~2 GB; puede tardar)"
    Ejecutar $VPy @("-m", "pip", "install", "-r", "vision\requirements.txt")
} else {
    Paso "Instalando motor de vision en modo demo (OpenCV + NumPy)"
    Ejecutar $VPy @("-m", "pip", "install", "-r", "vision\requirements-demo.txt", "--quiet")
}

# ---------------------------------------------------------------- 5. Datos de la demo
Paso "Descargando Bootstrap y la tipografia"
Ejecutar $VPy @("scripts\descargar_estaticos.py")

Paso "Creando base de datos PostgreSQL 16 (Docker), usuarios demo e historial de ejemplo"
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "postgres.ps1")
if ($LASTEXITCODE -eq 0) {
    $env:DB_ENGINE = "postgres"
    $env:POSTGRES_HOST = "127.0.0.1"
} else {
    Write-Host "Sin Docker: la demo usara SQLite (iniciar_demo.ps1 -BaseDatos sqlite)." -ForegroundColor Yellow
    $env:DB_ENGINE = "sqlite"
}
$env:DJANGO_DEBUG = "true"
Push-Location backend
Ejecutar $VPy @("manage.py", "migrate", "--noinput")
Ejecutar $VPy @("manage.py", "crear_usuarios_demo")
$turnos = & $VPy -c "import os,sys; os.environ.setdefault('DJANGO_SETTINGS_MODULE','bfish.settings'); import django; django.setup(); from calidad.models import LoteTurno; print(LoteTurno.objects.count())"
if ([int]$turnos -eq 0) { Ejecutar $VPy @("manage.py", "poblar_demo", "--turnos", "20") }
Pop-Location

Paso "Verificando con las pruebas del motor de vision"
Push-Location vision
Ejecutar $VPy @("-m", "pytest", "-q", "tests")
Pop-Location

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host " Instalacion completa en $Raiz" -ForegroundColor Green
Write-Host "==============================================================" -ForegroundColor Green
Write-Host " Iniciar la demo:"
Write-Host "   cd `"$Raiz`""
Write-Host "   powershell -ExecutionPolicy Bypass -File scripts\windows\iniciar_demo.ps1"
Write-Host ""
Write-Host " Con la camara del telefono (DroidCam por WiFi) o la webcam, doble clic en:"
Write-Host "   scripts\windows\DEMO_TELEFONO.cmd   o   scripts\windows\DEMO_WEBCAM.cmd"
Write-Host ""
Write-Host " Usuarios: operario / supervisor / admin   Contrasena: Bfish2026!"
