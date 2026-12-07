# Setup for the portable zip: same pages as the .msi (license, then shortcuts) without installing anything.
# Run by "Setup.cmd". Shortcuts point at the WallEngineEditor folder that sits next to this script.
# Test/automation: -Silent -StartMenu 1 -Desktop 0 [-Models "id,id"] [-StartMenuRoot <dir>] [-DesktopDir <dir>] [-ModelsKey <HKCU:\...>]
param([switch]$Silent, [switch]$Uninstall, [int]$StartMenu = 1, [int]$Desktop = 0, [string]$Models = "", [string]$StartMenuRoot = "", [string]$DesktopDir = "", [string]$ModelsKey = "HKCU:\Software\WallEngine\PendingModels")
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Exe = Join-Path $Here "WallEngineEditor\WallEngineEditor.exe"
if (-not (Test-Path $Exe)) { $Exe = Join-Path $Here "WallEngineEditor.exe" }
if (-not (Test-Path $Exe)) { throw "WallEngineEditor.exe not found next to this script." }
$Title = "Wall Engine Editor & Upscaler"
if (-not $StartMenuRoot) { $StartMenuRoot = Join-Path ([Environment]::GetFolderPath("Programs")) $Title }
if (-not $DesktopDir) { $DesktopDir = [Environment]::GetFolderPath("Desktop") }

function Set-Shortcut([string]$Dir, [bool]$On, [string]$Name = $Title, [string]$Target = $Exe, [string]$Arguments = "") {   # tick = create, untick = remove, like re-running the .msi
    $lnk = Join-Path $Dir "$Name.lnk"
    if ($On) {
        New-Item -ItemType Directory -Force -Path $Dir | Out-Null
        $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
        $s.TargetPath = $Target; $s.Arguments = $Arguments; $s.WorkingDirectory = Split-Path -Parent $Exe; $s.IconLocation = $Exe; $s.Save()
    } elseif (Test-Path $lnk) { Remove-Item -Force $lnk }
}
function Apply([bool]$Start, [bool]$Desk) {
    Set-Shortcut $StartMenuRoot $Start
    # one-click uninstall entry next to the app in the Start menu (same as the .msi)
    Set-Shortcut $StartMenuRoot $Start "Uninstall $Title" (Join-Path $PSHOME "powershell.exe") "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`" -Uninstall"
    if (-not $Start -and (Test-Path $StartMenuRoot) -and -not (Get-ChildItem $StartMenuRoot)) { Remove-Item $StartMenuRoot }
    Set-Shortcut $DesktopDir $Desk
}
# Models picked here are downloaded from our GitHub release by the app on first start (same registry list as the .msi).
$ModelList = @(
    @("realesrgan-x4plus", "General - any picture (64 MB)", $true), @("realesrgan-x4plus-anime", "Anime / drawn art (17 MB)", $false),
    @("realesr-animevideov3", "Animated video (4 MB)", $false), @("upscayl-lite-4x", "Lite - basic hardware (3 MB)", $false),
    @("4xLSDIRCompactC3", "Real-life video (2 MB)", $false), @("ultrasharp-4x", "Ultra Sharp - 3D and games (34 MB)", $false),
    @("high-fidelity-4x", "High Fidelity - photos (34 MB)", $false), @("remacri-4x", "Remacri - landscapes (34 MB)", $false),
    @("ultramix-balanced-4x", "Ultramix Balanced (34 MB)", $false), @("lama-fp32", "Ultrawide AI fill (208 MB)", $false))
function Set-PendingModels([string[]]$Ids) {
    $known = $ModelList | ForEach-Object { $_[0] }
    $Ids = @($Ids | Where-Object { $_ -and ($known -contains $_) })
    if (-not $Ids) { return }
    New-Item -Path $ModelsKey -Force | Out-Null
    foreach ($id in $Ids) { New-ItemProperty -Path $ModelsKey -Name $id -Value "1" -PropertyType String -Force | Out-Null }
}
function Remove-App {   # shortcuts first, then the app folder; settings and converted wallpapers live elsewhere and stay
    Apply $false $false
    $app = Split-Path -Parent $Exe
    if ((Split-Path -Leaf $app) -eq "WallEngineEditor" -and $app -ne $Here) { Remove-Item -Recurse -Force $app }
}
if ($Uninstall) {
    if (-not $Silent) {
        Add-Type -AssemblyName System.Windows.Forms
        $ans = [Windows.Forms.MessageBox]::Show("Remove $Title, its shortcuts and its program folder?`n`n$(Split-Path -Parent $Exe)`n`nYour settings and converted wallpapers are not touched.", "Uninstall $Title", "YesNo", "Question")
        if ($ans -ne "Yes") { return }
    }
    try { Remove-App; if (-not $Silent) { [Windows.Forms.MessageBox]::Show("$Title was removed.", $Title) | Out-Null } }
    catch { if (-not $Silent) { [Windows.Forms.MessageBox]::Show("Could not remove it. Close the app and try again.`n`n$($_.Exception.Message)", $Title) | Out-Null } else { throw } }
    return
}
if ($Silent) { Apply ($StartMenu -eq 1) ($Desktop -eq 1); Set-PendingModels ($Models -split ","); return }

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$license = "The license file is missing."
$lf = Join-Path $Here "LICENSE"
if (Test-Path $lf) {   # drop the Markdown marks, like the .msi license page
    $license = (Get-Content $lf -Raw) -replace '(?m)^#{1,2} ', '' -replace '(?m)^<(https?://[^>]+)>$', '$1' -replace '\[([^\]]+)\]\([^)]*\)', '$1'
    $license = $license -replace "`r?`n", "`r`n"
}
$f = New-Object Windows.Forms.Form
$f.Text = "$Title Setup"; $f.ClientSize = New-Object Drawing.Size(640, 420); $f.StartPosition = "CenterScreen"
$f.FormBorderStyle = "FixedDialog"; $f.MaximizeBox = $false; $f.Icon = [Drawing.Icon]::ExtractAssociatedIcon($Exe)
$f.Font = New-Object Drawing.Font("Segoe UI", 9)
$head = New-Object Windows.Forms.Label; $head.Font = New-Object Drawing.Font("Segoe UI", 13, [Drawing.FontStyle]::Bold)
$head.Location = "16,12"; $head.Size = "608,28"; $f.Controls.Add($head)
$sub = New-Object Windows.Forms.Label; $sub.Location = "16,42"; $sub.Size = "608,20"; $f.Controls.Add($sub)

