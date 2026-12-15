# Script para compilar o executável portátil ADAS.exe (Windows 10 / 11)
param(
    [string]$OutputDir = "",
    [string]$PyInstallerPath = ""
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $OutputDir) {
    $OutputDir = Join-Path $ProjectDir "dist"
}
if (-not $PyInstallerPath) {
    $cmd = Get-Command pyinstaller -ErrorAction SilentlyContinue
    if ($cmd) {
        $PyInstallerPath = $cmd.Source
    } elseif (Test-Path (Join-Path $ProjectDir ".venv\Scripts\pyinstaller.exe")) {
        $PyInstallerPath = Join-Path $ProjectDir ".venv\Scripts\pyinstaller.exe"
    } else {
        throw "PyInstaller não encontrado. Instale com: pip install -r requirements.txt"
    }
}

$WorkDir = Join-Path $env:TEMP "adas_pyinstaller_work"
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

Write-Host "Compilando ADAS.exe em $OutputDir ..." -ForegroundColor Cyan

& $PyInstallerPath `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --noupx `
    --name "ADAS" `
    --icon "$ProjectDir\assets\adas_icon.ico" `
    --version-file "$ProjectDir\version_info.txt" `
    --add-data "$ProjectDir\assets;assets" `
    --paths "$ProjectDir\src" `
    --distpath "$OutputDir" `
    --workpath "$WorkDir" `
    --specpath "$WorkDir" `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtWebEngineQuick `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.Qt3DRender `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtMultimediaWidgets `
    --hidden-import PySide6.QtPdf `
    --exclude-module PySide6.QtPdfWidgets `
    --exclude-module PySide6.QtCharts `
    --exclude-module PySide6.QtDataVisualization `
    --exclude-module PySide6.QtGraphs `
    --exclude-module PySide6.QtBluetooth `
    --exclude-module PySide6.QtPositioning `
    --exclude-module PySide6.QtSensors `
    --exclude-module PySide6.QtSql `
    --exclude-module PySide6.QtDesigner `
    --exclude-module PySide6.QtHelp `
    --exclude-module PySide6.QtTest `
    "$ProjectDir\src\main.py"

if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$ExePath = Join-Path $OutputDir "ADAS.exe"
$SizeMB = [math]::Round((Get-Item $ExePath).Length / 1MB, 1)
Write-Host "Sucesso! Executável criado em: $ExePath ($SizeMB MB)" -ForegroundColor Green
