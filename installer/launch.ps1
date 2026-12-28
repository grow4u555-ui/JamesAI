$ErrorActionPreference = "Stop"
$InstallDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $InstallDir ".venv\Scripts\python.exe"
$Launcher = Join-Path $InstallDir "launcher.py"
$LogDir = Join-Path $env:LOCALAPPDATA "JamesAI\logs"
$StdoutLog = Join-Path $LogDir "desktop-agent.log"
$StderrLog = Join-Path $LogDir "desktop-agent-error.log"
$AgentUrl = "http://127.0.0.1:8765"
$HealthUrl = "$AgentUrl/api/health"

function Show-JamesAIError([string]$Message) {
    try { Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show($Message, "JamesAI - Startup problem", "OK", "Error") | Out-Null }
    catch { Write-Host $Message -ForegroundColor Red; Read-Host "Press Enter to close" }
}

try {
    if (-not (Test-Path $PythonExe)) { throw "JamesAI setup is incomplete. Python environment not found at: $PythonExe. Run the installer again and allow setup to finish." }
    if (-not (Test-Path $Launcher)) { throw "JamesAI launcher.py is missing from: $InstallDir. Reinstall JamesAI." }
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
    try {
        $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        if ($health.ok -and $health.service -eq "JamesAI Desktop API") { Start-Process $AgentUrl; exit 0 }
    } catch { }
    $process = Start-Process -FilePath $PythonExe -ArgumentList @("`"$Launcher`"") -WorkingDirectory $InstallDir -WindowStyle Hidden -RedirectStandardOutput $StdoutLog -RedirectStandardError $StderrLog -PassThru
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        if ($process.HasExited) {
            $errorText = if (Test-Path $StderrLog) { Get-Content $StderrLog -Raw -ErrorAction SilentlyContinue } else { "" }
            if (-not $errorText) { $errorText = "Python process exited with code $($process.ExitCode)." }
            throw "JamesAI service stopped during startup. $errorText Log: $StderrLog"
        }
        try { $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2; if ($health.ok -and $health.service -eq "JamesAI Desktop API") { $ready = $true; break } } catch { }
    }
    if (-not $ready) { throw "JamesAI did not become ready within 30 seconds. Check whether port 8765 is already in use. Logs: $LogDir" }
    Start-Process $AgentUrl
} catch {
    Show-JamesAIError ($_.Exception.Message + " Logs: " + $LogDir)
    exit 1
}