$pLic = New-Object Windows.Forms.Panel; $pLic.Location = "0,70"; $pLic.Size = "640,290"; $f.Controls.Add($pLic)
$box = New-Object Windows.Forms.TextBox; $box.Multiline = $true; $box.ReadOnly = $true; $box.ScrollBars = "Vertical"
$box.Location = "16,0"; $box.Size = "608,235"; $box.Text = $license; $box.BackColor = "White"; $pLic.Controls.Add($box)
$acc = New-Object Windows.Forms.CheckBox; $acc.Text = "I accept the terms in the License Agreement"; $acc.Location = "16,248"; $acc.Size = "400,24"; $pLic.Controls.Add($acc)

$pSc = New-Object Windows.Forms.Panel; $pSc.Location = "0,70"; $pSc.Size = "640,290"; $pSc.Visible = $false; $f.Controls.Add($pSc)
$cStart = New-Object Windows.Forms.CheckBox; $cStart.Text = "Add a shortcut to the Start menu"; $cStart.Checked = $true; $cStart.Location = "26,16"; $cStart.Size = "500,24"; $pSc.Controls.Add($cStart)
$cDesk = New-Object Windows.Forms.CheckBox; $cDesk.Text = "Add a shortcut to the Desktop"; $cDesk.Checked = $false; $cDesk.Location = "26,48"; $cDesk.Size = "500,24"; $pSc.Controls.Add($cDesk)
$note = New-Object Windows.Forms.Label; $note.Location = "26,90"; $note.Size = "580,60"
$note.Text = "Taskbar: after this, right-click the app in the Start menu and choose Pin to taskbar (Windows does not let setup programs do this).`r`n`r`nThe app runs from the folder you unzipped; move that folder first, then run this setup."
$pSc.Controls.Add($note)

$pMod = New-Object Windows.Forms.Panel; $pMod.Location = "0,70"; $pMod.Size = "640,290"; $pMod.Visible = $false; $f.Controls.Add($pMod)
$modChecks = @()
for ($i = 0; $i -lt $ModelList.Count; $i++) {
    $c = New-Object Windows.Forms.CheckBox; $c.Text = $ModelList[$i][1]; $c.Checked = $ModelList[$i][2]; $c.Tag = $ModelList[$i][0]
    $c.Location = New-Object Drawing.Point((26 + 300 * [int]($i -ge 5)), (8 + 30 * ($i % 5))); $c.Size = "290,24"; $pMod.Controls.Add($c); $modChecks += $c
}
$mNote = New-Object Windows.Forms.Label; $mNote.Location = "26,165"; $mNote.Size = "590,80"
$mNote.Text = "You can skip any of these: every other model can be downloaded later in the app under Settings > Upscaler, where new models also appear when they are added. The app downloads the ticked ones from GitHub the first time it starts (the first upscaling model also fetches the upscaler engine once, 45 MB)."
$pMod.Controls.Add($mNote)

$line = New-Object Windows.Forms.Label; $line.BorderStyle = "Fixed3D"; $line.Location = "0,366"; $line.Size = "640,2"; $f.Controls.Add($line)
$next = New-Object Windows.Forms.Button; $next.Text = "Next"; $next.Location = "444,376"; $next.Size = "90,30"; $next.Enabled = $false; $f.Controls.Add($next)
$cancel = New-Object Windows.Forms.Button; $cancel.Text = "Cancel"; $cancel.Location = "540,376"; $cancel.Size = "84,30"; $cancel.DialogResult = "Cancel"; $f.Controls.Add($cancel)
$f.CancelButton = $cancel; $f.AcceptButton = $next
$head.Text = "License Agreement"; $sub.Text = "Please read the license and accept it to continue."
$acc.Add_CheckedChanged({ $next.Enabled = $acc.Checked })
$next.Add_Click({
    if ($pLic.Visible) {
        $pLic.Visible = $false; $pSc.Visible = $true; $head.Text = "Shortcuts"; $sub.Text = "Choose where to put shortcuts to the app."
    } elseif ($pSc.Visible) {
        $pSc.Visible = $false; $pMod.Visible = $true; $head.Text = "AI models"; $sub.Text = "Pick the upscaling models to download from GitHub when the app first starts."; $next.Text = "Finish"
    } else {
        Apply $cStart.Checked $cDesk.Checked
        Set-PendingModels ($modChecks | Where-Object { $_.Checked } | ForEach-Object { $_.Tag })
        [Windows.Forms.MessageBox]::Show("Done. Start the app from the shortcut, or run WallEngineEditor.exe.", $Title) | Out-Null
        $f.DialogResult = "OK"
    }
})
[void]$f.ShowDialog()
