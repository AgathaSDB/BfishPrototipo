<#
  Deja PostgreSQL 16 listo para la demo: abre Docker Desktop si esta cerrado,
  levanta el contenedor bfish-postgres (docker-compose.bd.yml) y espera a que
  acepte conexiones. Termina con codigo 1 si no lo logra.

  Uso: powershell -ExecutionPolicy Bypass -File scripts\windows\postgres.ps1
       ... -Reiniciar   # borra el esquema de la demo y lo deja vacio
#>
param([switch]$Reiniciar)

# Continue: en Windows PowerShell 5.1 la salida de error de docker no debe cortar el script.
$ErrorActionPreference = "Continue"
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Compose = Join-Path $Raiz "docker-compose.bd.yml"

function Docker-Responde {
    & docker info *> $null
    return ($LASTEXITCODE -eq 0)
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "No se encontro Docker. Instale Docker Desktop para usar PostgreSQL." -ForegroundColor Red
    exit 1
}

if (-not (Docker-Responde)) {
    $exe = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (Test-Path $exe) {
        Write-Host "Abriendo Docker Desktop (puede tardar hasta 2 minutos)..."
        Start-Process $exe
    }
    for ($i = 0; $i -lt 60 -and -not (Docker-Responde); $i++) { Start-Sleep -Seconds 3 }
    if (-not (Docker-Responde)) {
        Write-Host "Docker Desktop no respondio. Abralo a mano y vuelva a intentar." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Levantando PostgreSQL 16 (contenedor bfish-postgres)..."
& docker compose -f $Compose up -d
if ($LASTEXITCODE -ne 0) {
    Write-Host "No se pudo levantar el contenedor de PostgreSQL." -ForegroundColor Red
    exit 1
}

$estado = ""
for ($i = 0; $i -lt 40; $i++) {
    $estado = (& docker inspect -f "{{.State.Health.Status}}" bfish-postgres 2>$null)
    if ($estado -eq "healthy") { break }
    Start-Sleep -Seconds 2
}
if ($estado -ne "healthy") {
    Write-Host "PostgreSQL no quedo listo (estado: $estado)." -ForegroundColor Red
    exit 1
}

if ($Reiniciar) {
    Write-Host "Borrando el esquema de la demo en PostgreSQL..."
    & docker exec bfish-postgres psql -q -U bfish -d bfish -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

Write-Host "PostgreSQL 16 listo en 127.0.0.1:5432." -ForegroundColor Green
exit 0
