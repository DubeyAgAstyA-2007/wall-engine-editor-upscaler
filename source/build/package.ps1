# Makes the portable .zip and the .msi installer from a finished build (run build.ps1 first).
#   .\source\build\package.ps1 -Version 1.0.0 -WixBin C:\path\to\wix314-binaries
# WiX Toolset 3.14 binaries (free): https://github.com/wixtoolset/wix3/releases  (wix314-binaries.zip, just unzip it)
param([string]$Version = "1.0.0", [string]$WixBin = $env:WIX_BIN, [string]$Dist = "")
$ErrorActionPreference = "Stop"
$Source = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Repo = Split-Path -Parent $Source
if (-not $Dist) { $Dist = Join-Path $Repo "dist" }
$App = Join-Path $Dist "WallEngineEditor"
if (-not (Test-Path (Join-Path $App "WallEngineEditor.exe"))) { throw "Build first: $App\WallEngineEditor.exe not found" }
$Out = Join-Path $Repo "release"
New-Item -ItemType Directory -Force -Path $Out | Out-Null

# Portable zip (unzip anywhere and run)
$Zip = Join-Path $Out "WallEngineEditor-$Version-portable.zip"
if (Test-Path $Zip) { Remove-Item -Force $Zip }
Compress-Archive -Path $App -DestinationPath $Zip -CompressionLevel Optimal
Write-Host "Zip: $Zip"

if (-not $WixBin -or -not (Test-Path (Join-Path $WixBin "candle.exe"))) { Write-Host "WiX not found (set -WixBin). Skipping .msi."; return }

# License text shown in the installer, as simple RTF
$Rtf = Join-Path $Out "license.rtf"
$txt = (Get-Content (Join-Path $Repo "LICENSE") -Raw).Replace('\', '\\').Replace('{', '\{').Replace('}', '\}')
$txt = $txt.Replace("`r`n", "\par ").Replace("`n", "\par ")
Set-Content -Path $Rtf -Value ("{\rtf1\ansi\deff0{\fonttbl{\f0 Segoe UI;}}\f0\fs18 " + $txt + "}") -Encoding ASCII

$Work = Join-Path $Out "wix_work"
New-Item -ItemType Directory -Force -Path $Work | Out-Null
$Wxs = Join-Path $PSScriptRoot "installer\product.wxs"
& (Join-Path $WixBin "heat.exe") dir $App -cg AppFiles -dr INSTALLFOLDER -srd -gg -sfrag -sreg -var var.AppDir -out (Join-Path $Work "files.wxs")
if ($LASTEXITCODE -ne 0) { throw "heat failed" }
& (Join-Path $WixBin "candle.exe") -nologo -arch x64 "-dAppDir=$App" "-dVersion=$Version" "-dIconFile=$(Join-Path $Source 'assets\app.ico')" "-dLicenseRtf=$Rtf" `
    -ext (Join-Path $WixBin "WixUIExtension.dll") -out "$Work\\" $Wxs (Join-Path $Work "files.wxs")
if ($LASTEXITCODE -ne 0) { throw "candle failed" }
$Msi = Join-Path $Out "WallEngineEditor-$Version-x64.msi"
# ICE38/64/91 warn that per-user files lack a registry key path; harmless for this per-user package.
& (Join-Path $WixBin "light.exe") -nologo -sice:ICE38 -sice:ICE64 -sice:ICE91 -sice:ICE57 -ext (Join-Path $WixBin "WixUIExtension.dll") -cultures:en-us `
    -out $Msi (Join-Path $Work "product.wixobj") (Join-Path $Work "files.wixobj")
if ($LASTEXITCODE -ne 0) { throw "light failed" }
Write-Host "MSI: $Msi"
