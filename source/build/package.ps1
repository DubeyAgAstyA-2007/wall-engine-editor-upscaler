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
# Setup.cmd = the portable counterpart of the .msi pages (license, then Start menu / Desktop shortcut choices)
$Inst = Join-Path $PSScriptRoot "installer"
Compress-Archive -Path $App, (Join-Path $Inst "Setup.cmd"), (Join-Path $Inst "portable-setup.ps1"), (Join-Path $Repo "LICENSE") -DestinationPath $Zip -CompressionLevel Optimal
Write-Host "Zip: $Zip"

if (-not $WixBin -or -not (Test-Path (Join-Path $WixBin "candle.exe"))) { Write-Host "WiX not found (set -WixBin). Skipping .msi."; return }

# License text shown in the installer: Markdown headings in LICENSE become real RTF headings (no '#' or '<url>' shown)
$Rtf = Join-Path $Out "license.rtf"
$body = foreach ($line in Get-Content (Join-Path $Repo "LICENSE")) {
    $t = ($line.Trim() -replace '\[([^\]]+)\]\([^)]*\)', '$1' -replace '\*\*([^*]+)\*\*', '$1').Replace('\', '\\').Replace('{', '\{').Replace('}', '\}')
    if (-not $t) { continue }
    if ($t -match '^# (.+)') { "\pard\sb120\sa60\b\fs30 $($Matches[1])\b0\fs19\par" }
    elseif ($t -match '^## (.+)') { "\pard\sb200\sa60\b\fs22 $($Matches[1])\b0\fs19\par" }
    elseif ($t -match '^<(https?://[^>]+)>$') { "\pard\sa160\cf1 $($Matches[1])\cf0\par" }
    elseif ($t -match '^Required Notice:') { "\pard\sa200\i $t\i0\par" }
    else { "\pard\sa120 $t\par" }
}
$head = "{\rtf1\ansi\deff0{\fonttbl{\f0\fswiss Segoe UI;}}{\colortbl;\red10\green107\blue232;}\viewkind4\uc1\f0\fs19 "
Set-Content -Path $Rtf -Value ($head + ($body -join "`r`n") + "}") -Encoding ASCII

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
