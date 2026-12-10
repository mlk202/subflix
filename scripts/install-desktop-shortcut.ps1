# Creates a SUBFLIX shortcut on the Windows desktop.
# Run once from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\install-desktop-shortcut.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root ".env"

$hasTopic = (Test-Path $envFile) -and (Select-String -Path $envFile -Pattern '^NTFY_TOPIC=.+' -Quiet)
if (-not $hasTopic) {
    $topic = Read-Host "ntfy topic for phone notifications (press Enter to skip)"
    if ($topic) {
        Add-Content -Path $envFile -Value "NTFY_TOPIC=$($topic.Trim())" -Encoding ascii
        Write-Host "Saved the topic to .env"
    }
}

$desktop = [Environment]::GetFolderPath("Desktop")
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path $desktop "SUBFLIX.lnk"))
$shortcut.TargetPath = Join-Path $root "scripts\start-subflix.bat"
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = Join-Path $root "scripts\subflix.ico"
$shortcut.Description = "Start the SUBFLIX Retention Console"
$shortcut.Save()

Write-Host "SUBFLIX shortcut created on your desktop ($desktop). Double-click it to start."
