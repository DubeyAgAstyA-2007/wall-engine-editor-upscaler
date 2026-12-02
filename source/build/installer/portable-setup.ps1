# Setup for the portable zip: same pages as the .msi (license, then shortcuts) without installing anything.
# Run by "Setup.cmd". Shortcuts point at the WallEngineEditor folder that sits next to this script.
# Test/automation: -Silent -StartMenu 1 -Desktop 0 [-StartMenuRoot <dir>] [-DesktopDir <dir>]
param([switch]$Silent, [int]$StartMenu = 1, [int]$Desktop = 0, [string]$StartMenuRoot = "", [string]$DesktopDir = "")
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Exe = Join-Path $Here "WallEngineEditor\WallEngineEditor.exe"
if (-not (Test-Path $Exe)) { $Exe = Join-Path $Here "WallEngineEditor.exe" }
if (-not (Test-Path $Exe)) { throw "WallEngineEditor.exe not found next to this script." }
$Title = "Wall Engine Editor & Upscaler"
if (-not $StartMenuRoot) { $StartMenuRoot = Join-Path ([Environment]::GetFolderPath("Programs")) $Title }
if (-not $DesktopDir) { $DesktopDir = [Environment]::GetFolderPath("Desktop") }

function Set-Shortcut([string]$Dir, [bool]$On) {     # tick = create, untick = remove, like re-running the .msi
    $lnk = Join-Path $Dir "$Title.lnk"
    if ($On) {
        New-Item -ItemType Directory -Force -Path $Dir | Out-Null
        $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
        $s.TargetPath = $Exe; $s.WorkingDirectory = Split-Path -Parent $Exe; $s.IconLocation = $Exe; $s.Save()
    } elseif (Test-Path $lnk) { Remove-Item -Force $lnk }
}
function Apply([bool]$Start, [bool]$Desk) {
    Set-Shortcut $StartMenuRoot $Start
    if (-not $Start -and (Test-Path $StartMenuRoot) -and -not (Get-ChildItem $StartMenuRoot)) { Remove-Item $StartMenuRoot }
    Set-Shortcut $DesktopDir $Desk
}
if ($Silent) { Apply ($StartMenu -eq 1) ($Desktop -eq 1); return }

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

$line = New-Object Windows.Forms.Label; $line.BorderStyle = "Fixed3D"; $line.Location = "0,366"; $line.Size = "640,2"; $f.Controls.Add($line)
$next = New-Object Windows.Forms.Button; $next.Text = "Next"; $next.Location = "444,376"; $next.Size = "90,30"; $next.Enabled = $false; $f.Controls.Add($next)
$cancel = New-Object Windows.Forms.Button; $cancel.Text = "Cancel"; $cancel.Location = "540,376"; $cancel.Size = "84,30"; $cancel.DialogResult = "Cancel"; $f.Controls.Add($cancel)
$f.CancelButton = $cancel; $f.AcceptButton = $next
$head.Text = "License Agreement"; $sub.Text = "Please read the license and accept it to continue."
$acc.Add_CheckedChanged({ $next.Enabled = $acc.Checked })
$next.Add_Click({
    if ($pLic.Visible) {
        $pLic.Visible = $false; $pSc.Visible = $true; $head.Text = "Shortcuts"; $sub.Text = "Choose where to put shortcuts to the app."; $next.Text = "Finish"
    } else {
        Apply $cStart.Checked $cDesk.Checked
        [Windows.Forms.MessageBox]::Show("Done. Start the app from the shortcut, or run WallEngineEditor.exe.", $Title) | Out-Null
        $f.DialogResult = "OK"
    }
})
[void]$f.ShowDialog()
