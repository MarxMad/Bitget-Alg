# Instala todo en un paso (Windows PowerShell):  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install -q --upgrade pip
.\.venv\Scripts\python -m pip install -q -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python herramientas\check_conexion.py
Write-Host ""
Write-Host "Listo. Activa el entorno con:  .\.venv\Scripts\Activate.ps1"
Write-Host "Prueba el bot en papel con:    python bot.py --once"
Write-Host "Compara las estrategias con:   python backtest.py --todas"
