$ErrorActionPreference = "Stop"
$InstallDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $InstallDir ".venv\Scripts\python.exe"
$Launcher = Join-Path $InstallDir "launcher.py"
$AgentUrl = "http://127.0.0.1:8765"
$HealthUrl = "$AgentUrl/api/health"
$LogDir = Join-Path $env:LOCALAPPDATA "JamesAI\logs"

function Show-JamesAIError([string]$Message) {
    try {
        Add-Type -AssemblyName PresentationFramework
        [System.Windows.MessageBox]::Show($Message, "JamesAI - Startup problem", "OK", "Error") | Out-Null
    } catch {
        Write-Host $Message -ForegroundColor Red
        Read-Host "Press Enter to close"
    }
}

try {
    if (-not (Test-Path $PythonExe)) { throw "JamesAI Python environment is missing. Run the installer again." }
    if (-not (Test-Path $Launcher)) { throw "JamesAI launcher.py is missing. Reinstall JamesAI." }
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

    $alreadyRunning = $false
    try {
        $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        $alreadyRunning = $health.ok -and $health.service -eq "JamesAI Desktop API"
    } catch { }

    if ($alreadyRunning) {
        Start-Process -FilePath $env:ComSpec -ArgumentList @("/k", "echo JamesAI desktop agent is already running at $AgentUrl") -WorkingDirectory $InstallDir | Out-Null
        Start-Process $AgentUrl
        exit 0
    }

    $cmdLine = '"' + $PythonExe + '" "' + $Launcher + '"'
    Start-Process -FilePath $env:ComSpec -ArgumentList @("/k", $cmdLine) -WorkingDirectory $InstallDir | Out-Null

    $ready = $false
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 750
        try {
            $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
            if ($health.ok -and $health.service -eq "JamesAI Desktop API") { $ready = $true; break }
        } catch { }
    }
    if (-not $ready) {
        throw "JamesAI did not start within 30 seconds. Check the open CMD window for the exact error. Logs: $LogDir"
    }
} catch {
    Show-JamesAIError ($_.Exception.Message + " Logs: " + $LogDir)
    exit 1
}
