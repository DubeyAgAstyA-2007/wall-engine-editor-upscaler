# Builds the Windows app folder with PyInstaller, then starts it once to check the window opens.
#   .\source\build\build.ps1                 -> dist\WallEngineEditor\WallEngineEditor.exe
#   .\source\build\build.ps1 -Dist C:\out    -> build somewhere else (for example if a running copy locks dist\)
# Python 3.11: set $env:WE_PYTHON to a python.exe, otherwise the "py -3.11" launcher is used.
param([string]$Dist = "")
$ErrorActionPreference = "Continue"   # PyInstaller logs to stderr; failures are caught through $LASTEXITCODE
$Source = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Repo = Split-Path -Parent $Source
if (-not $Dist) { $Dist = Join-Path $Repo "dist" }
$Work = Join-Path $Repo "build"
Set-Location $Source

$env:PYTHONDONTWRITEBYTECODE = "1"
$Py = if ($env:WE_PYTHON) { $env:WE_PYTHON } else { "py" }
$PyArgs = if ($env:WE_PYTHON) { @() } else { @("-3.11") }

& $Py @PyArgs -m PyInstaller `
    --noconfirm `
    --onedir `
    --windowed `
    --paths (Join-Path $Source "app") `
    --paths (Join-Path $Source "core") `
    --icon (Join-Path $Source "assets\app.ico") `
    --add-data "$(Join-Path $Source 'assets\fonts');assets\fonts" `
    --add-data "$(Join-Path $Source 'assets\howto');assets\howto" `
    --add-data "$(Join-Path $Source 'assets\app.ico');." `
    --collect-binaries onnxruntime `
    --hidden-import onnxruntime `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtCharts `
    --name WallEngineEditor `
    --distpath $Dist `
    --workpath $Work `
    --specpath $Work `
    (Join-Path $Source "app\weq\app.py")

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

$ExePath = Join-Path $Dist "WallEngineEditor\WallEngineEditor.exe"
if (-not (Test-Path $ExePath)) { throw "Expected exe not found: $ExePath" }

# Third-party licence texts travel with the app (zip and msi both take the whole folder).
& $Py @PyArgs (Join-Path $PSScriptRoot "collect_licenses.py") (Join-Path $Work "WallEngineEditor") (Split-Path -Parent $ExePath)
if ($LASTEXITCODE -ne 0) { throw "Collecting licences failed" }

# Smoke test with throw-away settings so your own data is never touched.
$Tmp = Join-Path $env:TEMP "wee_smoke"
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
$env:WE_OUT_ROOT = Join-Path $Tmp "out"
$env:WE_SETTINGS_PATH = Join-Path $Tmp "settings.json"
$env:WE_SKIP_FIRST_RUN = "1"

$proc = Start-Process -FilePath $ExePath -WorkingDirectory (Split-Path -Parent $ExePath) -PassThru
Start-Sleep -Seconds 5

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinCheck {
    [DllImport("user32.dll")]
    public static extern bool IsWindowVisible(IntPtr hWnd);
}
"@

$proc.Refresh()
$hwnd = $proc.MainWindowHandle
$visible = $false
if ($hwnd -ne [IntPtr]::Zero) { $visible = [WinCheck]::IsWindowVisible($hwnd) }
Write-Host "WallEngineEditor.exe PID=$($proc.Id) MainWindowHandle=$hwnd IsWindowVisible=$visible"
Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
if (-not $visible) { throw "Window did not become visible!" }
Write-Host "Build OK: $ExePath"
